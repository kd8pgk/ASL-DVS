#!/usr/bin/env python3
import array
import collections
import ctypes
import math
import os
import socket
import struct
import sys
import time

from dmr_level import DmrLevel

SO_ATTACH_FILTER = 26
ETH_P_ALL = 3
ETH_P_IP = 0x0800
OUTGOING = 4
AD = -0x1000 & 0xFFFFFFFF
AD_PROTOCOL, AD_PKTTYPE, AD_IFINDEX = AD, AD + 4, AD + 8
LD, LDH, LDB, LDX_IP, LDH_X = 0x20, 0x28, 0x30, 0xB1, 0x48
JEQ, RET = 0x15, 0x06
USRP = struct.Struct(">4s7i")
PORTS = (32001, 34001, 32008, 34008, 32000, 34000, 32012, 34012, 32018, 34018, 62031, 62051, 62052)


def port_filter(ports, loopback):
    wanted, code = sorted(set(ports)), []

    def put(op, k, yes=0, no=0):
        code.append((op, yes, no, k))

    put(LDH, AD_PROTOCOL)
    put(JEQ, ETH_P_IP, 0, "drop")
    put(LDB, 9)
    put(JEQ, socket.IPPROTO_UDP, 0, "drop")
    put(LDX_IP, 0)
    for side in (2, 0):
        put(LDH_X, side)
        for port in wanted:
            put(JEQ, port, "take")
    drop = len(code)
    put(RET, 0)
    take = len(code)
    put(LDH, AD_PKTTYPE)
    put(JEQ, OUTGOING, 0, 2)
    put(LD, AD_IFINDEX)
    put(JEQ, loopback, 1)
    put(RET, 0xFFFF)
    put(RET, 0)
    marks = {"drop": drop, "take": take}
    return b"".join(struct.pack("HBBI", op, *(marks[x] - n - 1 if x in marks else x for x in (yes, no)), k)
                    for n, (op, yes, no, k) in enumerate(code)), len(code)


def tap(ports):
    code, count = port_filter(ports, socket.if_nametoindex("lo"))
    held = ctypes.create_string_buffer(code, len(code))
    sock = socket.socket(socket.AF_PACKET, socket.SOCK_DGRAM, 0)
    sock.setsockopt(socket.SOL_SOCKET, SO_ATTACH_FILTER, struct.pack("HL", count, ctypes.addressof(held)))
    sock.close()
    sock = socket.socket(socket.AF_PACKET, socket.SOCK_DGRAM, socket.htons(ETH_P_ALL))
    sock.setsockopt(socket.SOL_SOCKET, SO_ATTACH_FILTER, struct.pack("HL", count, ctypes.addressof(held)))
    sock.setblocking(False)
    while True:
        try:
            sock.recv(1)
        except BlockingIOError:
            return sock


def udp(packet):
    at = (packet[0] & 15) * 4
    sent, to = struct.unpack_from("!2H", packet, at)
    return sent, to, packet[at + 8:]


def db(value):
    return 20.0 * math.log10(value / 32768.0) if value > 0 else -120.0


class Point:
    def __init__(self):
        self.frames = self.lost = self.keyed = self.clipped = self.peak = self.samples = 0
        self.squares = 0
        self.last = None
        self.dmr = DmrLevel()
        self.call = b""

    def count(self, number, wrap):
        if self.last is not None:
            step = (number - self.last) % wrap
            self.lost += step - 1 if 1 < step < wrap // 2 else 0
        self.last = number
        self.frames += 1

    def usrp(self, data):
        _mark, number, _memory, keyed, _group, kind, _mpx, _spare = USRP.unpack_from(data)
        self.count(number, 1 << 31)
        self.keyed += keyed == 1
        if kind == 0 and len(data) == 352:
            pcm = array.array("h", data[32:])
            top = max(max(pcm), -min(pcm))
            self.peak = max(self.peak, top)
            self.squares += sum(map(int.__mul__, pcm, pcm))
            self.samples += len(pcm)
            self.clipped += pcm.count(32767) + pcm.count(-32768)

    def dmrd(self, data):
        if data[16:20] != self.call:
            self.call, self.last, self.dmr.gain = data[16:20], None, 0.0
        self.count(data[4], 256)
        if not data[15] & 0x20:
            self.dmr.burst(data[20:53])

    def text(self):
        if self.dmr.pieces:
            level = self.dmr.call()
            return "%d packets, %d lost, level %s (estimated), %d of %d pieces damaged" % (
                self.frames, self.lost, "none" if level is None else "%.1f dB" % level, self.dmr.damaged, self.dmr.pieces)
        if self.samples:
            return "%d frames, %d lost, keyed %d, average %.1f dB, peak %.1f dB, %d samples clipped (measured)" % (
                self.frames, self.lost, self.keyed, db(math.sqrt(self.squares / self.samples)), db(self.peak), self.clipped)
        return "%d packets" % self.frames


def listen(secs, ports=PORTS):
    points = collections.defaultdict(Point)
    sock = tap(ports)
    sock.settimeout(0.5)
    end, began = time.monotonic() + secs, time.process_time()
    while time.monotonic() < end:
        try:
            packet, _where = sock.recvfrom(2048)
        except socket.timeout:
            continue
        sent, to, data = udp(packet)
        point = points[sent, to] if data[:4] == b"DMRD" else points[None, to]
        if data[:4] == b"USRP" and len(data) >= 32:
            point.usrp(data)
        elif data[:4] == b"DMRD" and len(data) >= 53:
            point.dmrd(data)
        else:
            point.count(0, 1)
    for (sent, to), point in sorted(points.items(), key=lambda row: row[0][1]):
        print("%s-> %d: %s" % ("%d " % sent if sent else "", to, point.text()))
    print("CPU: %.1f%% of one core" % (100.0 * (time.process_time() - began) / secs))
    return points


if __name__ == "__main__":
    if os.geteuid() != 0:
        sys.exit("Run it with sudo.")
    listen(float(sys.argv[1]) if len(sys.argv) > 1 else 20.0)

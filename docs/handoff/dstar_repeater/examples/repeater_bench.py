#!/usr/bin/env python3
import os
import re
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import node_controller_link as nc

SIGN_IN = "auth.dstargateway.org"
CONF = dict(gatewayType=0, gatewayCallsign="N0CALL", hbPort=20010, repeaterCall1="N0CALL", repeaterBand1="B", repeaterType1=0, repeaterPort1=20011,
            ircddbEnabled=0, ircddbEnabled2=0, ircddbEnabled3=0, ircddbEnabled4=0, aprsEnabled=0, dextraEnabled=1, dextraMaxDongles=5,
            dplusEnabled=1, dplusMaxDongles=5, dplusLogin="N0CALL  ", dcsEnabled=0, ccsEnabled=0, xlxEnabled=0, remoteEnabled=1,
            remotePassword="bench", remotePort=54321, infoEnabled=0, echoEnabled=0, logEnabled=1, dratsEnabled=0, dtmfEnabled=0)
TOLD = r"established|refused|Registered with|is unknown|Locking|Loaded"


class Repeater(threading.Thread):
    def __init__(self, ip, port, answer=b"OKRW"):
        super().__init__(daemon=True)
        self.port, self.answer, self.log = port, answer, []
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind((ip, port))
        self.start()

    def run(self):
        while True:
            data, peer = self.sock.recvfrom(800)
            if self.port == 20001:
                if data in (b"\x05\0\x18\0\x01", b"\x05\0\x18\0\0"):
                    self.log.append("call" if data[4] else "leave")
                    self.sock.sendto(data, peer)
                elif len(data) == 28:
                    self.log.append("login %r" % data[4:12].rstrip(b"\0").decode())
                    self.sock.sendto(b"\x08\xc0\x04\0" + self.answer, peer)
            elif len(data) == 11 and data[9:10] != b" ":
                self.log.append("DExtra call %r" % data[:10].decode())
                self.sock.sendto(data[:10] + b"ACK\0", peer)


def sign_in_server(rows):
    server = socket.create_server(("127.0.0.200", 20001))
    while True:
        conn, _peer = server.accept()
        conn.recv(100)
        body = b"".join(addr.ljust(16).encode() + call.ljust(8).encode() + bytes([0, 0x80 if active else 0]) for call, addr, active in rows)
        size = 8 + len(body)
        conn.sendall(bytes([size & 255, 0xC0 | size >> 8, 1, 0, 0, 0, 0, 0]) + body)
        conn.close()


def case(program, number, title, targets, conf=None, files=None):
    ip = "127.0.1.%d" % number
    with tempfile.TemporaryDirectory() as folder:
        rows = dict(CONF, gatewayAddress=ip, hbAddress=ip, repeaterAddress1=ip, **(conf or {}))
        for name, text in dict(files or {}, ircddbgateway="".join("%s=%s\n" % row for row in rows.items())).items():
            with open(os.path.join(folder, name), "w") as fh:
                fh.write(text)
        out = os.path.join(folder, "out.txt")
        with open(out, "w") as fh:
            run = subprocess.Popen([program, "-foreground", "-confdir=" + folder, "-logdir=" + folder], env={"HOME": folder}, stdout=fh, stderr=fh)
        try:
            time.sleep(2.5)
            rc = {"addr": ip, "port": 54321, "password": "bench", "repeater": "N0CALL B"}
            print("\n%s" % title)
            for target in targets:
                sent = nc._ircddb_rc_link(rc, target)
                began = time.monotonic()
                print("  %-10r accepted: %-5s after %.1f s: %s" % (target, sent[0], time.monotonic() - began, nc._dstar_gateway_wait(rc, target, 3)))
                nc._ircddb_rc_link(rc, "")
                time.sleep(0.4)
        finally:
            run.send_signal(signal.SIGTERM)
            run.wait(10)
        with open(out, errors="replace") as fh:
            for line in dict.fromkeys(re.sub(r"^\S: [\d-]+ [\d:]+: ", "", line.strip()) for line in fh if re.search(TOLD, line)):
                print("    log: " + line)


def main():
    if open("/proc/net/dev").read().count(":") != 1:
        sys.exit("Run it without a network, see HANDOFF.md. It must not reach the real sign-in server.")
    if socket.gethostbyname(SIGN_IN) != "127.0.0.200":
        sys.exit("%s has to point to 127.0.0.200, see HANDOFF.md." % SIGN_IN)
    program = os.path.abspath(sys.argv[1])
    good, dextra = Repeater("127.0.0.9", 20001), Repeater("127.0.0.9", 30001)
    Repeater("127.0.0.10", 20001, b"BUSY")
    threading.Thread(target=sign_in_server, args=([("W1AW", "127.0.0.9", True), ("W9RPT", "127.0.0.9", False)],), daemon=True).start()
    case(program, 1, "1. D-Plus on, nothing else: the sign-in brings the address", ["W1AW   B", "W9RPT  B", "KB9XYZ B"])
    case(program, 2, "2. D-Plus off", ["W1AW   B"], {"dplusEnabled": 0})
    case(program, 3, "3. Wrong spacing", ["W1AW B", "W1AWB", "W1AW  B"])
    case(program, 4, "4. dplusLogin left empty", ["W1AW   B"], {"dplusLogin": ""})
    case(program, 5, "5. Own address in DPlus_Hosts.txt", ["KB9XYZ B"], files={"DPlus_Hosts.txt": "KB9XYZ 127.0.0.9 L\n"})
    case(program, 6, "6. A repeater that refuses, and one that does not answer", ["KB9XYZ B", "W9RPT  B"], files={"DPlus_Hosts.txt": "KB9XYZ 127.0.0.10 L\nW9RPT 127.0.0.77 L\n"})
    print("\nThe stand-in repeater saw over D-Plus: %s" % ", ".join(dict.fromkeys(good.log)))
    case(program, 7, "7. Own address in Gateway_Hosts.txt with D-Plus off: a DExtra link", ["KB9XYZ B"], {"dplusEnabled": 0}, {"Gateway_Hosts.txt": "KB9XYZ 127.0.0.9\n"})
    print("\nThe stand-in repeater saw over DExtra: %s" % ", ".join(dict.fromkeys(dextra.log)))


if __name__ == "__main__":
    main()

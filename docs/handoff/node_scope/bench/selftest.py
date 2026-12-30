#!/usr/bin/env python3
import array
import glob
import math
import os
import re
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time

import capture
from dmr_level import DmrLevel

TOP = os.path.abspath(os.path.join(os.path.dirname(__file__), *[os.pardir] * 4))
LIFT = """#include "VoiceLevel.h"
#include <cstdio>
#include <cstdlib>
int main(int, char** args)
{
	CVoiceLevel level;
	level.set(atoi(args[1]), 0U);
	unsigned char packet[55U] = {};
	packet[15U] = 0x80U;
	while (fread(packet + 20, 1, 33, stdin) == 33U) {
		level.burst(packet);
		fwrite(packet + 20, 1, 33, stdout);
	}
}
"""


def voice():
    with open(os.path.join(TOP, "ci", "test_dmrgate.py"), encoding="utf-8") as fh:
        found = re.search(r"^VOICE = .*?^\)\)\)", fh.read(), re.S | re.M).group(0)
    return [bytes.fromhex(x) for x in re.findall(r'"([0-9a-f]{66})"', found)]


def sine(top):
    return [array.array("h", [max(-32768, min(32767, round(top * math.sin(math.pi * n / 4)))) for n in range(160)]).tobytes()] * 50


def send():
    time.sleep(0.5)
    asl, dmr = (socket.socket(socket.AF_INET, socket.SOCK_DGRAM) for _n in range(2))
    dmr.bind(("127.0.0.1", 62051))
    quiet, loud, bursts, seq = sine(3276.8), sine(46000), voice(), 0
    for k in range(200):
        for port, wave in ((34001, quiet), (32001, loud)):
            if port == 32001 or k not in (50, 51, 120):
                asl.sendto(capture.USRP.pack(b"USRP", k, 0, 1, 0, 0, 0, 0) + wave[k % 50], ("127.0.0.1", port))
        if k % 3 == 0:
            if seq % 20 != 7:
                dmr.sendto(b"DMRD" + bytes([seq]) + bytes(10) + b"\x81call" + bursts[seq % 6] + bytes(2), ("127.0.0.1", 62031))
            seq += 1
        time.sleep(0.02)


def meters():
    threading.Thread(target=send, daemon=True).start()
    points = capture.listen(6)
    out, back, dmr = points[None, 34001], points[None, 32001], points[62051, 62031]
    level = 10 * math.log10(out.squares / out.samples / 32768 ** 2)
    assert (out.frames, out.lost, out.clipped) == (197, 3, 0) and abs(level + 23.0) < 0.1
    assert (back.frames, back.lost) == (200, 0) and back.clipped > 0
    assert (dmr.frames, dmr.lost, dmr.dmr.damaged) == (64, 3, 0) and dmr.dmr.voiced


def levels(folder):
    with open(sorted(glob.glob(os.path.join(TOP, "dmrgate_v*.py")))[-1], encoding="utf-8") as fh:
        gate = fh.read()
    rows = re.search(r'^GAIN_ROWS = """(.*?)"""', gate, re.S | re.M).group(1)
    head = re.search(r'\("VoiceLevel\.h", """(.*?)"""\.replace', gate, re.S).group(1).replace("GAIN_ROWS", rows)
    for name, text in (("VoiceLevel.h", head), ("lift.cpp", LIFT)):
        with open(os.path.join(folder, name), "w", encoding="utf-8") as fh:
            fh.write(text)
    tool = os.path.join(folder, "lift")
    subprocess.run(["g++", "-std=c++17", "-o", tool, os.path.join(folder, "lift.cpp")], check=True)
    call, base = b"".join(voice() * 10), None
    for lift in (0, 3, 6, 9):
        data = subprocess.run([tool, str(lift)], input=call, stdout=subprocess.PIPE, check=True).stdout
        meter = DmrLevel()
        for at in range(0, len(data), 33):
            meter.burst(data[at:at + 33])
        base = meter.call() if base is None else base
        print("The gateway's code raised the voice by %d dB: the Python reader says %.1f dB, %+.1f" % (lift, meter.call(), meter.call() - base))
        assert not meter.damaged and lift - 2.0 < meter.call() - base < lift + 0.5


if __name__ == "__main__":
    if os.geteuid() != 0:
        sys.exit("Run it with sudo, on a test machine.")
    meters()
    with tempfile.TemporaryDirectory() as made:
        levels(made)
    print("Passed. A frame is %d bytes." % (struct.calcsize(">4s7i") + 320))

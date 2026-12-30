#!/usr/bin/env python3
import collections
import socket
import subprocess
import sys
import threading

import capture

MARK, BRIDGE, STAGE = 0x4E53, 34001, 34941
SO_MARK = 36
RULES = """table ip nodescope {
	chain out {
		type filter hook output priority raw; policy accept;
		ip daddr 127.0.0.1 udp dport %d meta mark != %d notrack udp dport set %d
	}
}
""" % (BRIDGE, MARK, STAGE)


def udp(port=0, wait=0.3):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("127.0.0.1", port))
    sock.settimeout(wait)
    return sock


def stage(taken, out):
    while True:
        try:
            out.sendto(b"cleaned " + taken.recv(2048), ("127.0.0.1", BRIDGE))
        except socket.timeout:
            continue


def main():
    if [name for _n, name in socket.if_nameindex()] != ["lo"]:
        sys.exit("Run it as: sudo unshare -n sh -c 'ip link set lo up; python3 insert.py'")
    bridge, asterisk, out = udp(BRIDGE), udp(32001), udp()
    out.setsockopt(socket.SOL_SOCKET, SO_MARK, MARK)
    threading.Thread(target=stage, args=(udp(STAGE), out), daemon=True).start()
    tap = capture.tap((BRIDGE, STAGE))
    tap.settimeout(0.2)

    def five():
        got, seen = [], collections.Counter()
        for n in range(5):
            asterisk.sendto(b"%d" % n, ("127.0.0.1", BRIDGE))
            got.append(bridge.recv(2048))
        while True:
            try:
                seen[capture.udp(tap.recv(2048))[1]] += 1
            except socket.timeout:
                return got, dict(seen)

    plain = [b"%d" % n for n in range(5)]
    assert five() == (plain, {BRIDGE: 5})
    subprocess.run(["nft", "-f", "-"], input=RULES, text=True, check=True)
    assert five() == ([b"cleaned " + x for x in plain], {STAGE: 5, BRIDGE: 5})
    subprocess.run(["nft", "delete", "table", "ip", "nodescope"], check=True)
    assert five() == (plain, {BRIDGE: 5})
    print("Passed: in the path with the rule, out of it without, nothing lost, seen before and after.")


if __name__ == "__main__":
    main()

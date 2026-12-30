import hashlib
import socket as _socket
import time
from typing import Dict, Optional, Tuple

_IRCDDB_RC_TIMEOUT = 1.0
_IRCDDB_RC_TRIES   = 3
_DSTAR_GW_WAIT     = 6.0


def _ircddb_rc_ask(rc: dict, pkt: bytes, want: bytes) -> Tuple[Optional[bytes], str]:
    dest = (rc["addr"], rc["port"])
    with _socket.socket(_socket.AF_INET, _socket.SOCK_DGRAM) as sock:
        sock.settimeout(_IRCDDB_RC_TIMEOUT)

        def xfer(out: bytes, kind: bytes) -> Optional[bytes]:
            for _ in range(_IRCDDB_RC_TRIES):
                sock.sendto(out, dest)
                try:
                    while True:
                        data, _src = sock.recvfrom(2000)
                        if data[:3] in (kind, b"NAK"):
                            return data
                except _socket.timeout:
                    continue
            return None

        try:
            r = xfer(b"LIN", b"RND")
            if r is None or r[:3] != b"RND" or len(r) < 7:
                return None, "no answer from ircDDBGateway remote control"
            digest = hashlib.sha256(r[3:7] + rc["password"].encode("utf-8", "replace")).digest()
            r = xfer(b"SHA" + digest, b"ACK")
            if r is None or r[:3] != b"ACK":
                return None, "ircDDBGateway remote control refused the password"
            r = xfer(pkt, want)
            if r is None:
                return None, "no answer from ircDDBGateway"
            if r[:3] == b"NAK":
                why = r[3:].split(b"\0", 1)[0].decode("ascii", "replace").strip()
                return None, f"ircDDBGateway said no ({why or 'NAK'})"
            return r, "ok"
        except OSError as e:
            return None, f"ircDDBGateway remote control error: {e}"


def _ircddb_rc_link(rc: dict, target: str) -> Tuple[bool, str]:
    pkt = (b"LNK" + rc["repeater"].encode("ascii") + (0).to_bytes(4, "little")
           + target.ljust(8)[:8].encode("ascii"))
    r, why = _ircddb_rc_ask(rc, pkt, b"ACK")
    return r is not None, why


def _ircddb_rc_links(rc: dict) -> Tuple[Optional[Dict[str, bool]], str]:
    r, why = _ircddb_rc_ask(rc, b"GRP" + rc["repeater"].encode("ascii"), b"RPT")
    if r is None:
        return None, why
    return {r[at:at + 8].decode("ascii", "replace"): r[at + 12:at + 16] != bytes(4)
            for at in range(23, len(r) - 23, 24)}, "ok"


def _dstar_gateway_wait(rc: dict, target: str, seconds: float = _DSTAR_GW_WAIT) -> Tuple[bool, str]:
    end = time.monotonic() + seconds
    while True:
        links, why = _ircddb_rc_links(rc)
        if links is None:
            return False, why
        if links.get(target):
            return True, f"linked to {target}"
        if time.monotonic() >= end:
            break
        time.sleep(0.5)
    if target in links:
        return False, f"{target} does not answer"
    return False, f"{target} was refused, or its address is not known"

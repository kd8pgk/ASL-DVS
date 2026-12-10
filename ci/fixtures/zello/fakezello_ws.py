import base64
import hashlib
import json
import os
import socket
import ssl
import struct
import subprocess
import sys
import tempfile
import threading
import time

ST, CERT, KEY, PORT = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
GOOD_PW = os.environ.get("ZL_GOOD_PW", "correct horse battery")
ZKEY = "/etc/asl-zello-bridge/zello.key"


def rx(s, n):
    b = b""
    while len(b) < n:
        c = s.recv(n - len(b))
        if not c:
            raise ConnectionError("closed")
        b += c
    return b


def frame(s, op, data):
    n = len(data)
    h = struct.pack("!BB", 0x80 | op, n) if n < 126 else struct.pack("!BBH", 0x80 | op, 126, n)
    s.sendall(h + data)


def b64d(x):
    return base64.urlsafe_b64decode(x + "=" * (-len(x) % 4))


def check_jwt(tok):
    try:
        h, b, sig = tok.split(".")
        with tempfile.TemporaryDirectory() as d:
            pub, sg, data = os.path.join(d, "pub.pem"), os.path.join(d, "sig"), os.path.join(d, "data")
            subprocess.run(["openssl", "pkey", "-in", ZKEY, "-pubout", "-out", pub], check=True, capture_output=True)
            with open(sg, "wb") as f:
                f.write(b64d(sig))
            with open(data, "wb") as f:
                f.write((h + "." + b).encode())
            r = subprocess.run(["openssl", "dgst", "-sha256", "-verify", pub, "-signature", sg, data], capture_output=True)
        return {"valid": r.returncode == 0, "head": json.loads(b64d(h)), "body": json.loads(b64d(b))}
    except Exception as e:
        return {"valid": False, "why": repr(e)}


def handle(raw):
    try:
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(CERT, KEY)
        s = ctx.wrap_socket(raw, server_side=True)
        head = b""
        while b"\r\n\r\n" not in head:
            head += s.recv(1)
        lines = head.decode().split("\r\n")
        key = next(ln.split(":", 1)[1].strip() for ln in lines if ln.lower().startswith("sec-websocket-key"))
        acc = base64.b64encode(hashlib.sha1((key + GUID).encode()).digest()).decode()
        s.sendall(f"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: {acc}\r\n\r\n".encode())
        _b0, b1 = rx(s, 2)
        n = b1 & 0x7F
        if n == 126:
            n = struct.unpack("!H", rx(s, 2))[0]
        mask = rx(s, 4) if b1 & 0x80 else b""
        data = bytes(c ^ mask[i % 4] for i, c in enumerate(rx(s, n))) if mask else rx(s, n)
        msg = json.loads(data)
        rec = {"path": lines[0], "masked": bool(mask),
               "logon": {k: (v if k != "password" else "<%d chars>" % len(v)) for k, v in msg.items()},
               "password_ok": msg.get("password") == GOOD_PW,
               "jwt": check_jwt(msg["auth_token"]) if "auth_token" in msg else None}
        with open(os.path.join(ST, "ws_logons.jsonl"), "a") as f:
            f.write(json.dumps(rec) + "\n")
        frame(s, 0x9, b"ping")
        seq = msg.get("seq")
        if msg.get("password") != GOOD_PW or (rec["jwt"] is not None and not rec["jwt"]["valid"]):
            frame(s, 0x1, json.dumps({"seq": seq, "error": "not authorized"}).encode())
        else:
            chan = (msg.get("channels") or [""])[0]
            online = chan != "Offline Channel"
            frame(s, 0x1, json.dumps({"seq": seq, "success": True, "refresh_token": "x"}).encode())
            frame(s, 0x1, json.dumps({"command": "on_channel_status", "channel": chan,
                                      "status": "online" if online else "offline", "users_online": 3 if online else 0}).encode())
        time.sleep(1)
        s.close()
    except Exception as e:
        with open(os.path.join(ST, "ws_err.log"), "a") as f:
            f.write(repr(e) + "\n")


srv = socket.socket()
srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
srv.bind(("127.0.0.1", PORT))
srv.listen(8)
while True:
    c, _ = srv.accept()
    threading.Thread(target=handle, args=(c,), daemon=True).start()

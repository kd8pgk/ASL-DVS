import os, socket, subprocess, sys, threading
BIN, PORT = sys.argv[1], int(sys.argv[2])
def handle(c):
    f = c.makefile("rb"); c.sendall(b"Asterisk Call Manager/7.0.3\r\n")
    try:
        while True:
            hdr = {}
            while True:
                line = f.readline()
                if not line: return
                line = line.decode("utf-8", "replace").rstrip("\r\n")
                if not line: break
                k, _, v = line.partition(":"); hdr[k.strip().lower()] = v.strip()
            if not hdr: continue
            act, aid = hdr.get("action", "").lower(), hdr.get("actionid", "")
            idl = f"ActionID: {aid}\r\n" if aid else ""
            if act == "login":
                out = "Response: Success\r\n" + idl + "Message: Authentication accepted\r\n\r\n"
            elif act == "command":
                r = subprocess.run([BIN, "-rx", hdr.get("command", "")], capture_output=True, text=True, env=os.environ)
                body = "".join(f"Output: {l}\r\n" for l in r.stdout.splitlines())
                out = "Response: Success\r\n" + idl + "Message: Command output follows\r\n" + body + "\r\n"
            elif act == "ping":
                out = "Response: Success\r\n" + idl + "Ping: Pong\r\n\r\n"
            elif act == "logoff":
                c.sendall(("Response: Goodbye\r\n" + idl + "\r\n").encode()); return
            else:
                out = "Response: Error\r\n" + idl + f"Message: Invalid/unknown command: {act}\r\n\r\n"
            c.sendall(out.encode())
    except OSError:
        pass
    finally:
        c.close()
s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); s.bind(("127.0.0.1", PORT)); s.listen(16)
while True:
    c, _ = s.accept(); threading.Thread(target=handle, args=(c,), daemon=True).start()

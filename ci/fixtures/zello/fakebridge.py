import json, os, signal, socket, threading, time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
ST = os.environ["ZL_STATE"]; INV = os.environ.get("ZL_INV", "")
def j(msg):
    with open(os.path.join(ST, "journal.jsonl"), "a") as f:
        f.write(json.dumps({"inv": INV, "pid": os.getpid(), "ts": datetime.now().strftime("%Y-%m-%dT%H:%M:%S+0000"), "msg": msg}) + "\n")
state = {"logged_in": False, "channel_ready": False}
def bye(*_):
    j("Websocket closed"); j("Stopping"); os._exit(0)
signal.signal(signal.SIGTERM, bye)
j(f"Starting asl-zello-bridge for {os.environ.get('ZELLO_USERNAME','?')} on {os.environ.get('ZELLO_WS_ENDPOINT','?')}")
usrp = None
try:
    usrp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    usrp.bind((os.environ.get("USRP_BIND", "127.0.0.1"), int(os.environ.get("USRP_RXPORT", "34012"))))
    j(f"USRP listening on {os.environ.get('USRP_RXPORT')} sending to {os.environ.get('USRP_TXPORT')}")
except (OSError, ValueError) as e:
    j(f"USRP bind failed: {e}")
hp = os.environ.get("HEALTH_PORT", "")
if hp.isdigit():
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            try:
                mode = open(os.path.join(ST, "health_mode")).read().strip()
            except OSError:
                mode = "ok"
            if mode == "slow":
                time.sleep(6)
            z = dict(state, channel_ready=False) if mode == "notready" else dict(state)
            body = json.dumps({"ok": z["logged_in"] and z["channel_ready"], "zello": z, "usrp": {"socket": usrp is not None, "target": True}}).encode()
            if mode == "garbage":
                body = b"<html>not json</html>"
            self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers(); self.wfile.write(body)
        def log_message(self, *a): pass
    srv = ThreadingHTTPServer((os.environ.get("HEALTH_BIND", "127.0.0.1"), int(hp)), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
time.sleep(0.2)
if os.environ.get("ZELLO_PASSWORD") == "wrong-password":
    j("Authentication failed: not authorized")
else:
    j("Logged in!"); state["logged_in"] = True
    j(f"Channel is ready: {os.environ.get('ZELLO_CHANNEL','')}"); state["channel_ready"] = True
while True:
    time.sleep(1)

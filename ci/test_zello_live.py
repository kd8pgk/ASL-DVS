#!/usr/bin/env python3
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request

import test_servers as ts

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIX = os.path.join(ROOT, "ci", "fixtures", "zello")
PW = os.environ.get("ASL_TEST_ROOT_PASSWORD") or ""
OVR = "/etc/systemd/system/asl-zello-bridge.service.d/override.conf"
ZPW = "correct horse battery"
NEW = ["/etc/asterisk", "/opt/asl-zello-bridge", "/etc/asl-zello-bridge", "/etc/systemd/system/asl-zello-bridge.service",
       "/etc/systemd/system/asl-zello-bridge.service.d"]
KEEP = ["/etc/asl_dvs", "/etc/44helper"]
PORTS = (5038, 8099, 8443)
ST = ""
SHARED = ""
C = {}
FAILS = []


def check(name, cond, detail=""):
    ok = bool(cond)
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"\n     -> {str(detail)[:900]}"), flush=True)
    if not ok:
        FAILS.append(f"{name}: {str(detail)[:600]}")
    return ok


def rd(p):
    try:
        with open(p, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def write(p, text):
    with open(p, "w", encoding="utf-8") as f:
        f.write(text)


def snapshot(d):
    out = {}
    for base, _dirs, files in os.walk(d):
        for n in files:
            p = os.path.join(base, n)
            if not os.path.islink(p):
                with open(p, "rb") as f:
                    out[p] = (f.read(), os.stat(p).st_mode & 0o7777)
    return out


def restore(d, snap):
    if not snap and not os.path.isdir(d):
        return
    for base, _dirs, files in os.walk(d):
        for n in files:
            p = os.path.join(base, n)
            if p not in snap and not os.path.islink(p):
                os.remove(p)
    for p, (data, mode) in snap.items():
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.write(data)
        os.chmod(p, mode)


def port_busy(port):
    with ts.socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def fixture_up():
    for p in NEW:
        if os.path.exists(p):
            raise unittest.SkipTest(f"{p} exists (a real install?); refusing to touch it")
    for port in PORTS:
        if port_busy(port):
            raise unittest.SkipTest(f"port {port} is in use; the fake node needs it")
    os.makedirs("/etc/asterisk")
    write("/etc/asterisk/rpt.conf",
          "[general]\nnode_lookup_method = both\n\n[node-main](!)\nrxchannel = SimpleUSB/usb\nduplex = 1\n"
          "functions = functions\nlinkunkeyct = ct8\n\n[functions](!)\n1 = ilink,1\n2 = ilink,2\n3 = ilink,3\n\n"
          "[652702](node-main)\nrxchannel = SimpleUSB/usb_652702\n\n[nodes]\n652702 = radio@127.0.0.1/652702,NONE\n")
    write("/etc/asterisk/extensions.conf", "[general]\nstatic = yes\n\n[radio]\nexten => _X.,1,Ringing()\n")
    write("/etc/asterisk/manager.conf", "[general]\nenabled = yes\nport = 5038\nbindaddr = 127.0.0.1\n\n"
          "[admin]\nsecret = zltest-ami\nread = all\nwrite = all\n")
    write("/etc/asterisk/iax.conf", "[general]\nbindport = 4569\n")
    write("/etc/systemd/system/asl-zello-bridge.service",
          "[Unit]\nDescription=ASL Zello Bridge (test fixture)\n[Service]\n"
          "ExecStart=/opt/asl-zello-bridge/venv/bin/asl-zello-bridge\nRestart=always\n")
    os.makedirs("/opt/asl-zello-bridge/venv/bin")
    write("/opt/asl-zello-bridge/venv/bin/asl-zello-bridge", "#!/bin/sh\nexit 0\n")
    os.chmod("/opt/asl-zello-bridge/venv/bin/asl-zello-bridge", 0o755)
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-keyout", f"{ST}/ws.key",
                    "-out", f"{ST}/ws.crt", "-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost"],
                   check=True, capture_output=True)
    subprocess.run(["openssl", "genpkey", "-algorithm", "RSA", "-pkeyopt", "rsa_keygen_bits:2048", "-out", f"{ST}/dev.key"],
                   check=True, capture_output=True)


def fixture_down():
    for p in NEW:
        if os.path.isdir(p):
            shutil.rmtree(p, ignore_errors=True)
        elif os.path.exists(p):
            os.remove(p)


class S(ts.Server):
    def env(self):
        e = super().env()
        e["STUB_DIR"] = SHARED
        e["ZL_STATE"] = ST
        e["ZL_ORIG_BIN"] = ts.STUB_BIN
        e["PATH"] = os.path.join(FIX, "bin") + os.pathsep + e["PATH"]
        e["SSL_CERT_FILE"] = f"{ST}/ws.crt"
        if self.key == "nodetalker":
            e["NODETALKER_CONFIG_DIR"] = os.path.join(self.stub_dir, "cfg")
        if self.key == "noderecorder":
            e["NODERECORDER_CONFIG_DIR"] = os.path.join(self.stub_dir, "cfg")
        return e


def login(s):
    st, h, b = s.request("POST", "/api/login", body=json.dumps({"password": PW}),
                         headers={"Content-Type": "application/json"}, timeout=15)
    if st != 200:
        raise AssertionError(f"login to {s.key} failed: {st} {b[:200]!r}")
    return h.get("Set-Cookie", "").split(";")[0]


def get(s, path):
    st, _, b = s.request("GET", path, headers={"Cookie": C[s.key]}, timeout=30)
    try:
        return st, json.loads(b)
    except ValueError:
        return st, b


def post(s, path, body):
    st, _, b = s.request("POST", path, body=json.dumps(body),
                         headers={"Cookie": C[s.key], "Content-Type": "application/json"}, timeout=60)
    try:
        return st, json.loads(b)
    except ValueError:
        return st, b


def ast_log():
    return rd(f"{ST}/asterisk.log")


def links():
    try:
        return json.loads(rd(f"{ST}/links.json"))
    except ValueError:
        return {}


def bridge_pid():
    return rd(f"{ST}/bridge.pid").strip()


def systemctl(*a):
    env = dict(os.environ, STUB_DIR=SHARED, ZL_STATE=ST, ZL_ORIG_BIN=ts.STUB_BIN)
    return subprocess.run([os.path.join(FIX, "bin", "systemctl"), *a], env=env, capture_output=True, text=True)


def override_env():
    sys.path.insert(0, FIX)
    import envparse
    return envparse.parse(OVR)


def set_override(k, v):
    lines = [ln for ln in rd(OVR).splitlines() if not ln.startswith((f'Environment="{k}=', f"Environment={k}="))]
    i = next(i for i, ln in enumerate(lines) if ln.strip() == "[Service]")
    lines.insert(i + 1, f'Environment="{k}={v}"')
    write(OVR, "\n".join(lines) + "\n")


def wait(fn, t=10):
    end = time.time() + t
    while time.time() < end:
        v = fn()
        if v:
            return v
        time.sleep(0.3)
    return fn()


def h44(s):
    print("\n=== 44helper 0.1.87: Zello tab ===")
    st, d = get(s, "/api/zello/status?force=1")
    check("44h status answers", st == 200 and "preflight" in d and "account" in d, d)
    check("44h account starts incomplete", not d["account"]["complete"] and "username" in d["account"]["missing"], d["account"])
    check("44h default source is upstream", d["source"] == "upstream", d.get("source"))
    print("     preflight:", [(c["title"], c["status"]) for c in d["preflight"]])
    st, d = post(s, "/api/zello/settings", {"source": "nope"}); check("44h unknown source refused", not d["success"], d)
    st, d = post(s, "/api/zello/settings", {"source": "g4zwh"}); check("44h source -> G4ZWH fork", d["success"], d)
    key = open(f"{ST}/dev.key").read()
    base = {"action": "save", "mode": "free", "username": "kd8pgk-bridge", "password": ZPW, "channel": "Test Channel",
            "issuer": "WkM6ZGV2MTp0ZXN0aXNzdWVy", "key": key}
    st, d = post(s, "/api/zello/account", dict(base, key="eyJhbGciOi.eyJpc3MiOi.c2lnbmF0dXJl"))
    check("44h sample dev token as key refused", not d["success"] and "Sample Development Token" in d["output"], d)
    st, d = post(s, "/api/zello/account", dict(base, key="-----BEGIN PRIVATE KEY-----\nAAAA"))
    check("44h truncated key refused", not d["success"], d)
    st, d = post(s, "/api/zello/account", dict(base, channel="bad\nchan"))
    check("44h channel with a line break refused", not d["success"], d)
    check("44h nothing written after refusals", not os.path.exists(OVR))
    st, d = post(s, "/api/zello/account", base)
    check("44h account saved", d.get("success"), d)
    m = os.stat(OVR).st_mode & 0o777; km = os.stat("/etc/asl-zello-bridge/zello.key").st_mode & 0o777
    check("44h override.conf is 0600", m == 0o600, oct(m)); check("44h zello.key is 0600", km == 0o600, oct(km))
    env = override_env()
    check("44h override holds the account", env.get("ZELLO_USERNAME") == "kd8pgk-bridge" and env.get("ZELLO_PASSWORD") == ZPW
          and env.get("ZELLO_CHANNEL") == "Test Channel" and env.get("ZELLO_PRIVATE_KEY") == "/etc/asl-zello-bridge/zello.key", env)
    check("44h G4ZWH fork adds HEALTH_PORT 8099", env.get("HEALTH_PORT") == "8099" and env.get("HEALTH_BIND") == "127.0.0.1", env)
    check("44h USRP ports 34012/32012", env.get("USRP_RXPORT") == "34012" and env.get("USRP_TXPORT") == "32012", env)
    st, d = get(s, "/api/zello/status?force=1")
    check("44h status never returns the password", ZPW not in json.dumps(d))
    st, d = post(s, "/api/zello/account", {"action": "save", "mode": "free", "username": "kd8pgk-bridge", "password": "", "channel": "Test Channel", "issuer": base["issuer"], "key": ""})
    check("44h re-save with blank password and key keeps both", d.get("success") and override_env().get("ZELLO_PASSWORD") == ZPW, d)
    ticks = [t["id"] for t in get(s, "/api/zello/status")[1]["account"]["tick_list"]["free"]]
    st, d = post(s, "/api/zello/account", {"action": "ticks", "ticks": ticks + ["bogus"]}); check("44h unknown tick refused", not d["success"], d)
    st, d = post(s, "/api/zello/account", {"action": "ticks", "ticks": ticks}); check("44h checklist saved", d["success"], d)
    st, d = get(s, "/api/zello/status?force=1"); acc = d["account"]
    check("44h account complete", acc["complete"], acc.get("missing"))
    srv = subprocess.Popen([sys.executable, os.path.join(FIX, "fakezello_ws.py"), ST, f"{ST}/ws.crt", f"{ST}/ws.key", "8443"])
    time.sleep(0.8)
    try:
        set_override("ZELLO_WS_ENDPOINT", "wss://localhost:8443/ws")
        st, d = post(s, "/api/zello/account", {"action": "test"})
        check("44h Test account logs in to the (fake) Zello server", d.get("success") and "online" in d["output"] and "3" in d["output"], d)
        rec = json.loads(rd(f"{ST}/ws_logons.jsonl").splitlines()[-1]) if rd(f"{ST}/ws_logons.jsonl") else {}
        check("44h logon frame masked, path /ws", rec.get("masked") and rec.get("path", "").startswith("GET /ws "), rec)
        check("44h logon carries user, channel and password", rec.get("logon", {}).get("username") == "kd8pgk-bridge" and rec.get("logon", {}).get("channels") == ["Test Channel"] and rec.get("password_ok"), rec)
        j = (rec.get("jwt") or {})
        check("44h JWT is RS256, signed by the saved key, iss = issuer, short expiry",
              j.get("valid") and j["head"].get("alg") == "RS256" and j["body"].get("iss") == base["issuer"] and 0 < j["body"]["exp"] - time.time() <= 300, j)
        set_override("ZELLO_PASSWORD", "wrong-password")
        st, d = post(s, "/api/zello/account", {"action": "test"})
        check("44h wrong password -> 'not authorized' with tips", not d["success"] and "not authorized" in d["output"] and "Issuer" in d["output"], d)
        set_override("ZELLO_PASSWORD", ZPW); set_override("ZELLO_CHANNEL", "Offline Channel")
        st, d = post(s, "/api/zello/account", {"action": "test"})
        check("44h offline channel -> logged in but warns", d["success"] and "offline" in d["output"], d)
        set_override("ZELLO_CHANNEL", "Test Channel")
    finally:
        srv.terminate()
    st, d = post(s, "/api/zello/account", {"action": "test"})
    check("44h Test account with no server -> clear 'could not reach'", not d["success"] and ("reach" in d["output"] or "secure" in d["output"]), d)
    set_override("ZELLO_WS_ENDPOINT", "wss://zello.io/ws")
    st, d = post(s, "/api/zello/node", {"action": "bridge_preview"})
    check("44h bridge preview proposes node 1918", d.get("success") and "1918" in json.dumps(d), d)
    check("44h preview writes nothing", "1918" not in rd("/etc/asterisk/rpt.conf"))
    st, d = post(s, "/api/zello/node", {"action": "bridge"})
    rpt = rd("/etc/asterisk/rpt.conf")
    check("44h bridge adds [1918] with USRP/127.0.0.1:34012:32012", d.get("success") and "[1918]" in rpt and "USRP/127.0.0.1:34012:32012" in rpt, (d, rpt[-600:]))
    st, d = post(s, "/api/zello/node", {"action": "bridge"})
    check("44h bridge again -> already wired", d.get("success") and "already wired" in d.get("output", ""), d)
    st, d = get(s, "/api/zello/status?force=1")
    check("44h wiring reports node 1918 wired", d["wiring"].get("wired") and d["wiring"].get("node") == "1918", d["wiring"])
    st, d = post(s, "/api/zello/action", {"mode": "install", "distro": "g4zwh", "step_id": "zl_start"})
    print("     install gate says:", d.get("output", "")[:200])
    check("44h install steps are gated (preflight or wiring) and run nothing", not d.get("success") and d.get("status") == "done", d)
    st, d = get(s, "/api/zello/script")
    check("44h script lists install + purge for both sources", set(d) == {"install", "purge"} and set(d["install"]) == {"upstream", "g4zwh"}
          and [x["id"] for x in d["install"]["g4zwh"]] == ["zl_pkgs", "zl_get", "zl_py", "zl_unit", "zl_start"], list(d))
    check("44h purge's account delete is not automatic", any(x["id"] == "zl_purge_account" and x.get("auto") is False for x in d["purge"]["upstream"]))
    st, d = get(s, "/api/zello/verify")
    check("44h Verify with the bridge stopped: service check fails", not d["ok"] and any(c["id"] == "active" and c["status"] == "fail" for c in d["checks"]), d)
    os.makedirs("/etc/systemd/system/asl-zello-bridge.service.d", exist_ok=True)
    write("/etc/systemd/system/asl-zello-bridge.service.d/10-restart.conf","[Unit]\nStartLimitIntervalSec=0\n\n[Service]\nRestartSec=2\n")
    systemctl("enable", "asl-zello-bridge"); systemctl("restart", "asl-zello-bridge")
    wait(lambda: "Channel is ready" in rd(f"{ST}/journal.jsonl"))
    st, d = get(s, "/api/zello/verify")
    by = {c["id"]: c for c in d["checks"]}
    print("     verify:", [(c["id"], c["status"]) for c in d["checks"]])
    check("44h Verify passes with the bridge up (service, boot, restart, node, values, login, health)",
          d["ok"] and all(by[k]["status"] == "pass" for k in ("active", "enabled", "restart", "node", "values", "login", "health")), d)
    st, d = get(s, "/api/overview?force=1")
    row = next((p for p in d.get("installed", []) if p.get("key") == "zello"), {})
    check("44h Overview lists the Zello bridge installed and running", row.get("state") == "installed" and "asl-zello-bridge.service" in row.get("running", []), row)
    check("44h Overview Zello row: source, channel, login, bridge node",
          all(n in row.get("notes", []) for n in ("Bridge: G4ZWH fork (extra reliability settings)", "Channel: Test Channel",
                                                   "Login: logged in, channel ready", "Bridge node 1918: wired, USRP 34012/32012"))
          and ZPW not in json.dumps(d), row.get("notes"))
    set_override("ZELLO_CHANNEL", "Edited Not Restarted")
    st, d = get(s, "/api/zello/verify")
    check("44h Verify catches settings the running bridge did not get", any(c["id"] == "values" and c["status"] == "fail" and "ZELLO_CHANNEL" in c.get("detail", json.dumps(c)) for c in d["checks"]), [c for c in d["checks"] if c["id"] == "values"])
    set_override("ZELLO_CHANNEL", "Test Channel")

def sysmon(s):
    print("\n=== SysMon 6.13.121: Zello tab ===")
    st, d = get(s, "/api/zello")
    blob = json.dumps(d)
    check("SysMon /api/zello answers", st == 200 and isinstance(d, dict), str(d)[:300])
    check("SysMon never sends the Zello password to the page", ZPW not in blob)
    check("SysMon sees the bridge installed", d.get("install", {}).get("service_installed") or d.get("installed"), {k: d.get(k) for k in ("install", "installed")})
    stt = d.get("status", {})
    check("SysMon status: logged in and channel ready", stt.get("authenticated") and stt.get("channel_ready"), stt)
    check("SysMon status: health page read", (stt.get("health") or {}).get("ok") is True, stt.get("health"))
    check("SysMon finds bridge node 1918 by its ports", "1918" in blob, [k for k in d])
    print("     keys:", sorted(d)[:40])
    print("     checks:", [(c.get("id") or c.get("title"), c.get("status")) for c in (d.get("compat") or d.get("checks") or [])][:30])
    raw = d.get("editable_content")
    check("SysMon shows the override with the password redacted", raw is not None and "<redacted:" in raw and ZPW not in raw, str(raw)[:400])
    st, d = post(s, "/api/zello", {"action": "log", "lines": 100})
    check("SysMon log card returns journal lines", d.get("ok") and any("Channel is ready" in l for l in d.get("lines", [])), d)
    if raw:
        st, d = post(s, "/api/zello", {"action": "save_override_raw", "content": re.sub(r'USRP_GAIN_RX_DB=("?)0("?)', r'USRP_GAIN_RX_DB=\g<1>2\g<2>', raw)})
        env = override_env()
        print("     editable_content:", [l for l in raw.splitlines() if "PASSWORD" in l or "GAIN_RX" in l])
        check("SysMon raw save with <redacted:…> keeps the real password", d.get("ok") and env.get("ZELLO_PASSWORD") == ZPW and env.get("USRP_GAIN_RX_DB") == "2", (d, {k: v for k, v in env.items() if k != "ZELLO_PASSWORD"}))
    st, d = post(s, "/api/zello", {"action": "save_override", "env": {"ZELLO_PASSWORD": "<redacted:00000000>"}})
    check("SysMon refuses a redacted tag when that is the only change? (keeps password)", override_env().get("ZELLO_PASSWORD") == ZPW, d)
    st, d = post(s, "/api/zello", {"action": "save_override", "env": {"ZELLO_CHANNEL": "x\ny"}})
    check("SysMon refuses a channel with a line break", not d.get("ok"), d)
    p0 = bridge_pid()
    st, d = post(s, "/api/zello", {"action": "restart"})
    check("SysMon Restart restarts the bridge", d.get("ok") and wait(lambda: bridge_pid() and bridge_pid() != p0), (d, p0, bridge_pid()))
    st, d = post(s, "/api/zello", {"action": "bogus"}); check("SysMon unknown action refused", st == 400 and not d.get("ok"), d)
    wait(lambda: "Channel is ready" in rd(f"{ST}/journal.jsonl").splitlines()[-1])

def nc(s):
    print("\n=== Node Controller 9.3.127: Zello tab ===")
    st, d = get(s, "/api/status")
    check("NC detects Zello (has_zello)", d.get("has_zello") is True, {k: d.get(k) for k in ("has_zello", "has_asl")})
    z = d.get("zello") or {}
    check("NC live Zello: channel, running, logged in, ready", z.get("channel") == "Test Channel" and z.get("running") and z.get("logged_in") and z.get("ready"), z)
    st, d = post(s, "/api/action", {"action": "zello-connect", "channel": "bad|chan", "name": "x"})
    check("NC Connect refuses a channel with |", not d.get("ok"), d)
    p0 = bridge_pid(); n0 = ast_log().count("\n")
    st, d = post(s, "/api/action", {"action": "zello-connect", "channel": "Ohio Hams", "name": "Ohio"})
    check("NC Connect to a new channel answers ok", d.get("ok") and "Ohio Hams" in d.get("message", ""), d)
    check("NC Connect writes ZELLO_CHANNEL and keeps the password", override_env().get("ZELLO_CHANNEL") == "Ohio Hams" and override_env().get("ZELLO_PASSWORD") == ZPW, override_env().get("ZELLO_CHANNEL"))
    check("NC Connect restarts the bridge", wait(lambda: bridge_pid() != p0), (p0, bridge_pid()))
    check("NC Connect links 1918 (rpt cmd 652702 ilink 3 1918)", wait(lambda: "1918" in links().get("652702", [])), ast_log().splitlines()[n0:][-10:])
    time.sleep(3.5)
    st, d = get(s, "/api/status")
    check("NC badge/status says Zello | Ohio", "Zello" in str(d.get("status")) and "Ohio" in str(d.get("status")) and d.get("page") == "ZELLO", {k: d.get(k) for k in ("status", "page")})
    check("NC live channel follows", (d.get("zello") or {}).get("channel") == "Ohio Hams", d.get("zello"))
    st, d = post(s, "/api/action", {"action": "save-zello-favorite", "channel": "Ohio Hams", "name": "Ohio"})
    check("NC Save favorite", d.get("ok"), d)
    st, d = post(s, "/api/action", {"action": "save-zello-favorite", "channel": "Ohio Hams", "name": "Ohio"})
    check("NC duplicate favorite refused", not d.get("ok") and "already" in d.get("message", ""), d)
    check("NC favorite written to asl_dvs.conf [ZELLO]", "[ZELLO]" in rd("/etc/asl_dvs/asl_dvs.conf") and "Ohio|Ohio Hams" in rd("/etc/asl_dvs/asl_dvs.conf"), rd("/etc/asl_dvs/asl_dvs.conf")[-300:])
    st, d = post(s, "/api/action", {"action": "save-zello", "rows": [{"name": "Ohio", "channel": "Ohio Hams"}, {"name": "Test", "channel": "Test Channel"}, {"name": "Long", "channel": "x" * 129}]})
    check("NC save-zello refuses a 129-char channel", not d.get("ok"), d)
    st, d = post(s, "/api/action", {"action": "save-zello", "rows": [{"name": "Ohio", "channel": "Ohio Hams"}, {"name": "Test|Net", "channel": "Test Channel"}]})
    st2, d2 = get(s, "/api/status")
    check("NC save-zello saves rows (| in a name made safe)", d.get("ok") and [r["channel"] for r in d2.get("zello_channels", [])] == ["Ohio Hams", "Test Channel"] and "|" not in d2["zello_channels"][1]["name"], (d, d2.get("zello_channels")))
    n0 = ast_log().count("\n"); p1 = bridge_pid()
    st, d = post(s, "/api/action", {"action": "zello-connect", "channel": "Ohio Hams", "name": "Ohio"})
    time.sleep(0.5)
    check("NC Connect to the same channel does not restart the bridge", d.get("ok") and bridge_pid() == p1, (d, p1, bridge_pid()))
    st, d = post(s, "/api/action", {"action": "zello-disc"})
    check("NC Disconnect unlinks 1918", d.get("ok") and wait(lambda: "1918" not in links().get("652702", [])), (d, links()))
    time.sleep(3.5)
    st, d = get(s, "/api/status")
    check("NC stays off after Disconnect (zello_off)", d.get("zello_off") is True and "Off" in str(d.get("status")), {k: d.get(k) for k in ("zello_off", "status")})
    check("NC Disconnect leaves the bridge running", (d.get("zello") or {}).get("running") is True, d.get("zello"))
    st, d = post(s, "/api/action", {"action": "zello-connect", "channel": "Test Channel", "name": "Test"})
    wait(lambda: "1918" in links().get("652702", []))
    st, d = post(s, "/api/action", {"action": "zello-disc"})
    wait(lambda: "1918" not in links().get("652702", []))

def talker(s, label):
    print(f"\n=== {label}: Zello ===")
    st, d = get(s, "/api/tune-list?mode=ZELLO")
    check(f"{label} tune list offers the NC Zello favorites", st == 200 and [r[0] for r in d.get("rows", [])] == ["Ohio Hams", "Test Channel"], d)
    p0 = bridge_pid()
    st, d = post(s, "/api/tune", {"mode": "ZELLO", "num": "Ohio Hams"})
    check(f"{label} tune Zello channel ok", d.get("ok"), d)
    check(f"{label} tune moves the bridge to that channel", override_env().get("ZELLO_CHANNEL") == "Ohio Hams" and wait(lambda: bridge_pid() != p0), override_env().get("ZELLO_CHANNEL"))
    check(f"{label} tune links bridge node 1918", wait(lambda: "1918" in links().get("652702", [])), links())
    wait(lambda: "Channel is ready: Ohio Hams" in rd(f"{ST}/journal.jsonl"))
    time.sleep(3.5)
    lk = wait(lambda: (get(s, "/api/status")[1].get("link") or {}).get("mode") == "ZELLO" and get(s, "/api/status")[1]["link"], 15)
    st, d = get(s, "/api/status"); lk = d.get("link") or {}
    check(f"{label} link badge ZELLO with the channel", lk.get("mode") == "ZELLO" and "Ohio Hams" in lk.get("label", "") and lk.get("state") == "connected", lk)
    with open(f"{ST}/journal.jsonl", "a") as f:
        f.write(json.dumps({"inv": "", "pid": 1, "ts": time.strftime("%Y-%m-%dT%H:%M:%S+0000"), "msg": "Keyed:W8XYZ"}) + "\n")
    time.sleep(3.5)
    st, d = get(s, "/api/status"); lk = d.get("link") or {}
    check(f"{label} badge names the Zello talker while keyed", "W8XYZ" in lk.get("label", ""), lk)
    with open(f"{ST}/journal.jsonl", "a") as f:
        f.write(json.dumps({"inv": "", "pid": 1, "ts": time.strftime("%Y-%m-%dT%H:%M:%S+0000"), "msg": "UnKeyed:W8XYZ (4.2s)"}) + "\n")
    st, d = post(s, "/api/tune/disconnect", {"mode": "ZELLO", "num": "Ohio Hams"})
    check(f"{label} tune disconnect unlinks 1918, bridge stays up", d.get("ok") and wait(lambda: "1918" not in links().get("652702", [])) and systemctl("is-active", "asl-zello-bridge").returncode == 0, (d, links()))
    st, d = post(s, "/api/tune", {"mode": "ZELLO", "num": "bad|chan"})
    check(f"{label} tune refuses a channel with |", not d.get("ok"), d)

def talker_favs(s):
    st, d = post(s, "/api/favorites", {"favs": [{"mode": "ZELLO", "num": "Test Channel", "label": "Test"}]})
    check("NT save a Zello favorite", d.get("ok"), d)
    st, d = get(s, "/api/favorites")
    favs = d.get("favs") or d.get("favorites") or []
    idx = next((i for i, f in enumerate(favs) if f.get("mode") == "ZELLO"), None)
    check("NT Zello favorite listed", idx is not None, d)
    if idx is None: return
    st, d = post(s, "/api/connect", {"index": idx})
    check("NT favorite Connect links 1918 on Test Channel", d.get("ok") and override_env().get("ZELLO_CHANNEL") == "Test Channel" and wait(lambda: "1918" in links().get("652702", [])), d)
    st, d = post(s, "/api/disconnect", {"index": idx})
    check("NT favorite Disconnect unlinks 1918", d.get("ok") and wait(lambda: "1918" not in links().get("652702", [])), d)

def recorder_sched(s):
    far = [(time.localtime().tm_wday + 4) % 7]
    e = {"id": "zltest", "name": "Zello net", "days": far, "start": "06:00", "end": "07:00", "target": {"mode": "ZELLO", "num": "Ohio Hams"}, "format": "ulaw"}
    st, d = post(s, "/api/schedule/set", {"entry": e}); check("NR schedule a Zello recording", d.get("ok"), d)
    st, d = post(s, "/api/schedule/dryrun", {"id": "zltest"})
    check("NR dry run of the Zello entry: connect, start, stop, disconnect", [x["step"] for x in d.get("steps", [])] == ["connect", "start", "stop", "disconnect"] and d.get("result") == "ok", d)
    st, d = post(s, "/api/schedule/set", {"entry": dict(e, id="zlbad", target={"mode": "ZELLO", "num": "a|b"})})
    check("NR schedule refuses a bad Zello channel", not d.get("ok"), d)
    post(s, "/api/schedule/remove", {"id": "zltest"})

def pages(servers):
    print("\n=== Pages in headless Chromium (Zello tab / badge) ===")
    post(servers["nodecontrol"], "/api/action", {"action": "zello-connect", "channel": "Ohio Hams", "name": "Ohio"})
    wait(lambda: "1918" in links().get("652702", []))
    wait(lambda: "Channel is ready: Ohio Hams" in rd(f"{ST}/journal.jsonl")); time.sleep(4)
    def url(k): sp = servers[k].spec; return f"{sp['scheme']}://127.0.0.1:{sp['port']}/"
    jobs = [{"key": "nodecontrol", "tab": "Zello", "expect": ["Ohio Hams"]},
            {"key": "44helper", "tab": "Zello", "expect": ["kd8pgk-bridge", "1918"]},
            {"key": "sysmon", "tab": "Zello", "expect": ["1918", "Keyed:W8XYZ", "UnKeyed:W8XYZ"]},
            {"key": "nodetalker", "tab": "Listen", "expect": ["Ohio Hams"], "probe": "#ptt-info"},
            {"key": "noderecorder", "tab": None, "expect": []}]
    for j in jobs:
        j.update(url=url(j["key"]), cookie=C[j["key"]], shot=os.path.join(ST, f"shot_{j['key']}.png"))
    pw = subprocess.run(["node", os.path.join(FIX, "pages.js"), json.dumps(jobs)], capture_output=True, text=True, timeout=300,
                        env=dict(os.environ))
    try: res = json.loads(pw.stdout.strip().splitlines()[-1])
    except Exception: return check("page script ran", False, pw.stdout[-800:] + pw.stderr[-800:])
    for r in res:
        k = r["key"]
        if "tabCount" in r: check(f"{k} page: Zello tab found and opened", r.get("clicked"), r)
        check(f"{k} page: no page or console errors", not r["errs"] and not r.get("error"), r)
        check(f"{k} page: shows the Zello details", all(ok for _t, ok in r.get("mentions", [])), r.get("mentions"))
        check(f"{k} page: password never in the page or a password box", not r.get("passwordLeak") and not r.get("pwFields"), r)
        if "probe" in r: print(f"     {k} link line:", r["probe"])
    post(servers["nodecontrol"], "/api/action", {"action": "zello-disc"})


def health_mode(m):
    write(f"{ST}/health_mode", m)


def free_port():
    with ts.socket.socket() as sk:
        sk.bind(("127.0.0.1", 0))
        return sk.getsockname()[1]


def ast(cmd):
    subprocess.run([os.path.join(FIX, "bin", "asterisk"), "-rx", cmd], env=dict(os.environ, ZL_STATE=ST), capture_output=True)


def timed(fn):
    t = time.time()
    v = fn()
    return v, time.time() - t


def health(servers):
    print("\n=== G4ZWH health port (HEALTH_PORT 8099) ===")
    hs, sm, ncs = servers["44helper"], servers["sysmon"], servers["nodecontrol"]
    env0 = rd(OVR)
    def sm_status():
        return get(sm, "/api/zello")[1].get("status", {})
    def nc_live():
        return get(ncs, "/api/status")[1].get("zello") or {}
    def verify():
        d = get(hs, "/api/zello/verify")[1]
        return d, {c["id"]: c for c in d["checks"]}
    def badge(s):
        return (get(s, "/api/status")[1].get("link") or {}).get("label", "")
    try:
        health_mode("ok")
        check("health: bridge up with HEALTH_PORT 8099", override_env().get("HEALTH_PORT") == "8099" and wait(lambda: port_busy(8099)), override_env().get("HEALTH_PORT"))
        with urllib.request.urlopen("http://127.0.0.1:8099/", timeout=3) as r:
            hp = json.loads(r.read())
        check("health: page answers ok, logged in, channel ready", hp.get("ok") and hp["zello"]["logged_in"] and hp["zello"]["channel_ready"], hp)
        stt = sm_status()
        check("health ok: SysMon reads it (ok, logged in, ready)", stt.get("health") == {"ok": True, "logged_in": True, "channel_ready": True} and stt.get("channel_ready"), stt.get("health"))
        d, by = verify()
        check("health ok: 44h Verify health check passes", by.get("health", {}).get("status") == "pass", by.get("health"))
        check("health ok: NC ready", wait(lambda: nc_live().get("ready")), nc_live())

        ast("rpt cmd 652702 ilink 3 1918")
        health_mode("notready")
        stt = sm_status()
        check("health not ready: SysMon trusts the page over the journal (channel not ready)",
              stt.get("health", {}).get("ok") is False and stt.get("authenticated") is True and stt.get("channel_ready") is False, stt)
        d, by = verify()
        check("health not ready: 44h Verify warns (not fails) and shows the page's state",
              by.get("health", {}).get("status") == "warn" and "not ok" in by["health"].get("detail", json.dumps(by["health"])) and d["ok"], by.get("health"))
        check("health not ready: NC logged in but not ready", wait(lambda: (lambda z: z.get("logged_in") and z.get("ready") is False)(nc_live())), nc_live())
        for k, lbl in (("nodetalker", "NT"), ("noderecorder", "NR")):
            check(f"health not ready: {lbl} link badge says not ready", wait(lambda: "not ready" in badge(servers[k]), 15), badge(servers[k]))

        health_mode("garbage")
        stt = sm_status()
        check("health not JSON: SysMon reports a health error and falls back to the journal",
              stt.get("health", {}).get("ok") is False and stt["health"].get("error") and stt.get("channel_ready") is True, stt)
        d, by = verify()
        check("health not JSON: 44h Verify warns", by.get("health", {}).get("status") == "warn", by.get("health"))
        for k, lbl in (("nodetalker", "NT"), ("noderecorder", "NR")):
            check(f"health not JSON: {lbl} badge back to the channel alone", wait(lambda: badge(servers[k]) and "not ready" not in badge(servers[k]), 15), badge(servers[k]))

        health_mode("slow")
        stt, t = timed(sm_status)
        check("health hung: SysMon answers in time with a time-out error", t < 10 and stt.get("health", {}).get("ok") is False and "timed out" in str(stt["health"].get("error", "")), (round(t, 1), stt.get("health")))
        (d, by), t = timed(verify)
        check("health hung: 44h Verify answers in time and warns", t < 12 and by.get("health", {}).get("status") == "warn", (round(t, 1), by.get("health")))
        z, t = timed(nc_live)
        check("health hung: NC status answers in time", t < 10 and z.get("running"), (round(t, 1), z))
        health_mode("ok")
        time.sleep(6.5)

        port = free_port()
        set_override("HEALTH_PORT", str(port))
        stt = sm_status()
        check("health port with nothing on it: SysMon health error, journal still says ready",
              stt.get("health", {}).get("ok") is False and stt["health"].get("error") and stt.get("channel_ready") is True, stt)
        d, by = verify()
        check("health port with nothing on it: 44h Verify warns 'No answer on 127.0.0.1:<port>'",
              by.get("health", {}).get("status") == "warn" and f"127.0.0.1:{port}" in json.dumps(by["health"]), by.get("health"))
        check("health port changed, not restarted: 44h Verify values check names HEALTH_PORT",
              by.get("values", {}).get("status") == "fail" and "HEALTH_PORT" in json.dumps(by["values"]), by.get("values"))

        write(OVR, "\n".join(ln for ln in env0.splitlines() if "HEALTH_PORT=" not in ln) + "\n")
        stt = sm_status()
        check("no HEALTH_PORT (upstream): SysMon reads no health page, status from the journal",
              stt.get("health") is None and stt.get("authenticated") and stt.get("channel_ready"), stt)
        d, by = verify()
        check("no HEALTH_PORT (upstream): 44h Verify has no health check", "health" not in by, list(by))
        check("no HEALTH_PORT (upstream): NC ready from the journal", wait(lambda: nc_live().get("ready")), nc_live())
    finally:
        health_mode("ok")
        write(OVR, env0)
        ast("rpt cmd 652702 ilink 1 1918")



def playwright_ready():
    return bool(shutil.which("node")) and subprocess.run(
        ["node", "-e", "require(process.env.ASL_TEST_PLAYWRIGHT_MODULE || 'playwright')"],
        capture_output=True, env=dict(os.environ)).returncode == 0


class ZelloLive(unittest.TestCase):
    servers = {}
    snaps = {}
    ami = None

    @classmethod
    def setUpClass(cls):
        global ST, SHARED
        if os.geteuid() != 0:
            raise unittest.SkipTest("the live Zello tests run as root (they write a fake node into the system folders)")
        if not PW:
            raise unittest.SkipTest("set ASL_TEST_ROOT_PASSWORD (the root account must have that password)")
        ST = tempfile.mkdtemp(prefix="zlstate-")
        SHARED = tempfile.mkdtemp(prefix="zlstub-")
        cls.snaps = {d: snapshot(d) for d in KEEP}
        try:
            fixture_up()
            cls.ami = subprocess.Popen([sys.executable, os.path.join(FIX, "fakeami.py"), os.path.join(FIX, "bin", "asterisk"), "5038"],
                                       env=dict(os.environ, ZL_STATE=ST))
            time.sleep(0.5)
            cls.servers = {k: S(k) for k in ("44helper", "sysmon", "nodecontrol", "nodetalker", "noderecorder")}
            for s in cls.servers.values():
                s.start(timeout=60)
            for k, s in cls.servers.items():
                C[k] = login(s)
        except BaseException:
            cls.tearDownClass()
            raise

    @classmethod
    def tearDownClass(cls):
        for s in cls.servers.values():
            s.stop()
        cls.servers = {}
        if SHARED:
            systemctl("stop", "asl-zello-bridge")
        if cls.ami:
            cls.ami.terminate()
            cls.ami.wait(timeout=10)
        fixture_down()
        for d, snap in cls.snaps.items():
            restore(d, snap)
        shutil.rmtree(ST, ignore_errors=True)
        shutil.rmtree(SHARED, ignore_errors=True)

    def run_step(self, fn, *keys):
        del FAILS[:]
        fn(*[self.servers[k] for k in keys])
        self.assertEqual(FAILS, [], f"{len(FAILS)} check(s) failed:\n" + "\n".join(FAILS))

    def test_1_44helper_account_test_wiring_and_verify(self):
        self.run_step(h44, "44helper")

    def test_2_sysmon_zello_tab(self):
        self.run_step(sysmon, "sysmon")

    def test_3_nodecontrol_connect_favorites_disconnect(self):
        self.run_step(nc, "nodecontrol")

    def test_4_nodetalker_tune_badge_favorites(self):
        self.run_step(lambda s: (talker(s, "NT"), talker_favs(s)), "nodetalker")

    def test_5_noderecorder_tune_badge_schedule(self):
        self.run_step(lambda s: (talker(s, "NR"), recorder_sched(s)), "noderecorder")

    def test_6_pages_in_headless_chromium(self):
        if not playwright_ready():
            self.skipTest("playwright is not installed (set ASL_TEST_PLAYWRIGHT_MODULE)")
        del FAILS[:]
        pages(self.servers)
        self.assertEqual(FAILS, [], "\n".join(FAILS))

    def test_7_g4zwh_health_port(self):
        del FAILS[:]
        health(self.servers)
        self.assertEqual(FAILS, [], f"{len(FAILS)} check(s) failed:\n" + "\n".join(FAILS))

    def test_8_server_logs_have_no_errors(self):
        del FAILS[:]
        for k, s in self.servers.items():
            log = rd(s.log_path)
            errs = [ln for ln in log.splitlines() if "Traceback" in ln or " ERROR " in ln or "Unhandled" in ln]
            check(f"{k} server log has no tracebacks or errors", not errs, "\n".join(errs[:8]) + "\n" + log[-1500:])
        self.assertEqual(FAILS, [], "\n".join(FAILS))


if __name__ == "__main__":
    unittest.main(verbosity=2)

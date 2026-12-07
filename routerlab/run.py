#!/usr/bin/env python3
import hashlib
import http.client
import http.server
import json
import os
import shutil
import signal
import subprocess
import sys
import threading
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import lab

REPO = os.path.dirname(HERE)


TOOL = os.path.join(REPO, sorted(p for p in os.listdir(REPO) if p.startswith("routerflasher_v") and p.endswith(".py"))[-1])
ROOT_PW = "labroot"
VPORT = 8081


def fw_bytes(kind, version, size=3_500_000, board="ar300m16"):
    head = b"hsqs" + ("RFLAB-FW kind=%s version=%s board=%s\n" % (kind, version, board)).encode()
    seed = hashlib.sha256(head).digest()
    body = (seed * (size // 32 + 1))[: size - len(head)]
    return head + body


OW_V = "24.10.0"
OW_OLD = "23.05.5"
OW_NAME = "openwrt-%s-ath79-generic-glinet_gl-ar300m16-squashfs-sysupgrade.bin" % OW_V
OW_OLD_NAME = "openwrt-%s-ath79-generic-glinet_gl-ar300m-nor-squashfs-sysupgrade.bin" % OW_OLD
GL_NAME = "openwrt-ar300m16-4.3.25-0614-1718335000.bin"
GL_PIN = "openwrt-ar300m16-3.216-0321-1679391734.bin"
FILES = {
    "/releases/%s/targets/ath79/generic/%s" % (OW_V, OW_NAME): fw_bytes("openwrt", OW_V),
    "/releases/%s/targets/ath79/generic/%s" % (OW_OLD, OW_OLD_NAME): fw_bytes("openwrt", OW_OLD),
    "/fw/" + GL_NAME: fw_bytes("glinet", "4.3.25"),
    "/fw/" + GL_PIN: fw_bytes("glinet", "3.216"),
}
VENDOR = {"bad_hash": False}


def sha(b):
    return hashlib.sha256(b).hexdigest()


def vendor_server():
    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def reply(self, code, body, ctype="application/json"):
            data = body if isinstance(body, bytes) else body.encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            p = self.path
            if p == "/.versions.json":
                return self.reply(200, json.dumps({"stable_version": OW_V, "oldstable_version": OW_OLD,
                                                    "versions_list": [OW_V, OW_OLD, "24.10.0-rc7", "22.03.7"]}))
            for v, pid, name in ((OW_V, "glinet_gl-ar300m16", OW_NAME), (OW_OLD, "glinet_gl-ar300m-nor", OW_OLD_NAME)):
                if p == "/releases/%s/targets/ath79/generic/profiles.json" % v:
                    path = "/releases/%s/targets/ath79/generic/%s" % (v, name)
                    return self.reply(200, json.dumps({"target": "ath79/generic", "version_code": "r1", "profiles": {
                        pid: {"titles": [{"vendor": "GL.iNet", "model": "GL-AR300M16"}], "images": [
                            {"name": name, "sha256": sha(FILES[path]), "type": "sysupgrade", "filesystem": "squashfs"},
                            {"name": name.replace("sysupgrade", "factory"), "sha256": "0" * 64, "type": "factory"}]},
                        "glinet_gl-ar300m-nand": {"images": [{"name": "openwrt-%s-ath79-nand-glinet_gl-ar300m-nand-squashfs-sysupgrade.bin" % v,
                                                              "sha256": "1" * 64, "type": "sysupgrade"}]}}}))
            if p == "/releases/22.03.7/targets/ath79/generic/profiles.json":
                return self.reply(404, "not found", "text/plain")
            if p == "/router/ar300m16":
                gsha = sha(FILES["/fw/" + GL_NAME])
                if VENDOR["bad_hash"]:
                    gsha = "f" * 64
                html = ("<html><body><h2>GL-AR300M16</h2><table><tr><td>4.3.25</td>"
                        '<td><a href="http://127.0.0.1:%d/fw/%s">Download</a></td><td>SHA256: %s</td></tr>'
                        '<tr><td>4.3.25 (img)</td><td><a href="/fw/%s">img</a></td></tr></table></body></html>'
                        % (VPORT, GL_NAME, gsha, GL_NAME.replace(".bin", ".img")))
                return self.reply(200, html, "text/html")
            if p in FILES:
                return self.reply(200, FILES[p], "application/octet-stream")
            self.reply(404, "not found", "text/plain")

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", VPORT), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


class Tool:
    def __init__(self, name, extra_env=None):
        self.dir = "/tmp/rfl/data-" + name
        shutil.rmtree(self.dir, ignore_errors=True)
        os.makedirs(self.dir)
        shadow = "/tmp/rfl/shadow"
        h = subprocess.run(["openssl", "passwd", "-6", ROOT_PW], capture_output=True, text=True).stdout.strip()
        with open("/etc/shadow") as fh:
            lines = [("root:%s:" % h) + l.split(":", 2)[2] if l.startswith("root:") else l for l in fh]
        with open(shadow, "w") as fh:
            fh.writelines(lines)
        os.chmod(shadow, 0o640)
        base = "http://127.0.0.1:%d" % VPORT
        env = dict(os.environ, ROUTERFLASHER_DIR=self.dir, ROUTERFLASHER_OPENWRT_BASE=base,
                   ROUTERFLASHER_GL_PAGES=base + "/router/ar300m16", ROUTERFLASHER_GL_FILEBASE=base + "/fw/",
                   ROUTERFLASHER_EXTRA_NICS="rfpc0,rfwan0")
        env.update(extra_env or {})
        self.log = open("/tmp/rfl/tool-%s.log" % name, "w")
        self.p = subprocess.Popen(["unshare", "-m", "sh", "-c", "mount --bind %s /etc/shadow && exec python3 %s" % (shadow, TOOL)],
                                  env=env, stdout=self.log, stderr=subprocess.STDOUT)
        self.cookie = ""
        for _ in range(50):
            try:
                self.req("GET", "/api/ping")
                break
            except OSError:
                time.sleep(0.2)

    def req(self, method, path, body=None, raw=False, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", 5555, timeout=120)
        h = {"Host": "127.0.0.1:5555"}
        if method == "POST":
            h["X-Requested-With"] = "XMLHttpRequest"
            h["Content-Type"] = "application/json"
        if self.cookie:
            h["Cookie"] = self.cookie
        h.update(headers or {})
        c.request(method, path, json.dumps(body) if body is not None else None, h)
        r = c.getresponse()
        data = r.read()
        sc = r.getheader("Set-Cookie")
        if sc:
            self.cookie = sc.split(";")[0]
        c.close()
        if raw:
            return r.status, data, r
        try:
            return r.status, json.loads(data)
        except ValueError:
            return r.status, data.decode("utf-8", "replace")

    def login(self, pw=ROOT_PW):
        return self.req("POST", "/api/login", {"password": pw})

    def wait_job(self, timeout=900, during=None):
        t0 = time.time()
        while time.time() - t0 < timeout:
            st, job = self.req("GET", "/api/job")
            if during:
                during(job)
            if job["state"] in ("done", "failed"):
                return job
            time.sleep(0.5)
        raise TimeoutError("job did not finish")

    def step(self, sid, during=None, **extra):
        st, r = self.req("POST", "/api/step/run", dict(extra, step=sid))
        if st != 200:
            print("  %-9s REFUSED %d %s" % (sid, st, r.get("message") if isinstance(r, dict) else r), flush=True)
            return None
        t0 = time.time()
        job = self.wait_job(during=during)
        show(sid, job, time.time() - t0)
        return job

    def stop(self):
        self.p.terminate()
        try:
            self.p.wait(10)
        except subprocess.TimeoutExpired:
            self.p.kill()
        self.log.close()


def show(label, job, secs):
    print("  %-9s %-6s (%.1f s)" % (label, job["state"].upper(), secs), flush=True)
    for t in job.get("tests") or []:
        mark = {"pass": "ok  ", "warn": "WARN", "fail": "FAIL"}[t["level"]]
        print("      %s %s%s" % (mark, t["name"], (" - " + t["detail"][:170]) if t["detail"] else ""), flush=True)


def dl(tool, item_id):
    st, r = tool.req("POST", "/api/firmware/download", {"id": item_id})
    assert st == 200, r
    t0 = time.time()
    job = tool.wait_job()
    show("download", job, time.time() - t0)
    return job


def ok(job):
    return job is not None and job["state"] == "done"


RESULTS = []


def check(name, cond, detail=""):
    RESULTS.append((name, bool(cond), detail))
    print("  CHECK %-4s %s %s" % ("ok" if cond else "FAIL", name, detail), flush=True)
    return cond


def pc(cmd):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True).stdout


def fresh_router(kind="stock", version="3.216", pw=lab.ROUTER_PW, flags=None):
    lab.call("flags", flags=flags or {})
    lab.call("uboot_variant", variant="")
    lab.call("boot", kind=kind, version=version, password=pw)
    pc("pkill dhclient; ip addr flush dev rfpc0; ip route del default dev rfpc0 2>/dev/null")
    pc("timeout 30 dhclient -1 rfpc0")
    print("  [pc] rfpc0: %s" % pc("ip -br addr show rfpc0").strip(), flush=True)


def common_front(t, fw_id, pw=lab.ROUTER_PW):
    st, r = t.login()
    check("login", st == 200, r)
    t.step("preflight")
    t.req("POST", "/api/settings", {"password": pw})
    loc = t.step("locate")
    if not ok(loc):
        return False
    st, r = t.req("POST", "/api/firmware/lookup", {})
    print("  lookup: %d items, errors %s" % (len(r["items"]), r["errors"]), flush=True)
    for i in r["items"]:
        print("     %-8s %-8s %s verified=%s" % (i["source"], i["version"], i["name"], i["verified"]), flush=True)
    item = next((i for i in r["items"] if i["name"] == fw_id), None)
    if not check("image listed", item is not None, fw_id):
        return False
    if not ok(dl(t, item["id"])):
        return False
    st, r = t.req("POST", "/api/settings", {"fw": fw_id})
    check("fw selected", st == 200, r if st != 200 else "")
    return ok(t.step("firmware"))


def tail(t, flash_during=None):
    for sid in ("restore", "wait", "verify", "report"):
        j = t.step(sid)
        if not ok(j):
            return False
    st, data, _ = t.req("GET", "/api/report", raw=True)
    check("report download", st == 200 and b"RouterFlasher" in data, "%d bytes" % len(data))
    return True


def a_to_openwrt():
    fresh_router()
    t = Tool("a1")
    try:
        if not common_front(t, OW_NAME):
            return
        st, s = t.req("GET", "/api/state")
        check("method A suggested", s["settings"]["method"] == "A", s["settings"]["method"])
        for sid in ("network", "backup", "stage"):
            if not ok(t.step(sid)):
                return
        if not ok(t.step("flash", confirm="FLASH")):
            return
        tail(t)
        st, s = t.req("GET", "/api/state")
        r = lab.call("state")["state"]
        check("router now runs OpenWrt %s" % OW_V, r["fw"] == {"kind": "openwrt", "version": OW_V}, r["fw"])
        check("flashed by sysupgrade -n", r["flashes"] and r["flashes"][-1]["via"] == "sysupgrade" and not r["flashes"][-1]["keep"])
        bk = s["backup"]
        check("backup has u-boot, env, firmware, art", sorted(f.split("-", 1)[1] for f in bk["files"] if f.startswith("mtd")) ==
              sorted(["u-boot.bin", "u-boot-env.bin", "firmware.bin", "art.bin"]), list(bk["files"]))
        art = os.path.join(bk["folder"], "mtd5-art.bin")
        check("art backup equals router's art", open(art, "rb").read() == open(lab.ROOT + "/dev/mtd5", "rb").read())
    finally:
        t.stop()


def a_to_glinet():
    fresh_router()
    t = Tool("a2")
    try:
        if not common_front(t, GL_NAME):
            return
        for sid in ("network", "backup", "stage"):
            if not ok(t.step(sid)):
                return
        if not ok(t.step("flash", confirm="FLASH")):
            return
        tail(t)
        r = lab.call("state")["state"]
        check("router now runs GL.iNet 4.3.25", r["fw"] == {"kind": "stock", "version": "4.3.25"}, r["fw"])
    finally:
        t.stop()


def b_recovery(variant=""):
    fresh_router()
    lab.call("uboot_variant", variant=variant)
    t = Tool("b" + (variant or "1"))
    try:
        if not common_front(t, OW_NAME):
            return
        t.req("POST", "/api/settings", {"method": "B"})
        if not ok(t.step("network")):
            return
        print("  [pc] rfpc0: %s" % pc("ip -br addr show rfpc0").strip(), flush=True)
        pressed = {"done": False}

        def press(job):
            if not pressed["done"] and any("Hold the reset" in l for l in job.get("log", [])):
                pressed["done"] = True
                time.sleep(2)
                print("  [user] holds reset while powering on", flush=True)
                lab.call("reset")
        if not ok(t.step("stage", during=press)):
            return
        if not ok(t.step("flash", confirm="FLASH")):
            return
        tail(t)
        r = lab.call("state")["state"]
        check("router now runs OpenWrt %s" % OW_V, r["fw"] == {"kind": "openwrt", "version": OW_V}, r["fw"])
        check("flashed by U-Boot", r["flashes"] and r["flashes"][-1]["via"] == "uboot")
        check("temporary address removed", "192.168.1.2/24" not in pc("ip -br addr show rfpc0"), pc("ip -br addr show rfpc0").strip())
    finally:
        t.stop()


def tests_of(job):
    return {t["name"]: t for t in (job or {}).get("tests") or []}


def lvl(job, name):
    t = tests_of(job).get(name)
    return t["level"] if t else None


def front_to_locate(t, pw=lab.ROUTER_PW):
    t.login()
    t.step("preflight")
    t.req("POST", "/api/settings", {"password": pw})
    return t.step("locate")


def e_wrongpw():
    fresh_router()
    t = Tool("wrongpw")
    try:
        j = front_to_locate(t, pw="nope")
        check("wrong pw: ssh login is a warning", lvl(j, "Logged in to the router over ssh") == "warn")
        check("wrong pw: hint names the password", "password" in tests_of(j)["Logged in to the router over ssh"]["detail"])
        check("wrong pw: model not confirmed -> locate fails", j["state"] == "failed")
        t.req("POST", "/api/settings", {"label_ok": True})
        j = t.step("locate")
        check("wrong pw + label ticked: locate passes", ok(j))
        st, r = t.req("POST", "/api/firmware/lookup", {})
        item = next(i for i in r["items"] if i["name"] == OW_NAME)
        dl(t, item["id"])
        t.req("POST", "/api/settings", {"fw": OW_NAME})
        t.step("firmware")
        t.step("network")
        j = t.step("backup")
        check("wrong pw: backup fails on ssh login", j["state"] == "failed" and lvl(j, "Logged in to the router over ssh") == "fail")
        st, r = t.req("POST", "/api/step/skip", {"step": "backup", "confirm": "no"})
        check("backup skip needs NO BACKUP", st == 409, r)
        st, r = t.req("POST", "/api/step/skip", {"step": "backup", "confirm": "NO BACKUP"})
        check("backup skip accepted", st == 200, r)
        j = t.step("stage")
        check("wrong pw: stage fails on ssh", j["state"] == "failed")
        st, r = t.req("POST", "/api/step/run", {"step": "flash", "confirm": "FLASH"})
        check("flash refused while stage failed", st == 409 and "Prepare" in r["message"], r)
    finally:
        t.stop()


def e_nand():
    fresh_router(flags={"nand": True})
    t = Tool("nand")
    try:
        j = front_to_locate(t)
        check("nand: NOR-only test fails", lvl(j, "Flash is NOR only (no NAND)") == "fail")
        check("nand: model test fails", lvl(j, "Model is confirmed as GL.iNet GL-AR300M16") == "fail")
        t.req("POST", "/api/settings", {"label_ok": True})
        j = t.step("locate")
        check("nand: ticking the label does not override", j["state"] == "failed")
    finally:
        t.stop()


def through_stage(t, fw=OW_NAME, skip_backup=False):
    if not common_front(t, fw):
        return None
    t.step("network")
    if skip_backup:
        t.req("POST", "/api/step/skip", {"step": "backup", "confirm": "NO BACKUP"})
    else:
        t.step("backup")
    return t.step("stage")


def e_reject():
    fresh_router(flags={"reject": True})
    t = Tool("reject")
    try:
        j = through_stage(t, skip_backup=True)
        check("reject: sysupgrade -T fails the stage", j and lvl(j, "Router accepts the image (sysupgrade -T)") == "fail")
        check("reject: hint suggests Method B", j and "Method B" in tests_of(j)["Router accepts the image (sysupgrade -T)"]["detail"])
        r = lab.call("state")["state"]
        check("reject: router not flashed", r["fw"]["kind"] == "stock" and r["fw"]["version"] == "3.216")
    finally:
        t.stop()
        lab.call("flags", flags={})


def e_noscp():
    fresh_router(flags={"no_scp": True})
    t = Tool("noscp")
    try:
        j = through_stage(t, skip_backup=True)
        d = tests_of(j).get("Image copied to /tmp/fw.bin", {})
        check("no scp: falls back to the ssh pipe", d.get("level") == "pass" and "ssh pipe" in d.get("detail", ""), d.get("detail"))
        check("no scp: copy identical", lvl(j, "Copy on the router is identical") == "pass")
    finally:
        t.stop()
        lab.call("flags", flags={})


def e_off():
    fresh_router()
    lab.call("power", on=False)
    t = Tool("off")
    try:
        j = front_to_locate(t)
        d = tests_of(j).get("Network port chosen", {})
        check("off: refuses the internet port and names the dark one", j["state"] == "failed" and d.get("level") == "fail"
              and "rfwan0" in d.get("detail", "") and "rfpc0 has no link" in d.get("detail", ""), d.get("detail"))
        st, r = t.req("POST", "/api/whereami", {"nic": "rfpc0"})
        check("off: where am I finds nothing", st == 200 and r["found"] is None, [p["ip"] + ":" + p["state"] for p in r["probes"]])
    finally:
        t.stop()
        lab.call("power", on=True)
        time.sleep(lab.REBOOT_S + 3)


def e_sshoff():
    fresh_router(flags={"ssh_off": True})
    t = Tool("sshoff")
    try:
        j = front_to_locate(t)
        check("ssh off: login is a warning", lvl(j, "Logged in to the router over ssh") == "warn")
        check("ssh off: hint says ssh is off", "ssh is turned off" in tests_of(j)["Logged in to the router over ssh"]["detail"],
              tests_of(j)["Logged in to the router over ssh"]["detail"])
        t.req("POST", "/api/settings", {"label_ok": True})
        j = t.step("locate")
        st, r = t.req("POST", "/api/firmware/lookup", {})
        dl(t, next(i for i in r["items"] if i["name"] == OW_NAME)["id"])
        t.req("POST", "/api/settings", {"fw": OW_NAME})
        t.step("firmware")
        j = t.step("network")
        check("ssh off: Method A network step fails on port 22", lvl(j, "ssh port is open") == "fail")
    finally:
        t.stop()
        lab.call("flags", flags={})


def e_uboot_start():
    fresh_router()
    lab.call("reset")
    time.sleep(5)
    t = Tool("ubootstart")
    try:
        front_to_locate(t)
        st, s = t.req("GET", "/api/state")
        check("already in U-Boot: found", s["locate"].get("state") == "uboot", s["locate"].get("state"))
        check("already in U-Boot: Method B suggested", s["settings"]["method"] == "B", s["settings"]["method"])
    finally:
        t.stop()


def e_badhash():
    fresh_router()
    VENDOR["bad_hash"] = True
    t = Tool("badhash")
    try:
        t.login()
        st, r = t.req("POST", "/api/firmware/lookup", {})
        item = next(i for i in r["items"] if i["name"] == GL_NAME)
        j = dl(t, item["id"])
        check("bad vendor hash: download fails", j["state"] == "failed" and lvl(j, "SHA-256 matches the vendor's value") == "fail")
        st, r = t.req("GET", "/api/firmware/library")
        check("bad vendor hash: not saved", not any(f["name"] == GL_NAME for f in r["files"]), [f["name"] for f in r["files"]])
    finally:
        VENDOR["bad_hash"] = False
        t.stop()


def e_unverified():
    fresh_router()
    t = Tool("pin")
    try:
        t.login()
        st, r = t.req("POST", "/api/firmware/lookup", {})
        item = next(i for i in r["items"] if i["name"] == GL_PIN)
        j = dl(t, item["id"])
        check("pinned build: downloads with a warning", j["state"] == "done" and lvl(j, "SHA-256 published by the vendor") == "warn")
        t.req("POST", "/api/settings", {"fw": GL_PIN})
        j = t.step("firmware")
        check("unverified needs the tick (blocked)", j is None or j["state"] == "failed")
    finally:
        t.stop()


def e_import_and_routes():
    fresh_router()
    t = Tool("routes")
    try:
        st, r = t.req("GET", "/api/state")
        check("GET without login is 401", st == 401)
        st, r = t.req("POST", "/api/settings", {"method": "A"}, headers={"X-Requested-With": ""})
        check("POST without XHR header is 403", st == 403)
        st, r = t.req("GET", "/api/ping", headers={"Host": "evil.example:5555"})
        check("bad Host is refused", st == 400)
        st, r = t.login("wrong")
        check("wrong PC password is 401", st == 401)
        st, r = t.login()
        check("right PC password logs in", st == 200)
        for path in ("/api/state", "/api/nics", "/api/firmware/lookup", "/api/firmware/library", "/api/job"):
            t0 = time.time()
            st, r = t.req("GET", path)
            check("GET %s" % path, st == 200 and time.time() - t0 < 2, "%d in %.2fs" % (st, time.time() - t0))
        st, r = t.req("GET", "/api/report")
        check("report before the Report step is 404 with a message", st == 404 and "message" in r)
        st, r = t.req("GET", "/api/nics")
        names = {n["name"]: n for n in r["nics"]}
        check("nics list both ports", set(names) >= {"rfpc0", "rfwan0"}, list(names))
        check("internet port shows its gateway", names.get("rfwan0", {}).get("gateways") == ["10.99.0.1"], names.get("rfwan0"))
        for body, why in (({"router_ip": "8.8.8.8"}, "public router address"), ({"method": "C"}, "method C"),
                          ({"nic": "bad name!"}, "bad port name"), ({"fw": "nothere.bin"}, "image not in library"),
                          ({"password": "a\nb"}, "newline in password")):
            st, r = t.req("POST", "/api/settings", body)
            check("settings refuses %s" % why, st == 400 and "message" in r, r)
        st, r = t.req("POST", "/api/step/run", {"step": "nope"})
        check("unknown step refused", st == 409)
        st, r = t.req("POST", "/api/step/run", {"step": "flash"})
        check("flash refused before earlier steps", st == 409, r)
        st, r = t.req("POST", "/api/step/skip", {"step": "stage", "confirm": "NO BACKUP"})
        check("only the backup can be skipped", st == 409)
        st, r = t.req("POST", "/api/firmware/download", {"id": "openwrt:none"})
        j = t.wait_job()
        check("download of an unknown id fails", j["state"] == "failed")
        work = "/tmp/rfl/import"
        shutil.rmtree(work, ignore_errors=True)
        os.makedirs(work)
        good = os.path.join(work, "openwrt-ar300m16-4.3.99-0101-1700000000.bin")
        with open(good, "wb") as fh:
            fh.write(fw_bytes("glinet", "4.3.99"))
        img = os.path.join(work, "openwrt-ar300m16-4.3.99-0101-1700000000.img")
        shutil.copy(good, img)
        html = os.path.join(work, "openwrt-ar300m16-4.3.98-0101-1700000000.bin")
        with open(html, "w") as fh:
            fh.write("<!DOCTYPE html><html>" + "x" * 3_000_000 + "</html>")
        big = os.path.join(work, "openwrt-ar300m16-4.3.97-0101-1700000000.bin")
        with open(big, "wb") as fh:
            fh.write(b"hsqs" + b"\0" * (17 * 1024 * 1024))
        for path, want, label in ((good, "done", "good local file"), (img, "failed", ".img file"),
                                  (html, "failed", "HTML saved as .bin"), (big, "failed", "image larger than the flash"),
                                  ("/etc/passwd", "failed", "unsafe name"), (work + "/missing.bin", "failed", "missing file")):
            st, r = t.req("POST", "/api/firmware/import", {"path": path})
            j = t.wait_job() if st == 200 else {"state": "refused"}
            check("import %s -> %s" % (label, want), j["state"] == want, [x["name"] + ":" + x["level"] for x in j.get("tests", []) if x["level"] != "pass"])
        st, r = t.req("GET", "/api/firmware/library")
        check("imported file is in the library, not verified", any(f["name"] == os.path.basename(good) and not f["verified"] for f in r["files"]))
        t.req("POST", "/api/settings", {"fw": os.path.basename(good)})
        st, r = t.req("POST", "/api/firmware/remove", {"name": os.path.basename(good)})
        check("cannot remove the selected image", st == 400, r)
        t.req("POST", "/api/settings", {"fw": ""})
        st, r = t.req("POST", "/api/firmware/remove", {"name": os.path.basename(good)})
        check("remove works when not selected", st == 200, r)
        st, r = t.req("POST", "/api/firmware/remove", {"name": "../etc/passwd"})
        check("remove refuses a path", st == 400)
        st, r = t.req("POST", "/api/net/restore", {})
        check("net restore with nothing to undo", st == 200 and r["ok"], r)
        st, r = t.req("POST", "/api/reset", {})
        check("reset", st == 200)
        t2cookie = t.cookie
        st, r = t.login()
        st, r = t.req("POST", "/api/logout", {})
        check("logout", st == 200)
        t.cookie = t2cookie
        st, r = t.req("GET", "/api/state")
        check("logout ended the other session too", st == 401)
        st, data, resp = t.req("GET", "/", raw=True)
        check("page served with CSP", st == 200 and "font-src" in (resp.getheader("Content-Security-Policy") or ""))
    finally:
        t.stop()


def e_cancel_recovery():
    fresh_router()
    t = Tool("cancel")
    try:
        if not common_front(t, OW_NAME):
            return
        t.req("POST", "/api/settings", {"method": "B"})
        t.step("network")
        st, r = t.req("POST", "/api/step/run", {"step": "stage"})
        time.sleep(4)
        st, r = t.req("POST", "/api/job/cancel", {})
        t0 = time.time()
        j = t.wait_job()
        check("cancel stops the recovery wait quickly", j["state"] == "failed" and time.time() - t0 < 10, "%.1fs" % (time.time() - t0))
        st, r = t.req("POST", "/api/net/restore", {})
        check("net restore removes 192.168.1.2", st == 200 and "192.168.1.2/24" not in pc("ip -br addr show rfpc0"), pc("ip -br addr show rfpc0").strip())
    finally:
        t.stop()


def e_sigterm_restores():
    fresh_router()
    t = Tool("sigterm")
    try:
        if not common_front(t, OW_NAME):
            return
        t.req("POST", "/api/settings", {"method": "B"})
        t.step("network")
        check("temp address set", "192.168.1.2/24" in pc("ip -br addr show rfpc0"))
    finally:
        t.p.send_signal(signal.SIGTERM)
        t.p.wait(60)
        check("SIGTERM removed the temp address", "192.168.1.2/24" not in pc("ip -br addr show rfpc0"), pc("ip -br addr show rfpc0").strip())


def a_from_openwrt():
    fresh_router(kind="openwrt", version="23.05.5", pw="")
    t = Tool("fromow")
    try:
        if not common_front(t, GL_NAME, pw=""):
            return
        st, s = t.req("GET", "/api/state")
        check("openwrt router found at 192.168.1.1", s["locate"].get("state") == "openwrt", s["locate"])
        for sid in ("network", "backup", "stage"):
            if not ok(t.step(sid)):
                return
        if not ok(t.step("flash", confirm="FLASH")):
            return
        tail(t)
        r = lab.call("state")["state"]
        check("router back on GL.iNet 4.3.25", r["fw"] == {"kind": "stock", "version": "4.3.25"}, r["fw"])
    finally:
        t.stop()


def b_from_openwrt():
    fresh_router(kind="openwrt", version="23.05.5", pw="")
    t = Tool("bfromow")
    try:
        if not common_front(t, OW_NAME, pw=""):
            return
        t.req("POST", "/api/settings", {"method": "B"})
        j = t.step("network")
        check("B with a lease from the OpenWrt router is allowed", ok(j))
    finally:
        t.stop()


def e_wrongport():
    fresh_router()
    t = Tool("wrongport")
    try:
        t.login()
        t.req("POST", "/api/settings", {"nic": "rfwan0"})
        t.step("preflight")
        j = t.step("locate")
        check("wrong port: locate fails", j["state"] == "failed")
        check("wrong port: internet warning shown", lvl(j, "Not your internet connection") in ("warn", "fail"))
    finally:
        t.stop()


def e_badboard():
    fresh_router()
    t = Tool("badboard")
    try:
        t.login()
        work = "/tmp/rfl/import2"
        shutil.rmtree(work, ignore_errors=True)
        os.makedirs(work)
        bad = os.path.join(work, "openwrt-ar300m16-4.3.96-0101-1700000000.bin")
        with open(bad, "wb") as fh:
            fh.write(fw_bytes("glinet", "4.3.96", board="ar750s"))
        t.req("POST", "/api/firmware/import", {"path": bad})
        t.wait_job()
        t.step("preflight")
        t.req("POST", "/api/settings", {"password": lab.ROUTER_PW, "fw": os.path.basename(bad), "unverified_ok": True})
        t.step("locate")
        t.step("firmware")
        t.step("network")
        t.req("POST", "/api/step/skip", {"step": "backup", "confirm": "NO BACKUP"})
        j = t.step("stage")
        check("wrong-board image: router's own check stops it", lvl(j, "Router accepts the image (sysupgrade -T)") == "fail")
        t.req("POST", "/api/settings", {"method": "B"})
        t.step("network")

        def press(job):
            if any("Hold the reset" in l for l in job.get("log", [])) and not getattr(press, "done", False):
                press.done = True
                lab.call("reset")
        t.step("stage", during=press)
        j = t.step("flash", confirm="FLASH")
        check("wrong-board image: U-Boot refusal is reported", j and j["state"] == "failed" and
              "refused" in tests_of(j).get("Image uploaded to the recovery page", {}).get("detail", ""),
              tests_of(j).get("Image uploaded to the recovery page"))
        t.req("POST", "/api/net/restore", {})
    finally:
        t.stop()
        lab.call("power", on=False)
        lab.call("power", on=True)
        time.sleep(lab.REBOOT_S + 3)


def b_from_uboot():
    fresh_router()
    lab.call("reset")
    time.sleep(5)
    t = Tool("bfromuboot")
    try:
        t.login()
        t.step("preflight")
        t.req("POST", "/api/settings", {"label_ok": True})
        if not check("U-Boot start: locate passes with the label ticked", ok(t.step("locate"))):
            return
        st, r = t.req("POST", "/api/firmware/lookup", {})
        dl(t, next(i for i in r["items"] if i["name"] == OW_NAME)["id"])
        t.req("POST", "/api/settings", {"fw": OW_NAME})
        for sid in ("firmware", "network", "stage"):
            if not ok(t.step(sid)):
                return
        if not ok(t.step("flash", confirm="FLASH")):
            return
        tail(t)
        r = lab.call("state")["state"]
        check("U-Boot start: router runs OpenWrt", r["fw"]["kind"] == "openwrt", r["fw"])
    finally:
        t.stop()


def ui_flow():
    fresh_router()
    t = Tool("ui")
    try:
        shots = "/tmp/rfl/shots"
        os.makedirs(shots, exist_ok=True)
        env = dict(os.environ)
        root = subprocess.run(["npm", "root", "-g"], capture_output=True, text=True).stdout.strip()
        if root:
            env["NODE_PATH"] = root
        out = subprocess.run(["node", os.path.join(HERE, "ui.js"), OW_NAME, shots], cwd="/tmp", env=env,
                             capture_output=True, text=True, timeout=900).stdout
        print("\n".join("  " + line for line in out.splitlines() if not line.startswith("[ui") or "PASS" not in line), flush=True)
        check("browser: every step passes by clicking", "UI FAILED" not in out and "logged out" in out)
        errs = json.loads(out.split("CONSOLE ERRORS: ", 1)[1].splitlines()[0]) if "CONSOLE ERRORS: " in out else ["no report"]
        check("browser: no console errors but the 401s before login and after logout",
              all("401" in e for e in errs), errs)
    finally:
        t.stop()


SCEN = {
    "a_to_openwrt": a_to_openwrt, "a_to_glinet": a_to_glinet, "a_from_openwrt": a_from_openwrt,
    "b_recovery": b_recovery, "b_noaction": lambda: b_recovery("noaction"), "b_jsonly": lambda: b_recovery("jsonly"),
    "b_from_uboot": b_from_uboot, "b_from_openwrt": b_from_openwrt,
    "e_wrongpw": e_wrongpw, "e_nand": e_nand, "e_reject": e_reject, "e_noscp": e_noscp, "e_off": e_off,
    "e_sshoff": e_sshoff, "e_uboot_start": e_uboot_start, "e_badhash": e_badhash, "e_unverified": e_unverified,
    "e_routes": e_import_and_routes, "e_cancel": e_cancel_recovery, "e_sigterm": e_sigterm_restores,
    "e_wrongport": e_wrongport, "e_badboard": e_badboard, "ui": ui_flow,
}


def scenarios(names):
    vendor_server()
    for name in names:
        print("=== %s ===" % name, flush=True)
        t0 = time.time()
        try:
            SCEN[name]()
        except Exception as exc:
            traceback.print_exc()
            check("%s ran without a driver error" % name, False, repr(exc))
        print("=== %s finished in %.0f s ===" % (name, time.time() - t0), flush=True)
    bad = [r for r in RESULTS if not r[1]]
    print("\nCHECKS: %d ok, %d failed" % (len(RESULTS) - len(bad), len(bad)), flush=True)
    for b in bad:
        print("  FAIL", b[0], b[2], flush=True)
    return 1 if bad else 0


def main():
    args = sys.argv[1:]
    if args and args[0] == "--inside":
        return scenarios(args[1:])
    if os.geteuid() != 0:
        print("run it as root: it makes network namespaces", file=sys.stderr)
        return 2
    for tool in ("ip", "dnsmasq", "dropbear", "dropbearkey", "busybox", "openssl", "ssh", "scp", "dhclient", "ping"):
        if not shutil.which(tool):
            print("missing %s; apt install iproute2 dnsmasq-base dropbear-bin busybox-static openssh-client isc-dhcp-client iputils-ping" % tool, file=sys.stderr)
            return 2
    names = args or [n for n in SCEN if n != "ui"]
    unknown = [n for n in names if n not in SCEN]
    if unknown:
        print("unknown scenario: %s; known: %s" % (", ".join(unknown), ", ".join(SCEN)), file=sys.stderr)
        return 2
    os.makedirs(lab.BASE, exist_ok=True)
    logf = open(os.path.join(lab.BASE, "lab.log"), "w")
    srv = subprocess.Popen([sys.executable, os.path.join(HERE, "lab.py"), "serve"], stdout=logf, stderr=subprocess.STDOUT)
    try:
        for _ in range(120):
            time.sleep(0.5)
            with open(os.path.join(lab.BASE, "lab.log")) as fh:
                if "lab ready" in fh.read():
                    break
        else:
            print("the lab did not start; see %s/lab.log" % lab.BASE, file=sys.stderr)
            return 1
        return subprocess.run(["ip", "netns", "exec", lab.NS_PC, sys.executable, os.path.abspath(__file__), "--inside"] + names).returncode
    finally:
        srv.send_signal(signal.SIGTERM)
        try:
            srv.wait(20)
        except subprocess.TimeoutExpired:
            srv.kill()
        lab.netns_down()


if __name__ == "__main__":
    sys.exit(main())

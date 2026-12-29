#!/usr/bin/env python3
import http.client
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import unittest
import unittest.mock as um

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_lastheard as T

lh = T.lh
GOLDEN = os.path.join(HERE, "fixtures", "lastheard", "golden.json")
NOW = T.utc(2026, 12, 17, 18, 0, 25)
VOLATILE = {"version", "since", "now", "down"}
FAVS = T.YSF_FAVS + T.DSTAR_FAVS + T.TG_FAVS


def clean(v):
    if isinstance(v, dict):
        return {str(k): clean(x) for k, x in v.items() if k not in VOLATILE}
    if isinstance(v, (list, tuple)):
        return [clean(x) for x in v]
    if isinstance(v, float) and v.is_integer():
        return int(v)
    return v


def write(name, text):
    path = os.path.join(T.TMP, name)
    with open(path, "w") as fh:
        fh.write(text)
    return path


GOLDEN_FAVS = {"tgif": ("91", "31665"), "brandmeister": ("3100",), "hamsunited": ("31665",)}


def fresh_hub():
    lh.HUB.settings = lh.default_settings()
    for nid, nums in GOLDEN_FAVS.items():
        lh.HUB.settings["networks"][nid]["favs"] = [{"mode": "DMR", "num": n, "module": "", "net": "", "label": "TG " + n,
                                                     "links": []} for n in nums]
    lh.tidy_all(lh.HUB.settings)
    for d in (lh.HUB.rows, lh.HUB.air, lh.HUB.last, lh.HUB.active.items, lh.HUB.boards, lh.HUB.active.prev, lh.HUB.status, lh.HUB.seen):
        d.clear()


def drain(q):
    out = []
    while not q.empty():
        item = q.get_nowait()
        if item:
            out.append(json.loads(item))
    return out


def g_settings():
    out = {"default": lh.default_settings(), "public": lh.public_settings(lh.default_settings())}
    cur = lh.default_settings()
    cases = {
        "same": lambda n: None,
        "rename": lambda n: n["networks"]["tgif"].update(name="TGIF Live"),
        "keep": lambda n: n["networks"]["tgif"].update(keep=7),
        "bad_type": lambda n: n["networks"]["tgif"].update(type="nope"),
        "bad_url": lambda n: n["networks"]["hamsunited"].update(url="javascript:x"),
        "no_networks": lambda n: n.update(networks={}),
        "look": lambda n: n.update(look={"w": 90, "fs": 15}),
        "active_off": lambda n: n.update(active={"all": True, "off": ["tgif"]}),
    }
    for name, change in cases.items():
        new = json.loads(json.dumps(lh.public_settings(cur)))
        change(new)
        try:
            out[name] = {"ok": lh.check_settings(new, cur)}
        except lh.SettingsError as e:
            out[name] = {"error": str(e)}
    return out


def g_parsers():
    tz = lh.zone_of("America/Chicago")
    d, t = "2026-12-17", "10:52:22"
    fd = (d, t, "K2HZE", "3136665", "Tom", "31777", "DX-LINK", "3")
    m17 = T.m17_mrefd([("KB2OIE-9", "C", "2026-12-17 11:58", "2 minutes"),
                       ("K0EG", "A", "2026-12-17 09:00", "4 hours")], tx=True)
    xlxd = T.m17_xlxd([("KC2VRJ", "D", "17.12.2026 11:55"), ("SP2AHP", "A", "17.12.2026 08:46")])
    ysf = T.ysf_dg9vh([("2026-12-17 11:59:10", "W8&Oslash;AB", "10200", "W8&Oslash;AB-HS", "transmitting"),
                       ("2026-12-17 11:40:00", "K8XYZ", "10200", "K8XYZ-HS", "12")])
    pysf = T.ysf_pysf([("TX", "N8ABC", "N8ABC-ND", "2026-12-17 16:59:58"), ("", "W8DEF", "W8DEF-ND", "2026-12-17 16:30:00")])
    out = {
        "table": lh.table_records("<table><tr><th>Date</th><th>Time</th><th>Callsign</th><th>TG #</th><th>Dur</th></tr>"
                                  "<tr><td>2026-12-16</td><td>20:28:05</td><td>W8ABC</td><td>31665</td><td>4</td></tr>"
                                  "<tr><td>2026-12-16</td><td>20:29:00</td><td>K8XYZ<td>91</tr></table>"),
        "fdmr": [lh.fdmr_rows(lh.fdmr_parse(h)[0]) for h in (T.fdmr_classic([fd])[1:], T.fdmr_cquk([fd])[1:],
                                                             T.fdmr_new_rows([fd])[1:])],
        "hu": lh.hu_records(json.dumps(T.HU_REPLY), tz, now=1797500000) if tz else None,
        "dcs": lh.dstar_dcs(T.DCS_USER, NOW),
    }
    for name, html, at in (("m17_mrefd", m17, NOW), ("m17_xlxd", xlxd, NOW)):
        page = lh.m17_table(html)
        out[name] = {"page": page, "rows": lh.m17_times(page, {}, at)}
    for name, html in (("ysf_dg9vh", ysf), ("ysf_pysf", pysf)):
        page = lh.ysf_table(html, NOW)
        out[name] = {"page": page, "rows": lh.ysf_times(page, {}, NOW)}
    return out


def board_page(nid, url):
    if nid == "m17":
        return T.m17_mrefd([("KB2OIE-9", "A", "2026-12-17 12:58", "2 minutes"),
                            ("K0EG", "C", "2026-12-17 12:00", "1 hour")], tx=False)
    if nid == "dstar":
        if "dcs" in url:
            return T.DCS_USER
        raise OSError("no dashboard here")
    return T.ysf_dg9vh([("2026-12-17 12:59:10", "W8ABC", "40557", "W8ABC-HS", "9"),
                        ("2026-12-17 12:58:00", "N8XYZ", "10200", "N8XYZ-HS", "1"),
                        ("2026-12-17 12:50:00", "K8QRS", "65000", "K8QRS-HS", "20")])


def run_board(nid, favs=()):
    feed = lh.FEED_CLASSES[nid](nid, dict(lh.DEFAULT_NETWORKS[nid], favs=list(favs)))
    asked = []

    def fetch(url, *a, **k):
        asked.append(url)
        return board_page(nid, url)

    orig = feed.status

    def status(state, msg=""):
        orig(state, msg)
        if state in ("live", "error"):
            feed.stopping.set()
    feed.status = status
    feed.stopping.wait = lambda s=None: None
    with um.patch.object(lh, "http_get_text", side_effect=fetch), um.patch.object(lh.time, "time", lambda: NOW):
        feed.run()
    return {"asked": asked, "board": lh.HUB.boards.get(nid, []), "status": lh.HUB.status.get(nid),
            "feed": [x for x in lh.HUB.active.list() if x["n"] == nid]}


def g_boards():
    fav = write("golden_favs.conf", FAVS)
    out = {}
    with um.patch.object(lh, "NC_CONF", os.path.join(T.TMP, "no-nc.conf")), \
            um.patch.object(lh, "M17_HOSTS", os.path.join(T.TMP, "no-m17hosts.json")):
        for nid in ("m17", "ysf", "p25", "nxdn", "dstar"):
            fresh_hub()
            out[nid] = run_board(nid, T.own_favs(fav, nid.upper()))
    return out


def g_hub():
    fresh_hub()
    lh.HUB.settings["active"] = {"all": True, "off": []}
    q = lh.HUB.add_client()
    try:
        steps = [
            ("tgif", {"k": "a", "t": 100, "call": "W8A", "tg": "91", "dur": 12}),
            ("tgif", {"k": "b", "t": 200, "call": "K8B", "tg": "91", "dur": 1}),
            ("tgif", {"k": "c", "t": 300, "call": "W8A", "tg": "91", "live": True}),
            ("tgif", {"k": "c", "t": 300, "call": "W8A", "tg": "91", "live": False, "dur": 1}),
            ("brandmeister", {"k": "d", "t": 400, "call": "N8D", "tg": "3100", "name": "Dan", "dur": 5}),
            ("brandmeister", {"k": "e", "t": 410, "call": "N8E", "tg": "9", "live": True}),
            ("hamsunited", {"k": "f", "t": 420, "call": "W8F", "tg": "31665", "dur": 30}),
        ]
        for nid, row in steps:
            with um.patch.object(lh.time, "time", lambda t=row["t"]: t):
                lh.HUB.ingest(nid, dict(row))
        lh.HUB.set_board("m17", [{"k": "m17:M17-USA:A", "tg": "M17-USA", "mod": "A", "call": "KB2", "t": 430,
                                  "live": False, "dur": None, "name": "USA"},
                                 {"k": "m17:M17-020:C", "tg": "M17-020", "mod": "C", "call": "K8X", "t": 440,
                                  "live": False, "dur": None, "name": "020", "extra": True}])
        with um.patch.object(lh.time, "time", lambda: 410 + lh.LIVE_SWEEP_SEC + 5):
            lh.HUB.sweep_live()
        events = drain(q)
    finally:
        lh.HUB.drop_client(q)
    return {"events": events, "snapshot": lh.HUB.snapshot()}


def g_favorites():
    nc = write("golden_nc.conf", T.NC_SAMPLE)
    nt = write("golden_nt.conf", T.NT_SAMPLE)
    out = {}
    for name, path in (("nc", nc), ("nt_file_as_nc", nt)):
        with um.patch.object(lh, "NC_CONF", path):
            s = lh.default_settings()
            fav = lh.read_nc_favorites(path)
            lh.nc_fill(s, fav)
            out[name] = {"snapshot": lh.fav_snapshot(s), "tune_info": lh.tune_info(s, fav), "nets": s["networks"],
                         "dropped": s["dropped"], "slots": s["slots"]}
    return out


def g_tune():
    nc_fav = write("golden_tune_nc.conf", T.NT_SAMPLE)
    keyp = os.path.join(T.TMP, "golden_local_api.key")
    out = {}
    with um.patch.object(lh, "NC_CONF", nc_fav), um.patch.object(lh, "NC_KEY_PATH", keyp):
        lh.HUB.settings = lh.default_settings()
        lh.nc_fill(lh.HUB.settings)
        nt = T.FakeNC(lh.nc_local_key())
        threading.Thread(target=nt.serve_forever, daemon=True).start()
        os.environ["LASTHEARD_NC_PORT"] = str(nt.server_address[1])
        try:
            calls = [("fav", i) for i in range(12)] + [("net", "hamsunited", "31665", ""), ("net", "tgif", "91", "WW"),
                                                       ("net", "brandmeister", "3100", ""), ("net", "nope", "1", "")]
            for c in calls:
                lh._TUNE_LAST[0] = -1e9
                lh._TUNE_STATUS["at"] = -1e9
                before = len(nt.got)
                code, r = lh.do_fav_tune(c[1]) if c[0] == "fav" else lh.do_tune(*c[1:])
                out["%s:%s" % (c[0], ":".join(str(x) for x in c[1:]))] = {"code": code, "reply": r,
                                                                         "sent": nt.got[before:]}
        finally:
            os.environ.pop("LASTHEARD_NC_PORT", None)
            nt.shutdown()
            nt.server_close()
    return out


class Http:
    def __init__(self):
        self.httpd = lh.Server(("127.0.0.1", 0), lh.Handler)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()

    def req(self, method, path, body=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        h = dict(headers or {})
        if method == "POST":
            h.setdefault("X-Requested-With", "XMLHttpRequest")
        conn.request(method, path, body=json.dumps(body) if isinstance(body, dict) else body, headers=h)
        r = conn.getresponse()
        data = r.read()
        hdr = {k: v for k, v in r.getheaders() if k.lower() not in ("date", "server", "set-cookie", "content-length",
                                                                     "content-security-policy")}
        conn.close()
        return r.status, hdr, data


def populate():
    fresh_hub()
    for nid in lh.HUB.settings["networks"]:
        lh.HUB.settings["networks"][nid]["enabled"] = nid in ("tgif", "brandmeister", "hamsunited", "m17")
    rows = [("tgif", "W8ABC", "31665", 300, 12), ("brandmeister", "K8XYZ", "3100", 280, 40),
            ("hamsunited", "N8QRS", "31665", 260, 7), ("tgif", "KD8PGK", "91", 240, 3)]
    for i, (nid, call, tg, back, dur) in enumerate(rows):
        lh.HUB.ingest(nid, {"k": "p%d" % i, "t": int(NOW) - back, "call": call, "tg": tg, "dur": dur, "name": "Op %d" % i})
    lh.HUB.set_board("m17", [{"k": "m17:M17-USA:A", "tg": "M17-USA", "mod": "A", "call": "KB2OIE", "t": int(NOW) - 200,
                              "live": False, "dur": None, "name": "M17 USA", "tgname": "Module A"}])


def g_http():
    nc = write("golden_http_nc.conf", T.NC_SAMPLE)
    out = {}
    with um.patch.object(lh, "_verify_root_password", lambda p: p == "right"), \
            um.patch.object(lh, "_pw_stamp", lambda: "stamp"), \
            um.patch.object(lh, "NC_CONF", nc):
        lh.auth_shared_mutate(lambda d: d.clear())
        populate()
        srv = Http()
        try:
            def rec(name, *a):
                st, h, data = srv.req(*a)
                try:
                    body = json.loads(data)
                except ValueError:
                    body = {"bytes": len(data) > 0}
                out[name] = {"status": st, "headers": h, "body": body}
            rec("whoami_out", "GET", "/api/whoami")
            rec("snapshot_out", "GET", "/api/snapshot")
            rec("settings_out", "POST", "/api/settings", {"networks": {}})
            rec("login_wrong", "POST", "/api/login", {"password": "wrong"})
            lh.auth_shared_mutate(lambda d: d.clear())
            st, h, _ = srv.req("POST", "/api/login", {"password": "right"})
            conn = http.client.HTTPConnection("127.0.0.1", srv.port, timeout=10)
            conn.request("POST", "/api/login", body=json.dumps({"password": "right"}),
                         headers={"X-Requested-With": "XMLHttpRequest"})
            r = conn.getresponse()
            r.read()
            cookie = r.getheader("Set-Cookie").split(";")[0]
            conn.close()
            auth = {"Cookie": cookie}
            rec("whoami_in", "GET", "/api/whoami", None, auth)
            rec("snapshot_in", "GET", "/api/snapshot", None, auth)
            rec("settings_info", "GET", "/api/settings-info", None, auth)
            rec("tune_status", "GET", "/api/tune-status", None, auth)
            rec("settings_bad", "POST", "/api/settings", {"networks": {}}, auth)
            rec("tune_bad", "POST", "/api/tune", {"net": "nope", "num": "x"}, auth)
            rec("no_xrw", "POST", "/api/settings", "{}", dict(auth, **{"X-Requested-With": "no"}))
            rec("missing", "GET", "/api/nope", None, auth)
            rec("page", "GET", "/", None, auth)
            rec("logout", "POST", "/api/logout", None, auth)
            rec("after_logout", "GET", "/api/settings-info", None, auth)
        finally:
            srv.close()
    return out


PAGE_JS = r"""
const pw = require(process.env.PW_MODULE || 'playwright');
(async () => {
  const b = await pw.chromium.launch(process.env.PW_CHROME ? {executablePath: process.env.PW_CHROME} : {});
  const out = {errors: []};
  for (const [w, h] of [[1280, 800], [390, 800]]) {
    const c = await b.newContext({viewport: {width: w, height: h}, timezoneId: 'UTC', locale: 'en-US'});
    await c.clock.install({time: Number(process.env.LH_NOW) * 1000});
    const p = await c.newPage();
    p.on('pageerror', e => out.errors.push(String(e.message)));
    await p.goto(process.env.LH_URL);
    await p.fill('#pw', 'right'); await p.keyboard.press('Enter');
    await p.waitForSelector('#act .af', {timeout: 15000}); await p.waitForTimeout(400);
    const txt = sel => p.evaluate(s => [...document.querySelectorAll(s)].map(e => e.textContent.replace(/\s+/g, ' ').trim()), sel);
    const r = {};
    r.act = await txt('#act .af');
    r.actLab = await txt('#act .lab');
    r.favs = await txt('#favl > *');
    const rows = sel => p.evaluate(s => {
      const f = [...document.querySelectorAll(s)], b = e => e.getBoundingClientRect(), q = (e, c) => e.querySelector(c), near = (x, y) => Math.abs(x - y) < 1.5;
      return {text: f.map(e => e.textContent.replace(/\s+/g, ' ').trim()),
        numberAtRightEdge: f.every(e => near(b(q(e, '.fn')).right, b(e).right - parseFloat(getComputedStyle(e).paddingRight))),
        twoRows: f.every(e => b(q(e, '.fr')).top >= b(q(e, '.fl')).bottom - 1 && b(q(e, '.fl')).height < 1.6 * parseFloat(getComputedStyle(q(e, '.fl')).fontSize) &&
          b(q(e, '.fr')).height < 2 * parseFloat(getComputedStyle(q(e, '.fr')).fontSize)),
        callerAfterNetwork: f.every(e => !q(e, '.fw') || (near(b(q(e, '.fw')).top, b(q(e, '.fm')).top) && b(q(e, '.fw')).left > b(q(e, '.fm')).right)),
        callerInFull: f.every(e => !q(e, '.fw') || q(e, '.fw').scrollWidth <= q(e, '.fw').clientWidth + 1)};
    }, sel);
    r.favCol = await rows('#favl .fv');
    const act = sel => p.evaluate(s => {
      const f = [...document.querySelectorAll(s)], b = e => e.getBoundingClientRect(), q = (e, c) => e.querySelector(c), near = (x, y) => Math.abs(x - y) < 1.5;
      return {numberAtRightEdge: f.every(e => near(b(q(e, '.g')).right, b(e).right - parseFloat(getComputedStyle(e).paddingRight))),
        nameOnRowTwo: f.every(e => b(q(e, '.anm')).top >= b(q(e, '.c')).bottom - 6),
        callerInFull: f.every(e => q(e, '.c').scrollWidth <= q(e, '.c').clientWidth + 1 && b(q(e, '.c')).right <= b(q(e, '.g')).left + 1),
        networkOnRowTwo: f.map(e => !q(e, '.r1 .afn').offsetWidth)};
    }, sel);
    r.actCol = await act('#act .af');
    await p.click('#act [data-actp]'); await p.waitForTimeout(150);
    r.paused = await txt('#act .lab');
    await p.click('#act [data-actp]'); await p.waitForTimeout(150);
    await p.click('#netsbtn'); r.menu = await txt('#menu [data-v]');
    await p.click('#menu [data-v="p:favs"]'); await p.waitForTimeout(300);
    r.favPage = await rows('#pgl .fv');
    r.tap = await p.evaluate(() => {
      const b = document.querySelector('#pgl .fv .tgb'), q = b.getBoundingClientRect(), y = q.top + q.height / 2, got = [], keep = window.fetch;
      window.fetch = (u, o) => { got.push(String(u)); return new Promise(() => {}); };
      const tap = (x, down) => {
        const e = document.elementFromPoint(x, y); got.length = 0; b.classList.remove('busy');
        const o = {bubbles: true, clientX: x, clientY: y, isPrimary: true};
        if (down) e.dispatchEvent(new PointerEvent('pointerdown', o));
        e.dispatchEvent(new MouseEvent('click', o)); return got.includes('api/tune') || b.classList.contains('busy');
      };
      const out = {outside: tap(q.left - q.width * .12 - 2, true), notPressedThere: tap(q.left - q.width * .12 + 1, false), justInside: tap(q.left - q.width * .12 + 1, true)};
      window.fetch = keep; b.classList.remove('busy'); return out;
    });
    for (const nw of [320, w]) { await p.setViewportSize({width: nw, height: h}); await p.waitForTimeout(150); if (nw === 320) r.favPage320 = await rows('#pgl .fv'); }
    await p.click('#netsbtn');
    await p.click('#menu [data-v="p:act"]'); await p.waitForTimeout(300);
    r.actPage = await act('#pgl .af'); r.page = await txt('#pgl .af'); r.pgname = await txt('#pgname');
    await p.click('#pgtools [data-actp]'); await p.waitForTimeout(150);
    r.pausedEverywhere = await p.evaluate(() => [...document.querySelectorAll('button[data-actp],#pause')].map(b => b.getAttribute('aria-pressed') + ':' + b.textContent));
    r.pgTools = await txt('#pgtools');
    await p.click('#pause'); await p.waitForTimeout(150);
    r.resumedEverywhere = await p.evaluate(() => [...document.querySelectorAll('button[data-actp],#pause')].map(b => b.getAttribute('aria-pressed')));
    r.sw = await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1);
    if (w === 390) {
      await p.evaluate(() => { location.hash = ''; }); await p.click('[data-tab="overview"]'); await p.waitForTimeout(200);
      await p.click('#act .af .anm .afn'); await p.waitForTimeout(200); r.networkOpens = await txt('#soloname');
      r.reflectorPage = [await txt('#solobody .af'), await act('#solobody .af')];
      await p.click('[data-tab="overview"]'); await p.waitForTimeout(200);
      await p.click('#act .af:nth-child(2) .anm .afn'); await p.waitForTimeout(200);
      r.networkPage = [await txt('#soloname'), await txt('#solobody .af'), await act('#solobody .af')];
    }
    if (w === 1280) {
      await p.click('[data-tab="settings"]');
      await p.waitForSelector('#set [data-f]', {state: 'attached', timeout: 15000}); await p.waitForTimeout(600);
      r.setFields = await p.evaluate(() => [...document.querySelectorAll('#set [data-f]')].map(e => (e.dataset.n || '') + '|' + e.dataset.f + '|' + (e.placeholder || '')));
      r.setText = await txt('#set label, #set span');
    }
    out[String(w)] = r;
    await c.close();
  }
  console.log(JSON.stringify(out));
  await b.close();
})().catch(e => { console.log(JSON.stringify({fatal: String(e)})); process.exit(1); });
"""


def playwright_env():
    mod = os.environ.get("ASL_TEST_PLAYWRIGHT_MODULE")
    node = shutil.which("node")
    if not node:
        return None
    env = dict(os.environ)
    if mod:
        env["PW_MODULE"] = mod
    else:
        probe = subprocess.run([node, "-e", "require('playwright')"], capture_output=True)
        if probe.returncode:
            return None
    if os.environ.get("ASL_TEST_CHROME"):
        env["PW_CHROME"] = os.environ["ASL_TEST_CHROME"]
    return env


def g_page():
    env = playwright_env()
    if env is None:
        return None
    nc = write("golden_page_nc.conf", T.NC_SAMPLE)
    script = os.path.join(T.TMP, "golden_page.js")
    with open(script, "w") as fh:
        fh.write(PAGE_JS)
    with um.patch.object(lh, "_verify_root_password", lambda p: p == "right"), \
            um.patch.object(lh, "_pw_stamp", lambda: "stamp"), \
            um.patch.object(lh, "NC_CONF", nc):
        lh.auth_shared_mutate(lambda d: d.clear())
        populate()
        srv = Http()
        try:
            env["LH_URL"] = "http://127.0.0.1:%d/" % srv.port
            env["LH_NOW"] = str(int(NOW))
            r = subprocess.run([shutil.which("node"), script], capture_output=True, text=True, env=env, timeout=120,
                               cwd=os.path.dirname(env.get("PW_MODULE", "")) or None)
        finally:
            srv.close()
    try:
        return json.loads(r.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return {"fatal": (r.stdout + r.stderr)[-2000:]}


FILTER_JS = r"""
const pw = require(process.env.PW_MODULE || 'playwright');
(async () => {
  const b = await pw.chromium.launch(process.env.PW_CHROME ? {executablePath: process.env.PW_CHROME} : {});
  const out = {errors: []}, shots = process.env.LH_SHOTS;
  const p = await b.newPage({viewport: {width: 1280, height: 800}}); p.setDefaultTimeout(9000);
  p.on('pageerror', e => out.errors.push(String(e.message)));
  const calls = () => p.evaluate(() => [...document.querySelectorAll('#actl .af .c')].map(e => e.textContent.trim()));
  const shot = async name => { if (shots) await p.screenshot({path: shots + '/' + name + '.png'}); };
  await p.goto(process.env.LH_URL); await p.fill('#pw', 'right'); await p.keyboard.press('Enter');
  await p.waitForSelector('#actl .af');
  const btn = '#act [data-actf]', say = async line => { console.log(line); }, there = c => p.waitForFunction(x => [...document.querySelectorAll('#actl .c')].some(e => e.textContent.trim() === x), c);
  out.before = [await p.isVisible(btn), await calls()];
  await p.click('[data-tab="settings"]'); await p.waitForSelector('#fltadd', {state: 'attached'});
  out.folded = await p.isVisible('#fltadd');
  await p.click('[data-fold="_flt"]');
  out.card = [await p.isDisabled('#flton'), await p.inputValue('#flt-net'), await p.$$eval('#flt-net option', x => x.map(o => o.value))];
  const add = async (text, net) => { await p.fill('#flt-text', text); await p.selectOption('#flt-net', net); await p.click('#fltadd'); return p.textContent('#savemsg'); };
  out.said = [await add('EC', 'tgif'), await add('09050', 'tgif'), await add('9050', 'tgif'), await add('east coast', 'tgif'), await add('3100', 'brandmeister'), await add('KCW', '*m17')];
  await p.click('[data-fltdel="2"]');
  out.lines = await p.$$eval('.fltr .flt', x => x.map(e => e.textContent + ' | ' + e.nextElementSibling.textContent));
  out.wide = await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1);
  await p.locator('#g-_flt').scrollIntoViewIfNeeded(); await shot('card-1280');
  for (const w of [390, 320]) { await p.setViewportSize({width: w, height: 800}); out['card' + w] = await p.evaluate(() => [document.documentElement.scrollWidth <= innerWidth + 1, [...document.querySelectorAll('.fltr > *')].every(e => { const q = e.getBoundingClientRect(); return q.left >= 0 && q.right <= innerWidth && q.width > 20 && (e.tagName !== 'BUTTON' || q.width < 80); })]); await p.locator('#g-_flt').scrollIntoViewIfNeeded(); await shot('card-' + w); }
  await p.setViewportSize({width: 1280, height: 800});
  await p.click('#save'); await p.waitForFunction(() => document.querySelector('#savemsg').textContent === 'Saved');
  await p.click('[data-tab="overview"]'); await p.waitForFunction(() => document.querySelector('#act [data-actf]').getAttribute('aria-pressed') === 'true');
  out.empty = [await p.isVisible(btn), await p.textContent('#actl'), await p.textContent('#favl')];
  await say('LISTED'); await there('K8LIST'); await there('K8NAME');
  out.on = await calls(); await shot('on-1280');
  for (const w of [390, 320]) { await p.setViewportSize({width: w, height: 800}); await p.waitForTimeout(150); out['head' + w] = await p.evaluate(() => { const q = [...document.querySelectorAll('#act .lab > *')].filter(e => e.getClientRects().length).map(e => e.getBoundingClientRect()), box = document.querySelector('#act').getBoundingClientRect();
    return [document.documentElement.scrollWidth <= innerWidth + 1, q.every(r => r.left >= box.left - 1 && r.right <= box.right + 1), q.some((r, i) => q.some((s, j) => j > i && r.left < s.right - 1 && s.left < r.right - 1 && r.top < s.bottom - 1 && s.top < r.bottom - 1)), [...document.querySelectorAll('#act .lab > *')].every(e => e.scrollWidth <= e.clientWidth + 1)]; }); await shot('on-' + w); }
  await p.setViewportSize({width: 1280, height: 800});
  await p.click('#netsbtn'); await p.click('#menu [data-v="p:act"]');
  out.page = [await p.isVisible('#pgtools [data-actf]'), await p.textContent('#pgmsg'), await p.$$eval('#pgl .af .c', x => x.map(e => e.textContent.trim()))];
  await p.click('#netsbtn'); await p.click('#menu [data-v="p:favs"]'); out.favs = await p.isVisible('#pgtools [data-actf]');
  await p.click('[data-tab="overview"]'); await p.click(btn);
  await p.waitForFunction(() => document.querySelector('#act [data-actf]').getAttribute('aria-pressed') === 'false' && document.querySelectorAll('#actl .af').length > 2);
  out.off = await calls();
  await p.mouse.move(900, 700); await p.waitForTimeout(1100);
  await p.evaluate(() => { window.at = {}; new MutationObserver(() => document.querySelectorAll('#actl .c').forEach(e => { const c = e.textContent.trim(); if (!window.at[c]) window.at[c] = Date.now(); })).observe(document.querySelector('#actl'), {childList: true}); });
  await say('BUSY'); await there('K8END'); out.at = await p.evaluate(() => window.at);
  await p.waitForFunction(() => ![...document.querySelectorAll('#actl .c')].some(e => e.textContent.trim() === 'K8SHORT'));
  console.log(JSON.stringify(out)); await b.close();
})().catch(e => { console.log(JSON.stringify({fatal: String(e)})); process.exit(1); });
"""


class FilterPage(unittest.TestCase):
    maxDiff = None

    def test_the_filter_list_and_how_fast_a_call_shows(self):
        env = playwright_env()
        if env is None:
            self.skipTest("no Playwright here")
        script, sent = os.path.join(T.TMP, "filter_page.js"), {}
        with open(script, "w") as fh:
            fh.write(FILTER_JS)

        def call(k, name, net, tg, live=True, dur=None, **more):
            sent.setdefault(name, time.time())
            lh.HUB.ingest(net, dict({"k": k, "t": int(sent[name]), "call": name, "name": "", "id": None, "tg": tg, "tgname": "", "dur": dur,
                                     "via": "", "live": live}, **more))

        def listed():
            call("l1", "K8LIST", "tgif", "9050")
            call("l2", "K8NAME", "tgif", "777", tgname="The East Coast Reflector")
            call("l3", "K8OTHER", "tgif", "31665")
            call("l4", "K8WRONG", "brandmeister", "9050")

        def busy():
            for i in range(8):
                call("b%d" % i, "K8B%s" % "ABCDEFGH"[i], "tgif", "31665")
                if i == 2:
                    call("s", "K8SHORT", "tgif", "31665")
                time.sleep(0.4)
            call("s", "K8SHORT", "tgif", "31665", live=False, dur=1)
            call("end", "K8END", "brandmeister", "3100")
        with um.patch.object(lh, "_verify_root_password", lambda p: p == "right"), um.patch.object(lh, "_pw_stamp", lambda: "stamp"), \
                um.patch.object(lh, "NC_CONF", write("golden_page_nc.conf", T.NC_SAMPLE)), um.patch.object(lh, "start_feeds", lambda: None), \
                um.patch.object(lh, "nc_fill", lambda s: False), um.patch.object(lh, "CONF_PATH", os.path.join(T.TMP, "filter_page.json")):
            lh.auth_shared_mutate(lambda d: d.clear())
            populate()
            srv = Http()
            env.update(LH_URL="http://127.0.0.1:%d/" % srv.port, LH_SHOTS=os.environ.get("ASL_TEST_SHOTS", ""))
            run = subprocess.Popen([shutil.which("node"), script], stdout=subprocess.PIPE, text=True, env=env,
                                   cwd=os.path.dirname(env.get("PW_MODULE", "")) or None)
            timer = threading.Timer(80, run.kill)
            timer.start()
            try:
                for line in run.stdout:
                    if line.strip() == "LISTED":
                        listed()
                    elif line.strip() == "BUSY":
                        busy()
                    else:
                        out = json.loads(line)
            finally:
                timer.cancel()
                run.stdout.close()
                run.wait()
                srv.close()
        self.assertNotIn("fatal", out)
        self.assertEqual(out["errors"], [])
        self.assertEqual(out["before"][0], False)
        self.assertEqual((out["folded"], out["card"][:2]), (False, [True, "tgif"]))
        self.assertEqual({"tgif", "brandmeister", "*ysf", "*m17"} - set(out["card"][2]), set())
        self.assertEqual(len(out["card"][2]), len(set(out["card"][2])))
        added = "Added - Save to keep it"
        self.assertEqual(out["said"], ["Type a talkgroup number, or at least 3 letters of a name", added, "Already in the list", added, added, added])
        self.assertEqual(out["lines"], ["9050 | TGIF", "east coast | TGIF", "KCW | M17 reflectors"])
        self.assertEqual((out["wide"], out["card390"], out["card320"]), (True, [True, True], [True, True]))
        self.assertEqual(out["empty"][:2], [True, "Nothing heard on your filter list yet."])
        self.assertEqual(set(out["on"]), {"K8LIST", "K8NAME"})
        self.assertEqual((out["head390"], out["head320"]), ([True, True, False, True], [True, True, False, True]))
        self.assertEqual((out["page"][0], set(out["page"][2]), out["favs"]), (True, {"K8LIST", "K8NAME"}, False))
        self.assertTrue(out["page"][1].startswith("Only your filter list, newest first"), out["page"][1])
        self.assertIn("K8OTHER", out["off"])
        self.assertFalse({"K8LIST", "K8NAME", "K8WRONG"} & set(out["off"]), out["off"])
        late = {name: round(out["at"][name] / 1000 - at, 1) for name, at in sent.items() if name in out["at"]}
        self.assertEqual({name for name in sent if name.startswith("K8B")} | {"K8SHORT"} - set(late), {name for name in sent if name.startswith("K8B")})
        self.assertLess(max(late.values()), 2.5, late)


SECTIONS = {"settings": g_settings, "parsers": g_parsers, "boards": g_boards, "hub": g_hub,
            "favorites": g_favorites, "tune": g_tune, "http": g_http, "page": g_page}


def build(names=None):
    return {k: clean(json.loads(json.dumps(f(), default=str))) for k, f in SECTIONS.items() if not names or k in names}


class Golden(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        with open(GOLDEN) as fh:
            cls.want = json.load(fh)

    def check(self, name):
        got = build([name])[name]
        if got is None:
            self.skipTest("no Playwright here")
        self.assertEqual(got, self.want[name])


for _name in SECTIONS:
    setattr(Golden, "test_" + _name, lambda self, n=_name: self.check(n))


if __name__ == "__main__":
    if "--update" in sys.argv:
        data = build()
        if data.get("page") is None:
            sys.exit("Playwright is needed to record the page section")
        os.makedirs(os.path.dirname(GOLDEN), exist_ok=True)
        with open(GOLDEN, "w") as fh:
            json.dump(data, fh, indent=1, sort_keys=True)
            fh.write("\n")
        print("wrote", GOLDEN)
    else:
        unittest.main()

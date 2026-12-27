import configparser
import glob
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = os.path.realpath(tempfile.mkdtemp(prefix="install_reset_"))
for key, sub in (("INSTMON_CONFIG_DIR", "config"), ("INSTMON_LIBRARY_DIR", "library"), ("INSTMON_SUITELOG", "run/suitelog.jsonl"),
                 ("INSTMON_SUITELOG_FLAG", "run/suitelog.on")):
    os.environ[key] = os.path.join(WORK, sub)


def load(tool, name):
    path = sorted(glob.glob(os.path.join(ROOT, tool + "_v[0-9]*.py")),
                  key=lambda f: [int(x) for x in re.findall(r"\d+", os.path.basename(f)[len(tool):])[:3]])[-1]
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    argv, sys.argv = sys.argv, ["x"]
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.argv = argv
    return mod


SM = load("sysmon_pi02w", "reset_sysmon")
FULL = load("sysmon", "reset_sysmon_full")
H44 = load("44helper", "reset_h44")
IM = load("instmon", "reset_instmon")

STUB = r"""#!/usr/bin/env python3
import json, os, sys
path = os.environ["STUB_STATE"]
with open(path) as fh:
    st = json.load(fh)
name, args = os.path.basename(sys.argv[0]), sys.argv[1:]
rc, out = 0, ""
if name in ("dpkg", "apt-get", "ufw", "systemctl", "firewall-cmd") and args != ["status"]:
    st["log"].append(" ".join([name] + args))
if name == "dpkg-query":
    code = st["pkgs"].get(args[-1])
    rc, out = (0, code) if code else (1, "")
elif name == "dpkg" and args[0] == "-s":
    rc = 0 if st["pkgs"].get(args[1], "").startswith("ii") else 1
elif name == "dpkg":
    for p in args:
        if p in st["pkgs"]:
            if args[0] == "--purge":
                del st["pkgs"][p]
            else:
                st["pkgs"][p] = "rc "
elif name == "apt-get" and "install" in args:
    for p in ("avahi-daemon", "libnss-mdns"):
        st["pkgs"][p] = "iF " if st["fail"] == "apt" else "ii "
    st["enabled"] = True
    rc = 100 if st["fail"] == "apt" else 0
elif name == "systemctl":
    if "is-active" in args:
        rc = 0 if st["active"] else 3
    elif "is-enabled" in args:
        rc = 0 if st["enabled"] else 1
    elif "enable" in args:
        st["enabled"] = True
    elif "disable" in args:
        st["enabled"] = st["active"] = False
    elif "restart" in args:
        st["active"] = st["fail"] != "start"
elif name == "firewall-cmd":
    zone = next((a[7:] for a in args if a.startswith("--zone=")), "public")
    if "--state" in args:
        out = "running" if st["firewall"] == "firewalld" else ""
    elif "--get-default-zone" in args:
        out = "public"
    elif any(a.startswith("--get-zone-of-interface") for a in args):
        rc, out = 2, ""
    elif "--query-service=mdns" in args:
        rc = 0 if zone in st["zones"] else 1
    elif "--add-service=mdns" in args and zone not in st["zones"]:
        st["zones"].append(zone)
    elif "--remove-service=mdns" in args and zone in st["zones"]:
        st["zones"].remove(zone)
elif name == "ufw":
    if args == ["status"]:
        out = ("Status: active\n" + ("224.0.0.251 5353/udp ALLOW IN Anywhere" if st["ufw_rule"] else "")) if st["firewall"] == "ufw" else "Status: inactive"
    else:
        st["ufw_rule"] = args[0] == "allow"
with open(path, "w") as fh:
    json.dump(st, fh)
print(out)
sys.exit(rc)
"""


@unittest.skipUnless(shutil.which("bash"), "bash not installed")
class Announcer(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(dir=WORK)
        self.bin = os.path.join(self.dir, "bin")
        os.makedirs(self.bin)
        for name in ("dpkg", "dpkg-query", "apt-get", "systemctl", "firewall-cmd", "ufw", "sleep"):
            with open(os.path.join(self.bin, name), "w") as fh:
                fh.write(STUB)
            os.chmod(fh.name, 0o755)
        self.state = os.path.join(self.dir, "state.json")
        self.note = os.path.join(self.dir, "etc", "note")

    def start(self, **kw):
        st = {"pkgs": {}, "enabled": False, "active": False, "zones": [], "firewall": "firewalld", "ufw_rule": False, "fail": "", "log": []}
        st.update(kw)
        self.put(st)

    def put(self, st):
        with open(self.state, "w") as fh:
            json.dump(st, fh)

    def now(self):
        with open(self.state) as fh:
            return json.load(fh)

    def run_script(self, text, *args):
        self.assertIn(SM._NET_AVAHI_NOTE, text)
        return self.sh(text.replace(SM._NET_AVAHI_NOTE, self.note), *args)

    def sh(self, text, *args):
        env = dict(os.environ, PATH=self.bin + os.pathsep + os.environ["PATH"], STUB_STATE=self.state)
        return subprocess.run(["bash", "-c", text, "x"] + list(args), env=env,
                              capture_output=True, text=True, timeout=60)

    def install(self):
        return self.run_script(SM._NET_AVAHI_BEFORE_SCRIPT + SM._NET_HOST_AVAHI_SCRIPT + SM._NET_AVAHI_AFTER_SCRIPT, "wlan0")

    def reset(self):
        return self.run_script(SM._NET_AVAHI_RESET_SCRIPT)

    def test_a_good_install_leaves_no_note_and_reset_leaves_it_alone(self):
        self.start()
        r = self.install()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse(os.path.exists(self.note))
        before = self.now()
        self.assertEqual(self.reset().returncode, 0)
        after = self.now()
        self.assertEqual({k: after[k] for k in ("pkgs", "enabled", "active", "zones")}, {k: before[k] for k in ("pkgs", "enabled", "active", "zones")})

    def test_a_failed_package_install_is_taken_back(self):
        self.start(fail="apt")
        self.assertNotEqual(self.install().returncode, 0)
        self.assertTrue(os.path.exists(self.note))
        r = self.reset()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.now()["pkgs"], {})
        self.assertFalse(os.path.exists(self.note))

    def test_a_second_failed_try_still_remembers_the_first(self):
        self.start(fail="apt")
        self.install()
        self.install()
        self.reset()
        self.assertEqual(self.now()["pkgs"], {})

    def test_an_announcer_that_was_there_before_stays(self):
        self.start(pkgs={"avahi-daemon": "ii ", "libnss-mdns": "ii "}, enabled=True, zones=["public"], fail="start")
        self.assertNotEqual(self.install().returncode, 0)
        self.assertEqual(self.reset().returncode, 0)
        st = self.now()
        self.assertEqual((st["pkgs"], st["enabled"], st["zones"]), ({"avahi-daemon": "ii ", "libnss-mdns": "ii "}, True, ["public"]))

    def test_the_firewall_opening_and_the_start_at_boot_are_taken_back(self):
        self.start(pkgs={"avahi-daemon": "ii ", "libnss-mdns": "ii "}, fail="start")
        self.assertNotEqual(self.install().returncode, 0)
        self.assertEqual(self.now()["zones"], ["public"])
        self.assertEqual(self.reset().returncode, 0)
        st = self.now()
        self.assertEqual((st["zones"], st["enabled"], len(st["pkgs"])), ([], False, 2))

    def test_kept_settings_files_are_not_purged(self):
        self.start(pkgs={"avahi-daemon": "rc "}, fail="apt")
        self.install()
        self.reset()
        self.assertEqual(self.now()["pkgs"], {"avahi-daemon": "rc "})

    def test_ufw(self):
        self.start(firewall="ufw", fail="start")
        self.install()
        self.assertTrue(self.now()["ufw_rule"])
        self.reset()
        self.assertFalse(self.now()["ufw_rule"])

    def test_a_half_installed_mtr_is_taken_back_and_a_good_one_stays(self):
        for code, gone in (("iU ", True), ("iHR", True), ("iF ", True), ("ii ", False), ("hi ", False), ("rc ", False), ("", False)):
            pkgs = {"mtr-tiny": code} if code else {}
            self.start(pkgs=dict(pkgs))
            r = self.sh(FULL._NET_MTR_RESET_SCRIPT)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertEqual(self.now()["pkgs"], {} if gone else pkgs, code)
            with mock.patch.object(FULL, "_run", lambda *a, **k: code.strip()):
                self.assertEqual(FULL._net_mtr_left(), gone, code)

    def test_a_half_installed_mtr_can_be_installed_again(self):
        started = []
        with mock.patch.object(FULL, "_net_start_job", lambda *a, **k: started.append(a[0]) or {"ok": True}), \
                mock.patch.object(FULL, "_net_mtr_installed", lambda: True):
            for left in (True, False):
                with mock.patch.object(FULL, "_net_mtr_left", lambda: left):
                    self.assertEqual(FULL._net_dispatch("install_mtr")["ok"], left)
        self.assertEqual(started, ["install_mtr"])

    def test_the_page_offers_it_only_when_it_is_needed(self):
        page = SM._HTML_BYTES.decode()
        self.assertIn('id="net-reset"', page)
        self.assertIn("host_reset", page)


class Steps(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(dir=WORK)
        self.pk = ""
        self.ran = []
        self.rc = True

        def query(argv, **kw):
            self.assertEqual(argv[0], "dpkg-query")
            return subprocess.CompletedProcess(argv, 0, self.pk, "")

        def run(argv, timeout=0, **kw):
            self.ran.append(argv)
            return {"success": self.rc, "output": "dpkg said"}
        paths = {t: [(p if p.startswith("/etc") else os.path.join(self.tmp, p.strip("~/")), only, keep and os.path.join(self.tmp, keep.strip("/")))
                     for p, only, keep in rows] for t, rows in H44._RESET_PATHS.items()}
        for name, val in (("_RESET_PATHS", paths), ("_run_argv", run), ("_require_root", lambda: None), ("_unit_jobs_present", lambda: self.units),
                          ("_JOBS", {}), ("_ev_notify", lambda: None)):
            p = mock.patch.object(H44, name, val)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.object(H44.subprocess, "run", query)
        p.start()
        self.addCleanup(p.stop)
        self.units = []

    def put(self, rel, text="x"):
        path = os.path.join(self.tmp, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as fh:
            fh.write(text)
        return path

    def read(self, path):
        with open(path) as fh:
            return fh.read()

    def test_every_install_list_has_rules_and_real_paths_are_narrow(self):
        real = load("44helper", "reset_h44_real")._RESET_PATHS
        for tab, rows in real.items():
            self.assertTrue(H44._reset_catalog(tab), tab)
            for path, only, _keep in rows:
                self.assertTrue(not only or only in H44._reset_catalog(tab), path)
                self.assertRegex(path, r"^(/tmp/|~/|/opt/(node-v|asl-zello-bridge$)|/etc/apt/sources.list.d/cloudflared.list$|/usr/share/keyrings/cloudflare)")
                self.assertNotIn(path.rstrip("/*"), ("/tmp", "~", "/opt"))

    def test_only_packages_that_never_worked(self):
        self.pk = "iF |asterisk||\niF |allmon3|1.0\niU |otherthing|\nii |asl3|\nrc |asl3-old|\n".replace("||", "|")
        fresh, worked, others = H44._reset_packages("asl3")
        self.assertEqual((fresh, worked, others), (["asterisk"], ["allmon3"], 1))
        plan = H44._dispatch_steps_reset({"tab": "asl3", "distro": "bookworm"})
        self.assertTrue(plan["success"])
        self.assertIn("  asterisk", plan["output"])
        self.assertIn("Left alone: allmon3, 1 unfinished", plan["output"])
        self.assertEqual(self.ran, [])

    def test_looking_changes_nothing_and_confirm_removes(self):
        deb = self.put("tmp/asl-apt-repos.deb12_all.deb")
        other = self.put("tmp/mine.deb")
        self.pk = "iU |asterisk|\n"
        plan = H44._dispatch_steps_reset({"tab": "asl3", "distro": "bookworm"})
        self.assertIn(deb, plan["output"])
        self.assertTrue(os.path.exists(deb))
        H44._JOBS.update({"asl3_install_bookworm_a": {"status": "done"}, "asl3_install_trixie_a": {"status": "done"}})
        res = H44._reset_run("asl3", "bookworm")
        self.assertTrue(res["success"], res)
        self.assertFalse(os.path.exists(deb))
        self.assertTrue(os.path.exists(other))
        self.assertEqual(self.ran, [["env", "DEBIAN_FRONTEND=noninteractive", "dpkg", "--remove", "--force-remove-reinstreq", "asterisk"]])
        self.assertEqual(list(H44._JOBS), ["asl3_install_trixie_a"])

    def test_a_working_install_is_kept(self):
        node = self.put("opt/node-v22.23.4/bin/node")
        self.assertEqual(H44._reset_leftovers("cr", "claude"), [])
        os.remove(node)
        self.assertEqual(H44._reset_leftovers("cr", "claude"), [os.path.join(self.tmp, "opt/node-v22.23.4")])
        self.put("opt/asl-zello-bridge/x")
        self.put("etc/systemd/system/asl-zello-bridge.service")
        self.assertEqual(H44._reset_leftovers("zl", "upstream"), [])

    def test_a_strangers_file_is_kept(self):
        path = self.put("tmp/bookworm", "my notes")
        with mock.patch.object(H44, "_RESET_PATHS", {"dv": [("/tmp/bookworm", "", "")]}), \
                mock.patch.object(H44.glob, "glob", lambda p: [p]), mock.patch.object(H44.os.path, "exists", lambda p: False), \
                mock.patch.object(H44.Path, "read_text", lambda s, **k: self.read(path)):
            self.assertEqual(H44._reset_leftovers("dv", "bookworm"), [])
            self.put("tmp/bookworm", "wget http://dvswitch.org/bookworm")
            self.assertEqual(H44._reset_leftovers("dv", "bookworm"), ["/tmp/bookworm"])

    def test_refused_while_a_step_runs_or_for_an_unknown_tab(self):
        H44._JOBS["asl3_install_bookworm_a"] = {"status": "running"}
        for sure in (False, True):
            self.assertIn("still running", H44._dispatch_steps_reset({"tab": "asl3", "distro": "bookworm", "confirm": sure})["output"])
        self.assertTrue(H44._dispatch_steps_reset({"tab": "cr", "distro": "claude"})["success"])
        self.units = [H44._UNIT_JOB_PREFIX + "cr_install_claude_x.service"]
        self.assertFalse(H44._dispatch_steps_reset({"tab": "cr", "distro": "claude"})["success"])
        for bad in ({}, {"tab": "asl3", "distro": "../x"}, {"tab": ["asl3"], "distro": "bookworm"}):
            self.assertIn("Unknown install", H44._dispatch_steps_reset(bad)["output"])

    def test_a_dpkg_failure_stops_the_rest(self):
        deb = self.put("tmp/asl-apt-repos.deb12_all.deb")
        self.pk, self.rc = "iF |asterisk|\n", False
        res = H44._reset_run("asl3", "bookworm")
        self.assertFalse(res["success"])
        self.assertTrue(os.path.exists(deb))


class Handler:
    def __init__(self):
        self.sent = []

    def _send_json(self, status, payload):
        self.sent.append((status, payload))

    def _error_json(self, status, message):
        self.sent.append((status, {"message": message}))


class Available(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(dir=WORK)
        self.units = os.path.join(self.dir, "units")
        self.lib = os.path.join(self.dir, "lib")
        os.makedirs(self.units)
        os.makedirs(self.lib)
        self.target = os.path.join(self.dir, "pibrary.py")
        self.comp = next(c for c in IM.COMPONENTS if c["category"] == "pibrary")
        self.log = []
        self.state = "inactive"
        IM._install_failed.clear()
        IM._running_installs.clear()
        for name, val in (("_SYSTEMD_UNIT_DIR", self.units), ("resolve_installed_target", lambda c: self.target), ("LIB_SUBDIRS", {"pibrary": self.lib}),
                          ("systemctl_is_active", lambda u: self.state), ("_diskimg_busy_reason", lambda: ""), ("prepare_install", lambda *a: None),
                          ("log_event", lambda m, *a: self.log.append(m))):
            p = mock.patch.object(IM, name, val)
            p.start()
            self.addCleanup(p.stop)

    def script(self, rc=0):
        path = os.path.join(self.lib, "pibrary_v0_20_0_20261227.py")
        with open(path, "w") as fh:
            fh.write("#!/usr/bin/env python3\nimport sys\nVERSION = '0.20.0'\n# --install --uninstall\n"
                     f"open({os.path.join(self.dir, 'ran')!r}, 'a').write(' '.join(sys.argv[1:]) + '\\n')\nsys.exit({rc} if '--install' in sys.argv else 0)\n")
        os.chmod(path, 0o755)
        return path

    def ran(self):
        try:
            with open(os.path.join(self.dir, "ran")) as fh:
                return fh.read().split()
        except FileNotFoundError:
            return []

    def unit(self, script):
        with open(os.path.join(self.units, self.comp["service"] + ".service"), "w") as fh:
            fh.write(f"[Service]\nExecStart=/usr/bin/python3 /usr/local/bin/asl_dvs_launch.py {script}\n")

    def card(self):
        row = {"category": "pibrary", "name": "Pibrary", "installed": False, "state": self.state, "service": "pibrary"}
        return IM.render_available_card_html([row], {"pibrary": [{"name": "pibrary_v0_20_0_20261227.py", "version": "0.20.0"}]})

    def ask(self, **kw):
        h = Handler()
        body = {"category": "pibrary", "name": "pibrary_v0_20_0_20261227.py", "confirm": True}
        body.update(kw)
        with mock.patch.object(IM.threading, "Thread", lambda target, args, daemon: mock.Mock(start=lambda: target(*args))), \
                mock.patch.object(IM, "script_has_self_uninstall", lambda p: "nounin" not in p):
            IM.InstmonHandler._action_install_reset(h, body)
        return h.sent[-1]

    def test_no_reset_for_a_tool_that_was_never_tried(self):
        self.assertNotIn("install_reset", self.card())

    def test_a_failed_install_shows_reset_and_reset_clears_it(self):
        path = self.script(rc=1)
        IM.run_self_install_bg(path, os.path.basename(path), self.comp)
        self.assertIn('data-action="install_reset"', self.card())
        self.assertIn('data-action="install"', self.card())
        self.assertEqual(self.ask()[0], 200)
        self.assertEqual(self.ran(), ["--install", "--uninstall"])
        self.assertNotIn("install_reset", self.card())
        self.assertFalse(IM._running_installs)

    def test_a_good_install_or_a_running_service_has_none(self):
        IM._install_failed.add("pibrary")
        self.state = "active"
        self.assertNotIn("install_reset", self.card())
        self.assertEqual(self.ask()[0], 409)
        self.state = "inactive"
        with open(self.target, "w") as fh:
            fh.write("x")
        self.assertFalse(IM.install_left("pibrary", "inactive"))
        self.assertEqual(self.ask()[0], 409)
        self.assertEqual(self.ran(), [])

    def test_a_service_file_without_its_program_counts_as_left_over(self):
        mine = os.path.join(self.dir, "elsewhere.py")
        self.unit(mine)
        self.assertTrue(IM.install_left("pibrary", "inactive"))
        with open(mine, "w") as fh:
            fh.write("x")
        self.assertFalse(IM.install_left("pibrary", "inactive"))

    def test_refusals(self):
        self.script()
        self.assertEqual(self.ask(confirm=False)[0], 400)
        self.assertEqual(self.ask(category="nope")[0], 400)
        self.assertEqual(self.ask(category="instmon")[0], 400)
        self.assertEqual(self.ask(name="../../etc/passwd")[0], 404)
        self.assertEqual(self.ask(name="gone.py")[0], 404)
        with open(os.path.join(self.lib, "nounin.py"), "w") as fh:
            fh.write("x")
        self.assertEqual(self.ask(name="nounin.py")[0], 400)
        IM._running_installs.add(self.comp["service"])
        self.assertEqual(self.ask()[0], 409)
        IM._running_installs.clear()
        self.assertEqual(self.ran(), [])


PAGE_JS = r"""
const input = JSON.parse(require("fs").readFileSync(process.argv[2], "utf8"));
let chromium;
try { ({ chromium } = require(input.mod || "playwright")); } catch (e) { console.log(JSON.stringify({skip: "no playwright"})); process.exit(0); }
(async () => {
  let browser;
  try { browser = await chromium.launch({ headless: true, args: ["--no-sandbox"] }); } catch (e) { console.log(JSON.stringify({skip: "no browser"})); return; }
  const out = { posts: [], asked: [], errors: [], rows: {} };
  const page = await browser.newPage({ viewport: { width: 900, height: 700 } });
  let yes = false, polls = 0;
  page.on("pageerror", (e) => out.errors.push(e.message));
  page.on("dialog", (d) => { out.asked.push(d.message()); yes ? d.accept() : d.dismiss(); });
  await page.route("**/*", (r) => {
    const u = new URL(r.request().url()), json = (o) => r.fulfill({ contentType: "application/json", body: JSON.stringify(o) });
    if (u.pathname === "/") return r.fulfill({ contentType: "text/html", body: input.html });
    if (u.pathname === "/api/steps/reset") { const b = JSON.parse(r.request().postData()); out.posts.push(b); return json(b.confirm ? { status: "running", job_key: "reset_x" } : { success: true, status: "done", output: "Removes: thing" }); }
    if (u.pathname === "/api/action_status" && u.search.includes("reset_x")) return json(++polls < 2 ? { status: "running" } : { status: "done", success: true, output: "Reset. Every step is back to Not run." });
    const list = /^\/api\/(\w+)\/script$/.exec(u.pathname);
    if (list && input.steps[list[1]]) return json({ install: input.steps[list[1]], purge: {} });
    return r.fulfill({ status: 503, contentType: "application/json", body: "{}" });
  });
  await page.goto("http://node.test/");
  await page.waitForTimeout(400);
  await page.evaluate(() => { for (const id of ["login-screen", "login-overlay"]) { const e = document.getElementById(id); if (e) e.style.display = "none"; } });
  for (const [p, tab] of Object.entries(input.tabs)) {
    await page.evaluate((tab) => clickTab(tab), tab);
    await page.waitForSelector("#" + p + "-reset", { state: "attached", timeout: 5000 });
    out.rows[p] = await page.evaluate((p) => document.getElementById(p + "-reset").getAttribute("onclick"), p);
  }
  await page.evaluate(() => clickTab("claude-remote"));
  await page.waitForTimeout(300);
  const key = await page.evaluate(() => { const d = crCurrentDistro(); _crState["install_" + d + "_x"] = { status: "done", success: false }; return d; });
  if (input.shot) { await page.locator("#cr-reset").scrollIntoViewIfNeeded(); await page.screenshot({ path: input.shot + "h44reset.png" }); }
  out.hidden = await page.evaluate(() => getComputedStyle(document.getElementById("cr-reset-out")).display === "none");
  await page.click("#cr-reset");
  await page.waitForFunction(() => /Not reset/.test(document.getElementById("cr-reset-out").textContent));
  out.kept = await page.evaluate((d) => !!_crState["install_" + d + "_x"], key);
  yes = true;
  await page.click("#cr-reset");
  await page.waitForFunction(() => /^Reset\./.test(document.getElementById("cr-reset-out").textContent), null, { timeout: 8000 });
  out.cleared = await page.evaluate((d) => !_crState["install_" + d + "_x"], key);
  out.enabled = await page.evaluate(() => !document.getElementById("cr-reset").disabled);
  if (input.shot) await page.screenshot({ path: input.shot + "h44reset2.png" });
  console.log(JSON.stringify(out));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""


CARDS_JS = r"""
const input = JSON.parse(require("fs").readFileSync(process.argv[2], "utf8"));
let chromium;
try { ({ chromium } = require(input.mod || "playwright")); } catch (e) { console.log(JSON.stringify({skip: "no playwright"})); process.exit(0); }
(async () => {
  let browser;
  try { browser = await chromium.launch({ headless: true, args: ["--no-sandbox"] }); } catch (e) { console.log(JSON.stringify({skip: "no browser"})); return; }
  const out = { errors: [], fits: [], posts: [], asked: [], shown: {}, net: [] };
  const show = () => { for (const id of ["login-screen", "login-overlay"]) { const e = document.getElementById(id); if (e) e.style.display = "none"; } };
  for (const [w, h] of [[900, 560], [320, 480]]) {
    const page = await browser.newPage({ viewport: { width: w, height: h } });
    let yes = false;
    page.on("pageerror", (e) => out.errors.push("instmon " + e.message));
    page.on("dialog", (d) => { out.asked.push(d.message()); yes ? d.accept() : d.dismiss(); });
    await page.route("**/*", (r) => {
      const u = new URL(r.request().url()).pathname;
      if (u === "/") return r.fulfill({ contentType: "text/html", body: input.instmon });
      if (u === "/api/action") { out.posts.push(JSON.parse(r.request().postData())); return r.fulfill({ contentType: "application/json", body: '{"message":"ok","level":"info"}' }); }
      return r.fulfill({ status: 503, contentType: "application/json", body: "{}" });
    });
    await page.goto("http://node.test/");
    await page.waitForTimeout(300);
    await page.evaluate(show);
    await page.evaluate((card) => { const c = document.getElementById("components"); c.innerHTML = card; c.hidden = false; for (let e = c; e; e = e.parentElement) { e.hidden = false; if (getComputedStyle(e).display === "none") e.style.display = "block"; } wireButtons(); }, input.card);
    out.fits.push(await page.evaluate(() => { const b = document.querySelector('[data-action="install_reset"]'); b.scrollIntoView({ block: "center" }); const r = b.getBoundingClientRect(), row = b.closest(".avail-row").getBoundingClientRect(); return r.width > 0 && r.right <= row.right + 1 && r.right <= innerWidth && r.left >= 0; }));
    if (input.shot) await page.screenshot({ path: input.shot + "avail" + w + ".png" });
    if (w === 900) {
      await page.click('[data-action="install_reset"]');
      await page.waitForTimeout(150);
      out.refused = out.posts.length;
      yes = true;
      await page.click('[data-action="install_reset"]');
      await page.waitForTimeout(150);
    }
    await page.close();
  }
  const page = await browser.newPage({ viewport: { width: 900, height: 900 } });
  const net = { ok: true, hostname: "n", name: "n.local", hosts_ok: true, installed: true, active: false, left: true, root: true, addrs: [], tools: [], blocked: [] };
  let job = { status: "done", action: "host_avahi", success: false, lines: ["E: failed"], finished_key: "a" };
  page.on("pageerror", (e) => out.errors.push("sysmon " + e.message));
  await page.route("**/*", (r) => {
    const u = new URL(r.request().url()).pathname, json = (o) => r.fulfill({ contentType: "application/json", body: JSON.stringify(o) });
    if (u === "/") return r.fulfill({ contentType: "text/html", body: input.sysmon });
    if (u === "/api/net") return json(net);
    if (u === "/api/net/job") return json(job);
    if (u === "/api/net/run") { const b = JSON.parse(r.request().postData()); out.net.push(b); net.left = false; net.installed = false; job = { status: "done", action: b.action, success: true, lines: ["Reset. Ready to run again."], finished_key: "b" }; return json({ ok: true, message: "x", action: b.action }); }
    return r.fulfill({ status: 503, contentType: "application/json", body: "{}" });
  });
  await page.goto("http://node.test/");
  await page.waitForTimeout(300);
  await page.evaluate(show);
  const seen = () => page.evaluate(() => { const b = document.getElementById("net-reset"); return [b.style.display !== "none", document.getElementById("net-pill-host_avahi").textContent, document.getElementById("net-console-host_avahi").textContent]; });
  const load = async () => { await page.evaluate(async () => { _enabledTabSet.add("net"); document.querySelectorAll(".panel.active").forEach((p) => p.classList.remove("active")); document.getElementById("panel-net").classList.add("active"); await loadTab_net(); }); await page.waitForTimeout(300); };
  await load();
  out.shown.failed = await seen();
  if (input.shot) { await page.locator("#net-reset").scrollIntoViewIfNeeded(); await page.screenshot({ path: input.shot + "net.png" }); }
  await page.click("#net-reset");
  await page.click("#modal-btns .btn-muted");
  await page.waitForTimeout(150);
  out.netRefused = out.net.length;
  await page.click("#net-reset");
  await page.click("#modal-ok");
  await page.waitForTimeout(400);
  out.shown.reset = await seen();
  Object.assign(net, { installed: true, active: true, left: true });
  await load();
  out.shown.running = await seen();
  console.log(JSON.stringify(out));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""


FULL_JS = r"""
const input = JSON.parse(require("fs").readFileSync(process.argv[2], "utf8"));
let chromium;
try { ({ chromium } = require(input.mod || "playwright")); } catch (e) { console.log(JSON.stringify({ skip: "no playwright" })); process.exit(0); }
(async () => {
  let browser;
  try { browser = await chromium.launch({ headless: true, args: ["--no-sandbox"] }); } catch (e) { console.log(JSON.stringify({ skip: "no browser" })); return; }
  const out = { sent: [], errors: [], seen: {} };
  const page = await browser.newPage({ viewport: { width: 900, height: 900 } });
  const host = { hostname: "n", hosts_ok: true, avahi_installed: true, avahi_active: false, avahi_left: false, avahi_blocked: [], root: true };
  const net = { ok: true, host, wifi: {}, targets: {}, mtr_installed: false, mtr_left: false, reflectors: {} };
  let job = { status: "idle", action: "", lines: [] };
  page.on("pageerror", (e) => out.errors.push(e.message));
  await page.route("**/*", (r) => {
    const u = new URL(r.request().url()).pathname, json = (o) => r.fulfill({ contentType: "application/json", body: JSON.stringify(o) });
    if (u === "/") return r.fulfill({ contentType: "text/html", body: input.page });
    if (u === "/api/net") return json(net);
    if (u === "/api/net/job") return json(job);
    if (u === "/api/net/run") { const b = JSON.parse(r.request().postData()); out.sent.push(b); if (b.action === "host_reset") { host.avahi_left = false; host.avahi_installed = false; } else net.mtr_left = false; job = { status: "done", action: b.action, success: true, lines: ["Reset. Ready to run again."], finished_key: "k" + out.sent.length }; return json({ ok: true, message: "x", action: b.action }); }
    return r.fulfill({ status: 503, contentType: "application/json", body: "{}" });
  });
  await page.goto("http://node.test/");
  await page.waitForTimeout(300);
  await page.evaluate(() => { for (const id of ["login-screen", "login-overlay"]) { const e = document.getElementById(id); if (e) e.style.display = "none"; } });
  const look = async (name) => {
    await page.evaluate(async () => { document.querySelectorAll(".panel.active").forEach((p) => p.classList.remove("active")); document.getElementById("panel-net").classList.add("active"); await netLoad(); });
    await page.waitForTimeout(250);
    out.seen[name] = await page.evaluate(() => { const on = (id) => document.getElementById(id).style.display !== "none"; return [on("net-reset"), on("net-mtr-reset"), on("net-mtr-install-card"), document.getElementById("net-host-pill-host_avahi").textContent]; });
  };
  const press = async (id, sure) => { await page.click(id); await page.click(sure ? "#modal-ok" : "#modal-btns .btn-muted"); await page.waitForTimeout(400); };
  await look("fresh");
  job = { status: "done", action: "host_avahi", success: false, lines: ["E: failed"], finished_key: "a" };
  host.avahi_left = true;
  await look("announcer failed");
  if (input.shot) { await page.locator("#net-reset").scrollIntoViewIfNeeded(); await page.screenshot({ path: input.shot + "full_net.png" }); }
  await press("#net-reset", false);
  out.refused = out.sent.length;
  await press("#net-reset", true);
  await look("announcer reset");
  out.console = await page.evaluate(() => document.getElementById("net-host-console-host_avahi").textContent);
  job = { status: "done", action: "install_mtr", success: false, lines: ["E: failed"], finished_key: "b" };
  Object.assign(net, { mtr_installed: true, mtr_left: true });
  await look("mtr half there");
  await press("#net-mtr-reset", true);
  net.mtr_installed = false;
  await look("mtr reset");
  job = { status: "idle", action: "", lines: [] };
  Object.assign(host, { avahi_active: true, avahi_left: true });
  net.mtr_installed = true;
  await look("both work");
  console.log(JSON.stringify(out));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""


class Page(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_reset_on_the_full_sysmon_page(self):
        js, arg = os.path.join(WORK, "f.js"), os.path.join(WORK, "f.json")
        with open(js, "w") as fh:
            fh.write(FULL_JS)
        with open(arg, "w") as fh:
            json.dump({"page": FULL._HTML_BYTES.decode(), "mod": os.environ.get("ASL_TEST_PLAYWRIGHT_MODULE") or "", "shot": os.environ.get("ASL_TEST_SHOT") or ""}, fh)
        r = subprocess.run(["node", js, arg], capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr[:2000])
        out = json.loads(r.stdout.strip().splitlines()[-1])
        if out.get("skip"):
            self.skipTest(out["skip"])
        self.assertEqual((out["errors"], out["refused"], out["sent"]), ([], 0, [{"action": "host_reset"}, {"action": "mtr_reset"}]))
        self.assertEqual(out["console"], "Reset. Ready to run again.")
        self.assertEqual(out["seen"], {"fresh": [False, False, True, "Not run"], "announcer failed": [True, False, True, "Failed"],
                                       "announcer reset": [False, False, True, "Not run"], "mtr half there": [False, True, True, "Not run"],
                                       "mtr reset": [False, False, True, "Not run"], "both work": [False, False, False, "OK"]})

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_reset_on_the_install_monitor_and_sysmon_pages(self):
        js, arg = os.path.join(WORK, "c.js"), os.path.join(WORK, "c.json")
        row = {"category": "pibrary", "name": "Pibrary", "installed": False, "state": "inactive", "service": "pibrary"}
        with mock.patch.object(IM, "install_left", lambda *a: True):
            card = IM.render_available_card_html([row], {"pibrary": [{"name": "pibrary_v0_20_0_20261227.py", "version": "0.20.0"}]})
        with open(js, "w") as fh:
            fh.write(CARDS_JS)
        with open(arg, "w") as fh:
            json.dump({"instmon": IM.render_page(), "card": card, "sysmon": SM._HTML_BYTES.decode(), "mod": os.environ.get("ASL_TEST_PLAYWRIGHT_MODULE") or "",
                       "shot": os.environ.get("ASL_TEST_SHOT") or ""}, fh)
        r = subprocess.run(["node", js, arg], capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr[:2000])
        out = json.loads(r.stdout.strip().splitlines()[-1])
        if out.get("skip"):
            self.skipTest(out["skip"])
        self.assertEqual((out["errors"], out["fits"], out["refused"], out["netRefused"]), ([], [True, True], 0, 0))
        self.assertEqual(out["posts"], [{"action": "install_reset", "category": "pibrary", "name": "pibrary_v0_20_0_20261227.py", "confirm": True}])
        self.assertTrue(all(a.startswith("Reset the Pibrary install?") for a in out["asked"]) and len(out["asked"]) == 2, out["asked"])
        self.assertEqual(out["net"], [{"action": "host_reset"}])
        self.assertEqual(out["shown"]["failed"], [True, "Failed", "E: failed"])
        self.assertEqual(out["shown"]["reset"][::2], [False, "Reset. Ready to run again."])
        self.assertFalse(out["shown"]["running"][0])

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_reset_on_the_44helper_page(self):
        js, arg = os.path.join(WORK, "t.js"), os.path.join(WORK, "a.json")
        with open(js, "w") as fh:
            fh.write(PAGE_JS)
        tabs = {"asl3": "asl3", "dv": "dvswitch", "svx": "svxlink", "m17": "m17", "amp": "amp", "cr": "claude-remote", "cf": "cloudflare",
                                  "zs": "zello", "ra": "remote_access"}
        with open(arg, "w") as fh:
            json.dump({"html": H44.render_page(configparser.ConfigParser()), "tabs": tabs, "steps": {{"dv": "dvswitch", "svx": "svxlink", "zs": "zello", "ra": "remote"}.get(p, p): H44._reset_catalog("zl" if p == "zs" else p) for p in tabs},
                       "mod": os.environ.get("ASL_TEST_PLAYWRIGHT_MODULE") or "",
                       "shot": os.environ.get("ASL_TEST_SHOT") or ""}, fh)
        r = subprocess.run(["node", js, arg], capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr[:2000])
        out = json.loads(r.stdout.strip().splitlines()[-1])
        if out.get("skip"):
            self.skipTest(out["skip"])
        for p, got in out["rows"].items():
            self.assertRegex(got, r"^stepsReset\(this,'%s','\w+'\)$" % p, p)
        self.assertEqual(out["posts"], [{"tab": "cr", "distro": "claude", "confirm": c} for c in (False, False, True)])
        self.assertTrue(all("Removes: thing" in a for a in out["asked"]) and len(out["asked"]) == 2, out["asked"])
        self.assertTrue(out["hidden"] and out["kept"] and out["cleared"] and out["enabled"], out)


if __name__ == "__main__":
    unittest.main()

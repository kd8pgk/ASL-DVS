import glob
import http.client
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = os.path.realpath(tempfile.mkdtemp(prefix="pib_busy_"))
os.environ["PIBRARY_CONFIG_DIR"] = os.path.join(WORK, "conf")
os.environ["PIBRARY_STAGE_DIR"] = os.path.join(WORK, "staged")
os.environ["NODERECORDER_CONFIG_DIR"] = os.path.join(WORK, "rconf")
os.environ["NODERECORDER_RPT_CONF"] = os.path.join(WORK, "rpt.conf")
os.environ["PIBRARY_BUSY"] = os.environ["NODERECORDER_BUSY"] = BUSY = os.path.join(WORK, "run", "busy.json")
for name in ("conf", "rconf"):
    os.makedirs(os.path.join(WORK, name))


def load(pattern, name):
    def key(f):
        return [int(x) for x in re.findall(r"\d+", os.path.basename(f))[:3]]
    spec = importlib.util.spec_from_file_location(name, sorted(glob.glob(os.path.join(ROOT, pattern)), key=key)[-1])
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


pib = load("pibrary_v[0-9]*.py", "pib_busy_under_test")
nr = load("noderecorder_v[0-9]*.py", "nr_busy_under_test")


class Base(unittest.TestCase):
    def setUp(self):
        self.lib = tempfile.mkdtemp(dir=WORK)
        self.dir = os.path.join(self.lib, "audio", "Recordings")
        os.makedirs(self.dir)
        cfg = {"library_root": self.lib, "allow_write": True, "usb_uuid": ""}
        real = pib._cfg_get
        for mod, name, val in ((pib, "_cfg_get", lambda k: cfg[k] if k in cfg else real(k)), (pib, "_library_online", lambda: True),
                               (pib, "_media_roots", lambda: [self.lib]), (pib, "log_event", lambda *a: None),
                               (nr, "log_event", lambda *a: None), (nr, "_busy_said", {"on": True, "files": None}),
                               (nr, "storage_pick", lambda: {"ok": True, "path": self.dir}), (nr, "retention_enforce", lambda d, need: 0),
                               (nr, "ENGINE", nr.RecordingEngine())):
            p = mock.patch.object(mod, name, val)
            p.start()
            self.addCleanup(p.stop)
        pib._scan_cache.clear()
        self.addCleanup(lambda: os.path.exists(BUSY) and os.unlink(BUSY))

    def put(self, name, text="x"):
        path = os.path.join(self.dir, name)
        with open(path, "w") as fh:
            fh.write(text)
        return path

    def say(self, *files, **more):
        os.makedirs(os.path.dirname(BUSY), exist_ok=True)
        with open("/proc/self/stat") as fh:
            started = fh.read().rsplit(")", 1)[1].split()[19]
        with open(BUSY, "w") as fh:
            json.dump(dict({"pid": os.getpid(), "started": started, "files": [{"path": p, "state": s} for p, s in files]}, **more), fh)


class Lock(Base):
    def test_a_real_recording_is_locked_until_it_is_saved_and_converted(self):
        gate, turns = threading.Event(), []

        def encode(wav, encoder, kbps):
            turns.append(pib.recorder_busy().get(wav))
            gate.wait(10)
            os.replace(wav, wav[:-4] + ".mp3")
            return True, "done"

        real = nr._cfg_get
        with mock.patch.object(nr, "encode_file", encode), mock.patch.object(nr, "encoder_path", lambda *a: "/bin/true"), \
                mock.patch.object(nr, "_cfg_get", lambda k: {"record_convert": True, "transcribe_auto": False}.get(k, real(k))):
            ok, msg, name = nr.ENGINE.start({"name": "Net", "format": "ulaw"}, None)
            self.assertTrue(ok, msg)
            rel = "Recordings/" + name
            nr.ENGINE.feed(b"\1\0" * 160)
            self.assertEqual(list(pib.lib_busy("audio").values()), ["recording"])
            code, d = pib.lib_trash("audio", [rel])
            self.assertEqual((code, d["trashed"], d["problems"]),
                             (200, 0, [rel + ": it is still recording; try again when that is done"]))
            self.assertIn("in it is still recording", pib.lib_trash("audio", ["Recordings"])[1]["problems"][0])
            self.assertEqual(pib.lib_rename("audio", rel, "other.wav")[0], 409)
            self.assertEqual(pib.lib_move("audio", [rel], "")[1]["moved"], [])
            self.assertTrue(nr.ENGINE.stop()[0])
            until = time.time() + 5
            while not turns and time.time() < until:
                time.sleep(0.02)
            self.assertEqual(turns, ["converting"])
            self.assertIn("is being converted", pib.lib_trash("audio", [rel])[1]["problems"][0])
            gate.set()
            while pib.recorder_busy() and time.time() < until:
                time.sleep(0.02)
        self.assertEqual(pib.recorder_busy(), {})
        self.assertEqual(os.listdir(self.dir), [name[:-4] + ".mp3"])
        self.assertEqual(pib.lib_trash("audio", [rel[:-4] + ".mp3"])[1]["trashed"], 1)

    def test_the_other_files_still_go(self):
        self.say((self.put("a.wav"), "waiting"))
        self.put("b.wav")
        code, d = pib.lib_trash("audio", ["Recordings/a.wav", "Recordings/b.wav"])
        self.assertEqual((code, d["trashed"], len(d["problems"]), os.listdir(self.dir)), (200, 1, 1, ["a.wav"]))
        self.assertEqual(pib.lib_busy("audio"), {pib._make_id(0, "Recordings/a.wav"): "waiting"})
        self.assertEqual(pib.lib_busy("pdf"), {})

    def test_an_old_list_locks_nothing(self):
        path = self.put("a.wav")
        self.say((path, "recording"), started="1")
        self.assertEqual(pib.recorder_busy(), {})
        self.say((path, "recording"), pid=2 ** 22 + 1)
        self.assertEqual(pib.recorder_busy(), {})
        for text in ("", "[]", "{}", '{"pid": "x"}', '{"pid": %d, "files": 3}' % os.getpid()):
            with open(BUSY, "w") as fh:
                fh.write(text)
            self.assertEqual(pib.recorder_busy(), {}, text)
        self.say((path, "recording"), (3, "recording"))
        self.assertEqual(pib.recorder_busy(), {})
        self.assertEqual(pib.lib_trash("audio", ["Recordings/a.wav"])[1]["trashed"], 1)

    def test_a_file_another_program_writes_is_locked_without_the_list(self):
        path = self.put("a.wav")
        self.put("b.wav")
        child = subprocess.Popen([sys.executable, "-c", "import sys;f=open(sys.argv[1],'ab');g=open(sys.argv[2]);print('go',flush=True);sys.stdin.read()",
                                  path, os.path.join(self.dir, "b.wav")], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        try:
            child.stdout.readline()
            self.assertEqual(pib.files_being_written(self.lib), {path})
            d = pib.lib_trash("audio", ["Recordings/a.wav", "Recordings/b.wav"])[1]
            self.assertEqual((d["trashed"], d["problems"]), (1, ["Recordings/a.wav: it is still being written; try again when that is done"]))
            os.rename(path, os.path.join(pib._trash_entries()[0]["_path"], "b.wav"))
            self.assertEqual(pib.trash_empty("audio")[1]["deleted"], 0)
            self.assertIn("still being written", pib.trash_empty("audio")[1]["problems"][0])
            with mock.patch.object(pib, "TRASH_DAYS", -1):
                pib._trash_sweep()
            self.assertEqual(len(pib._trash_entries()), 1)
        finally:
            child.communicate()
        self.assertEqual(pib.trash_empty("audio")[1], {"ok": True, "deleted": 1, "problems": []})

    def test_the_recorder_list(self):
        nr.busy_note()
        first = os.stat(BUSY).st_mtime_ns
        with open(BUSY) as fh:
            self.assertEqual(json.load(fh)["files"], [])
        nr.busy_note()
        self.assertEqual(os.stat(BUSY).st_mtime_ns, first)
        os.unlink(BUSY)
        nr.busy_note()
        self.assertTrue(os.path.exists(BUSY))
        with mock.patch.dict(nr._busy_said, on=False):
            os.unlink(BUSY)
            nr.busy_note()
        self.assertFalse(os.path.exists(BUSY))


class Routes(Base):
    def setUp(self):
        super().setUp()
        for p in (mock.patch.object(pib.PibraryHandler, "_authed", lambda self: True), mock.patch.object(pib, "_host_allowed", lambda host: True)):
            p.start()
            self.addCleanup(p.stop)
        self.srv = pib.PibraryServer(("127.0.0.1", 0), pib.PibraryHandler)
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def call(self, method, path, body=None):
        c = http.client.HTTPConnection("127.0.0.1", self.srv.server_address[1], timeout=5)
        try:
            c.request(method, path, body, {"X-Requested-With": "XMLHttpRequest", "Content-Type": "application/json"})
            r = c.getresponse()
            return r.status, json.loads(r.read())
        finally:
            c.close()

    def test_the_list_marks_it_and_an_upload_does_not_replace_it(self):
        self.say((self.put("a.wav"), "recording"))
        mark = {pib._make_id(0, "Recordings/a.wav"): "recording"}
        self.assertEqual(self.call("GET", "/api/lib/list?type=audio")[1]["busy"], mark)
        self.assertEqual(self.call("GET", "/api/lib/busy?type=audio"), (200, {"ok": True, "busy": mark}))
        self.assertEqual(self.call("GET", "/api/lib/busy?type=nope")[0], 400)
        code, d = self.call("POST", "/api/lib/upload?type=audio&dir=Recordings&name=a.wav&force=1", b"new")
        self.assertEqual(code, 409, d)
        self.assertIn("was not replaced: it is still recording", d["error"])
        self.assertNotIn("exists", d)
        self.say()
        code, d = self.call("POST", "/api/lib/upload?type=audio&dir=Recordings&name=a.wav&force=1", b"new")
        self.assertEqual(code, 200, d)


PAGE_JS = r"""
const { chromium } = require(process.env.ASL_TEST_PLAYWRIGHT_MODULE || 'playwright');
(async () => {
  const [url, busy, shot] = process.argv.slice(1);
  const fs = require('fs');
  const out = { errors: [], out: {} };
  const b = await chromium.launch();
  const p = await b.newPage({ viewport: { width: 1000, height: 800 } });
  p.setDefaultTimeout(8000);
  p.on('pageerror', (e) => out.errors.push(e.message));
  p.on('dialog', (d) => d.accept());
  await p.goto(url + '/#audio');
  await p.waitForSelector('#list-audio .item.folder');
  await p.click('#list-audio .item.folder .nm');
  await p.waitForSelector('#list-audio .busyb');
  out.badges = await p.$$eval('#list-audio .busyb', (x) => x.map((e) => e.textContent));
  await p.click('#sel-audio');
  const ticks = p.locator('#list-audio input.selcb');
  for (let i = 0; i < await ticks.count(); i++) await ticks.nth(i).check();
  await p.click('#edd-audio');
  await p.waitForSelector('#popup-overlay.open');
  out.some = await p.textContent('#popup-box');
  await p.click('#popup-overlay');
  out.closed = !(await p.isVisible('#popup-box'));
  await p.locator('#list-audio input.selcb').first().check();
  await p.click('#edd-audio');
  await p.waitForSelector('#popup-overlay.open');
  out.none = await p.textContent('#popup-box');
  const spill = () => p.evaluate(() => ['viewpanel', 'gs-results', 'queuepanel', 'popup-box', 'picker', 'keyhelp'].map((id) => {
    let el = document.getElementById(id);
    if (el.classList.contains('pickov')) el = el.firstElementChild;
    if (!el.getClientRects().length) return '';
    const r = el.getBoundingClientRect();
    const bad = r.left < 7.5 || r.top < 7.5 || r.right > innerWidth - 7.5 || r.bottom > innerHeight - 7.5;
    return bad ? id + ' ' + [r.left, r.top, r.right, r.bottom].map(Math.round).join(' ') : id + ' ok';
  }).filter(Boolean));
  for (const [w, h] of [[1000, 800], [320, 480], [480, 320]]) {
    await p.setViewportSize({ width: w, height: h });
    const got = [];
    await p.evaluate(() => popup('Recordings/' + 'a-long-recording-name_'.repeat(9) + '.wav: it is still recording', 'err'));
    got.push(...await spill());
    await p.evaluate(() => { document.getElementById('popup-overlay').classList.remove('open'); document.getElementById('view-btn').click(); });
    got.push(...await spill());
    await p.evaluate(() => { document.getElementById('view-btn').click(); toggleKeys(true); });
    got.push(...await spill());
    await p.evaluate(() => { toggleKeys(false); pickFolder('audio', [], () => {}); });
    got.push(...await spill());
    await p.evaluate(() => { closePicker(); window.scrollTo(0, 0); document.getElementById('gs-input').value = 'wav'; return gsRun(); });
    got.push(...await spill());
    await p.evaluate(() => { gsHide(); const q = document.getElementById('queuepanel'); q.style.display = ''; fitWindow(); });
    got.push(...await spill());
    await p.evaluate(() => { document.getElementById('queuepanel').style.display = 'none'; });
    out.out[w + 'x' + h] = got;
  }
  if (shot) await p.screenshot({ path: shot });
  await p.setViewportSize({ width: 1000, height: 800 });
  fs.unlinkSync(busy);
  await p.evaluate(() => pollBusy('audio'));
  out.after = await p.$$eval('#list-audio .busyb', (x) => x.length);
  await p.evaluate(() => { document.activeElement.blur(); hideLoginScreen(); });
  await p.evaluate(() => document.getElementById('login-screen').classList.add('open'));
  await p.waitForTimeout(100);
  out.focus = await p.evaluate(() => document.activeElement.id);
  console.log(JSON.stringify(out));
  await b.close();
})();
"""


class Page(Routes):
    test_the_list_marks_it_and_an_upload_does_not_replace_it = None

    def test_page(self):
        have = subprocess.run(["node", "-e", "require(process.env.ASL_TEST_PLAYWRIGHT_MODULE || 'playwright')"], capture_output=True)
        if have.returncode:
            self.skipTest("playwright is not installed (set ASL_TEST_PLAYWRIGHT_MODULE)")
        self.say((self.put("a.wav"), "recording"), (self.put("b.wav"), "converting"))
        for i in range(40):
            self.put("c%02d.wav" % i)
        r = subprocess.run(["node", "-e", PAGE_JS, "http://127.0.0.1:%d" % self.srv.server_address[1], BUSY,
                            os.environ.get("ASL_TEST_SHOT", "")], capture_output=True, text=True, timeout=90)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        d = json.loads(r.stdout)
        self.assertEqual((d["errors"], d["badges"]), ([], ["recording", "converting"]))
        self.assertIn("Moved 40 item(s) to the trash", d["some"])
        self.assertIn("Recordings/b.wav: it is being converted", d["some"])
        self.assertTrue(d["closed"])
        self.assertEqual(d["none"], "Recordings/a.wav: it is still recording; try again when that is done")
        boxes = ["popup-box ok", "viewpanel ok", "keyhelp ok", "picker ok", "gs-results ok", "queuepanel ok"]
        self.assertEqual(d["out"], {size: boxes for size in ("1000x800", "320x480", "480x320")})
        self.assertEqual((d["after"], d["focus"]), (0, "login-pw"))


if __name__ == "__main__":
    unittest.main()

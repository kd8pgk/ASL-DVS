#!/usr/bin/env python3
import glob
import importlib.util
import os
import re
import sys
import tempfile
import time
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def newest(pattern):
    def key(f):
        return [int(x) for x in re.findall(r"\d+", os.path.basename(f))[:3]]
    return sorted(glob.glob(os.path.join(ROOT, pattern)), key=key)[-1]


spec = importlib.util.spec_from_file_location("h44_bt_under_test", newest("44helper_v[0-9]*.py"))
h44 = importlib.util.module_from_spec(spec)
sys.modules["h44_bt_under_test"] = h44
spec.loader.exec_module(h44)

MAC = "AA:BB:CC:DD:EE:0F"

INFO = """Device AA:BB:CC:DD:EE:0F (public)
\tName: M300-XT
\tAlias: BlueParrott M300-XT
\tPaired: yes
\tTrusted: yes
\tConnected: no
\tUUID: Audio Sink                (0000110b-0000-1000-8000-00805f9b34fb)
\tUUID: Handsfree                 (0000111e-0000-1000-8000-00805f9b34fb)
"""

CARDS = """Card #1
\tName: bluez_card.AA_BB_CC_DD_EE_0F
\tProfiles:
\t\toff: Off (sinks: 0, sources: 0, priority: 0, available: yes)
\t\ta2dp-sink: High Fidelity Playback (sinks: 1, sources: 0, priority: 16, available: yes)
\t\theadset-head-unit: Headset Head Unit (sinks: 1, sources: 1, priority: 1, available: yes)
\t\theadset-head-unit-cvsd: Headset (sinks: 1, sources: 1, priority: 1, available: no)
\tActive Profile: a2dp-sink
\tPorts:
\t\theadset-output: Headset (type: Headset)
"""

FAKE = """#!/usr/bin/env python3
import sys
for line in sys.stdin:
    c = line.split()
    if not c:
        continue
    if c[0] == "quit":
        break
    if c[0] == "scan" and c[1] == "on":
        print("[NEW] Device AA:BB:CC:DD:EE:0F BlueParrott", flush=True)
    elif c[0] == "pair":
        print("Request confirmation\\n[agent] Confirm passkey 1 (yes/no):", flush=True)
    elif c[0] == "yes":
        print("Pairing successful", flush=True)
    elif c[0] == "trust":
        print("Changing trust succeeded", flush=True)
    elif c[0] == "connect":
        print("Connection successful", flush=True)
"""


class Parsing(unittest.TestCase):
    def test_devices(self):
        out = h44.bt_parse_devices("\x1b[0;94mDevice aa:bb:cc:dd:ee:0f Head set\x1b[0m\nDevice nonsense x\n")
        self.assertEqual(out, [{"mac": MAC, "name": "Head set"}])

    def test_info(self):
        i = h44.bt_parse_info(INFO)
        self.assertEqual(i["name"], "BlueParrott M300-XT")
        self.assertEqual((i["paired"], i["connected"], i["audio"], i["mic"]), (True, False, True, True))

    def test_cards_and_headset_profile(self):
        card = h44.bt_parse_cards(CARDS)[MAC]
        self.assertEqual(card["profiles"], ["a2dp-sink", "headset-head-unit"])
        self.assertEqual(card["active"], "a2dp-sink")
        self.assertEqual(h44.bt_headset_profile(card["profiles"]), "headset-head-unit")

    def test_boot_disable(self):
        with tempfile.NamedTemporaryFile("w", delete=False) as f:
            f.write("#dtoverlay=disable-bt\n dtoverlay=disable-bt\n")
        self.assertEqual(h44._bt_disabled_in_boot((f.name,)), f.name)
        os.unlink(f.name)
        self.assertEqual(h44._bt_disabled_in_boot((f.name,)), "")

    def test_rfkill(self):
        with tempfile.TemporaryDirectory() as d:
            os.mkdir(d + "/rfkill0")
            for name, val in (("type", "bluetooth"), ("soft", "1"), ("hard", "0")):
                with open(f"{d}/rfkill0/{name}", "w") as f:
                    f.write(val + "\n")
            self.assertEqual(h44._bt_rfkill(d), {"found": True, "soft": True, "hard": False})


class Actions(unittest.TestCase):
    def setUp(self):
        self.saved = {n: getattr(h44, n) for n in ("_require_root", "_start_python_job", "bt_user", "bt_info", "BtSession", "bt_cards")}
        h44._require_root = lambda: None
        h44.bt_user = lambda state=None: ""
        self.jobs = []
        h44._start_python_job = lambda key, fn: self.jobs.append((key, fn)) or {"job_key": key, "status": "running"}

    def tearDown(self):
        for n, v in self.saved.items():
            setattr(h44, n, v)

    def test_bad_input_starts_nothing(self):
        for p in ({"action": "nope"}, {"action": "pair", "mac": "x; reboot"}, {"action": "connect", "mac": ""},
                  {"action": "user", "user": "root"}, {"action": "setup"}):
            self.assertFalse(h44._dispatch_bt_action(p)["success"], p)
        self.assertEqual(self.jobs, [])

    def test_profile_must_be_one_the_device_offers(self):
        h44.bt_cards = lambda user: (h44.bt_parse_cards(CARDS), "")
        r = h44._dispatch_bt_action({"action": "profile", "mac": MAC, "profile": "off"})
        self.assertFalse(r["success"])

    def test_pairing_session(self):
        with tempfile.TemporaryDirectory() as d:
            fake = d + "/bluetoothctl"
            with open(fake, "w") as f:
                f.write(FAKE)
            os.chmod(fake, 0o755)
            real = self.saved["BtSession"]
            h44.BtSession = lambda: real((fake,))
            h44.bt_info = lambda mac: {"paired": False, "mic": False}
            r = h44.bt_pair(MAC, "")
        self.assertTrue(r["success"], r["output"])
        for word in ("Paired", "Trusted", "Connected"):
            self.assertIn(word, r["output"])

    def test_install_keeps_other_packages(self):
        cmd = h44._bt_install_cmd()
        self.assertIn("--no-remove", cmd)
        self.assertTrue(h44._is_apt_mutating(cmd))

    def setup_run(self, masked, starts=True, adapters=("hci0",), boot=""):
        calls = []

        def run(argv, timeout=8):
            calls.append(" ".join(argv))
            if argv[:2] == ["systemctl", "is-enabled"]:
                return (1, masked[argv[2]]) if argv[2] in masked else (0, "enabled")
            if argv[:2] == ["systemctl", "unmask"]:
                masked.pop(argv[-1])
            if argv == ["systemctl", "enable", "--now", "bluetooth"] and ("bluetooth.service" in masked or not starts):
                return 1, "it did not start"
            return 0, ""
        saved = {k: getattr(h44, k) for k in ("bt_run", "bt_user_argv", "_bt_wireplumber_conf", "_bt_adapters", "_bt_disabled_in_boot")}
        h44._bt_adapters, h44._bt_disabled_in_boot = (lambda wait=0: list(adapters)), (lambda: boot)
        h44.bt_run, h44.bt_user_argv, h44._bt_wireplumber_conf = run, (lambda user, argv: argv), (lambda lines: True)
        try:
            return h44._bt_setup("root"), calls
        finally:
            for k, v in saved.items():
                setattr(h44, k, v)

    def test_setup_lifts_a_mask_first(self):
        res, calls = self.setup_run({"bluetooth.service": "masked", "hciuart.service": "masked-runtime"})
        self.assertTrue(res["success"], res["output"])
        self.assertLess(calls.index("systemctl unmask bluetooth.service"), calls.index("systemctl enable --now bluetooth"))
        self.assertIn("systemctl unmask --runtime hciuart.service", calls)
        self.assertIn("Lift the block on bluetooth.service", res["output"])

    def test_setup_unmasks_nothing_when_nothing_is_masked(self):
        res, calls = self.setup_run({})
        self.assertTrue(res["success"])
        self.assertFalse([c for c in calls if "unmask" in c])
        self.assertEqual(calls[-1], "bluetoothctl power on")

    def test_setup_says_why_there_is_no_adapter(self):
        res, calls = self.setup_run({}, adapters=(), boot="/boot/firmware/config.txt")
        self.assertFalse(res["success"])
        self.assertNotIn("bluetoothctl power on", calls)
        self.assertIn("turned off in /boot/firmware/config.txt", res["output"])
        self.assertIn("reboot first", self.setup_run({}, adapters=())[0]["output"])

    def test_setup_does_not_wait_for_an_adapter_without_the_service(self):
        res, calls = self.setup_run({}, starts=False)
        self.assertFalse(res["success"])
        self.assertNotIn("bluetoothctl power on", calls)
        self.assertIn("SKIP  Power on the adapter", res["output"])


class SysMonCard(unittest.TestCase):
    def load(self, pattern, name):
        spec = importlib.util.spec_from_file_location(name, newest(pattern))
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
        return mod

    def check(self, m):
        class H:
            path = "/api/bluetooth?job=1"
            sent = []
            def send_json(self, data, status=200, extra_headers=None):
                self.sent.append((status, data))
            def _client_ip(self):
                return "x"
        h = H()
        self.assertIn("/api/bluetooth", m._GET_ROUTES)
        self.assertIn("/api/bluetooth", m._POST_ROUTES)
        m._route_bt_get(h)
        self.assertEqual(h.sent[-1][1]["job"]["status"], "idle")
        saved = m.os.geteuid, m.bt_user
        m.os.geteuid, m.bt_user = (lambda: 0), (lambda: "")
        try:
            for data in ({"action": "install"}, {"action": "setup"}, {"action": "pair", "mac": "no"}):
                m._route_bt_post(h, data)
                self.assertEqual(h.sent[-1][0], 400, data)
        finally:
            m.os.geteuid, m.bt_user = saved
        job = m.BtJob()
        self.assertTrue(job.start("x", lambda: {"success": True, "output": "ok"}))
        for _ in range(100):
            if job.status()["status"] == "done":
                break
            time.sleep(0.02)
        self.assertEqual((job.status()["success"], job.status()["output"]), (True, "ok"))

    def test_full_build(self):
        self.check(self.load("sysmon_v[0-9]*.py", "sysmon_bt_under_test"))

    def test_pi02w_build(self):
        self.check(self.load("sysmon_pi02w_v[0-9]*.py", "sysmon_pi02w_bt_under_test"))


CONFIG = """# For more options see the docs
dtparam=audio=on
dtoverlay=disable-bt
#dtoverlay=disable-bt
[pi4]
dtoverlay=disable-bt
[pi02]
dtoverlay = pi3-disable-bt
[all]
enable_uart=1
"""
ZERO2 = "Raspberry Pi Zero 2 W Rev 1.0"


class BootSwitch(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory(dir=os.environ.get("BT_TEST_DIR") or None)
        self.addCleanup(self.d.cleanup)
        self.cfg = os.path.join(self.d.name, "config.txt")
        self.write(CONFIG)
        self.boot, self.users, self.chip, self.calls = "boot1", [], "enabled", []
        real_on, real_undo = h44._bt_disabled_in_boot, h44._bt_undo_in_boot
        for name, v in dict(_bt_model=lambda: ZERO2, _bt_boot_id=lambda: self.boot, _bt_serial_users=lambda: self.users,
                            _BT_BOOT_STATE=os.path.join(self.d.name, "state.json"), STATE_DIR=self.d.name,
                            _bt_disabled_in_boot=lambda: real_on((self.cfg,)), _bt_undo_in_boot=lambda: real_undo((self.cfg,)),
                            bt_run=self.run_cmd, _require_root=lambda: None).items():
            p = mock.patch.object(h44, name, v)
            p.start()
            self.addCleanup(p.stop)

    def write(self, text):
        with open(self.cfg, "w", newline="") as f:
            f.write(text)

    def read(self, path=""):
        with open(path or self.cfg, newline="") as f:
            return f.read()

    def run_cmd(self, argv, timeout=8):
        self.calls.append(" ".join(argv))
        if argv[1] == "is-enabled":
            return (0 if self.chip == "enabled" else 1), self.chip
        if argv[1] in ("enable", "disable"):
            self.chip = argv[1] + "d"
        return 0, ""

    def act(self, action, **kw):
        return h44._dispatch_bt_action(dict(kw, action=action))

    def test_on_and_back_off_is_the_same_file(self):
        res = self.act("boot_on")
        self.assertTrue(res["success"], res["output"])
        rows = self.read().splitlines()
        self.assertEqual([n for n, ln in enumerate(rows) if ln.startswith(h44._BT_MARK)], [2, 7])
        self.assertEqual(rows[5], "dtoverlay=disable-bt")
        self.assertEqual(self.read(self.cfg + ".44helper-bt.bak"), CONFIG)
        self.assertEqual((h44._bt_disabled_in_boot(), h44._bt_boot_pending()), ("", "on"))
        self.boot = "boot2"
        self.assertEqual(h44._bt_boot_pending(), "")
        self.assertTrue(self.act("boot_off")["success"])
        self.assertEqual(self.read(), CONFIG)
        self.assertEqual(h44._bt_boot_pending(), "off")
        self.assertFalse(self.act("boot_off")["success"])

    def test_undo_before_the_reboot_needs_no_reboot(self):
        self.act("boot_on")
        self.assertIn("No reboot is needed", self.act("boot_off")["output"])
        self.assertEqual(h44._bt_boot_pending(), "")

    def test_a_line_for_another_model_is_not_the_cause(self):
        self.write("[pi4]\ndtoverlay=disable-bt\n[all]\nenable_uart=1\n")
        self.assertEqual(h44._bt_disabled_in_boot(), "")
        self.assertFalse(self.act("boot_on")["success"])
        with mock.patch.object(h44, "_bt_model", lambda: "Raspberry Pi 4 Model B Rev 1.5"):
            self.assertEqual(h44._bt_disabled_in_boot(), self.cfg)

    def test_windows_line_ends_and_odd_bytes_survive(self):
        raw = b"# caf\xe9\r\ndtoverlay=disable-bt\r\nlast=1"
        with open(self.cfg, "wb") as f:
            f.write(raw)
        self.act("boot_on")
        with open(self.cfg, "rb") as f:
            self.assertEqual(f.read(), raw.replace(b"dtoverlay", h44._BT_MARK.encode() + b"dtoverlay"))
        self.act("boot_off")
        with open(self.cfg, "rb") as f:
            self.assertEqual(f.read(), raw)

    def test_a_board_on_the_serial_port_is_named_and_asked_about(self):
        self.users = ["MMDVM_Bridge (running)"]
        res = self.act("boot_on")
        self.assertFalse(res["success"])
        self.assertIn("MMDVM_Bridge (running)", res["output"])
        self.assertEqual(self.read(), CONFIG)
        self.assertTrue(self.act("boot_on", serial_ok=True)["success"])

    def test_the_chip_service_is_put_back_too(self):
        self.chip = "disabled"
        self.act("boot_on")
        self.assertEqual(self.chip, "enabled")
        self.boot = "boot2"
        self.act("boot_off")
        self.assertEqual(self.chip, "disabled")

    def test_a_chip_service_that_was_on_is_left_alone(self):
        self.act("boot_on")
        self.act("boot_off")
        self.assertFalse([c for c in self.calls if "is-enabled" not in c])

    def test_a_failed_write_changes_nothing(self):
        with mock.patch.object(h44, "atomic_write", side_effect=OSError("read-only")):
            res = self.act("boot_on")
        self.assertFalse(res["success"])
        self.assertEqual(self.read(), CONFIG)

    def test_reboot_needs_a_yes(self):
        with mock.patch.object(h44, "_run_argv", lambda *a, **k: self.fail("rebooted")):
            self.assertFalse(self.act("reboot")["success"])


class Firmware(unittest.TestCase):
    def pkgs(self, model, armbian, have=(), offers=("bluez-firmware", "pi-bluetooth", "armbian-firmware")):
        real = os.path.exists
        with mock.patch.object(h44, "_bt_model", lambda: model), \
                mock.patch.object(h44, "_sysopt_dpkg_installed", lambda p: p in have), \
                mock.patch.object(h44.os.path, "exists", lambda p: armbian if p == "/etc/armbian-release" else real(p)), \
                mock.patch.object(h44, "_half_q", lambda argv, timeout=8: (0, f"{argv[2]}:\n  Installed: (none)\n  Candidate: "
                                                                          f"{'1.2' if argv[2] in offers else '(none)'}\n")):
            return h44._bt_fw_pkgs()

    def test_only_what_apt_offers_and_is_missing(self):
        self.assertEqual(self.pkgs(ZERO2, False), ["bluez-firmware", "pi-bluetooth"])
        self.assertEqual(self.pkgs(ZERO2, False, have=("bluez-firmware",), offers=("bluez-firmware",)), [])
        self.assertEqual(self.pkgs(ZERO2, True), ["armbian-firmware"])
        self.assertEqual(self.pkgs(ZERO2, True, have=("armbian-firmware-full",)), [])
        self.assertEqual(self.pkgs("Some PC", False), [])

    def test_firmware_installed_since_the_start_needs_a_reboot(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(h44, "_bt_model", lambda: ZERO2), \
                mock.patch.object(h44, "_bt_fw_names", lambda: ("bluez-firmware",)):
            self.assertFalse(h44._bt_fw_new(d))
            path = os.path.join(d, "bluez-firmware.list")
            open(path, "w").close()
            for boot, want in ((time.time() - 600, True), (time.time() + 600, False), (0, False)):
                with mock.patch.object(h44, "_bt_btime", lambda b=boot: b):
                    self.assertEqual(h44._bt_fw_new(d), want)

    def test_the_kernel_log_is_read(self):
        for line, want in (("Bluetooth: hci0: BCM: firmware Patch file not found, tried:", True),
                           ("bluetooth hci0: firmware: failed to load brcm/BCM4345C0.hcd (-2)", True),
                           ("Bluetooth: hci0: BCM43430A1 'brcm/BCM43430A1.hcd' Patch", False)):
            with mock.patch.object(h44, "_half_q", lambda argv, timeout=8: (0, line)):
                self.assertEqual(h44._bt_fw_missing(), want, line)

    def test_serial_settings_are_found_but_not_comments(self):
        with tempfile.TemporaryDirectory() as d:
            for name, text in (("a.ini", "; address = /dev/ttyAMA0\n"), ("b.ini", "address = /dev/ttyAMA0 ; AMBE\n"),
                               ("c.ini", "address = /dev/ttyUSB0\n")):
                with open(os.path.join(d, name), "w") as f:
                    f.write(text)
            with mock.patch.object(h44, "_BT_SERIAL_CONFS", (d + "/*.ini",)):
                self.assertEqual([x for x in h44._bt_serial_users() if x.startswith(d)], [os.path.join(d, "b.ini")])

if __name__ == "__main__":
    unittest.main()

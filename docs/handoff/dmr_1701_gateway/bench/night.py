import sys, os, time, json, random, threading, heapq, re, subprocess, unittest, contextlib, collections
sys.dont_write_bytecode = True
REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), *[".."] * 4))
sys.path.insert(0, os.path.join(REPO, "ci")); os.chdir(REPO)
import test_dmrgate as T
OUT = os.environ["NIGHT_OUT"]; MIN = float(os.environ.get("NIGHT_MIN", "2")); SEED = int(os.environ.get("NIGHT_SEED", "1"))
real_popen = subprocess.Popen
class Popen(real_popen):
    def __init__(self, *a, **k):
        if k.get('text'): k['errors'] = 'replace'
        super().__init__(*a, **k)
subprocess.Popen = Popen
TICK = os.sysconf("SC_CLK_TCK")


class Night:
    def note(self, kind, **more):
        with open(os.path.join(OUT, "%s.jsonl" % self.mode), "a") as f:
            f.write(json.dumps(dict(kind=kind, at=round(time.time() - self.t0, 1), **more)) + "\n")

    def setUp(self):
        self.t0 = time.time(); super().setUp(); self.rng = random.Random(SEED); self.took = 0

    def wait_for(self, what, limit):
        end = time.time() + limit
        while time.time() < end:
            if what(): return True
            time.sleep(0.05)
        return bool(what())

    def usage(self):
        out = {}
        for name, run in self.runs.items():
            with contextlib.suppress(OSError):
                stat = open("/proc/%d/stat" % run.pid).read().rsplit(")", 1)[1].split()
                out[name.split(".")[0].replace("dmrgate-", "")] = [int(open("/proc/%d/statm" % run.pid).read().split()[1]) * 4, round((int(stat[11]) + int(stat[12])) / TICK, 1), len(os.listdir("/proc/%d/fd" % run.pid)), int(stat[17])]
        return out

    def dead(self):
        return {name: run.poll() for name, run in self.runs.items() if run.poll() is not None}

    def call_in(self, at, frames=None, limit=8):
        room, _, _, make, wait, _ = self.places[at]
        self.heard.clear(); before = len(self.lines)
        room.say(frames or make(self.took), wait); self.took += 1
        self.wait_for(lambda: any("Call in from" in line for line in self.lines[before:]) and not self.told, limit)
        return [line.split("Call in from ")[1] for line in self.lines[before:] if "Call in from " in line], [call[2] for call in self.heard]

    def call_out(self, room, count=30, limit=5):
        before = len(self.lines); room.heard.clear()
        self.talk(9, count, T.SPEECH)
        self.wait_for(lambda: any("Call out from" in line for line in self.lines[before:]), limit); time.sleep(0.4)
        return [line.split("Call out from ")[1] for line in self.lines[before:] if "Call out from " in line], len(room.heard)

    def linked(self, at, wait=25):
        return self.wait_for(lambda: self.row()["text"] == "Linked to " + self.places[at][2], wait)

    def test_loop(self):
        end, n, was = time.time() + MIN * 60, 0, None
        self.note("start", use=self.usage())
        while time.time() < end:
            n += 1
            at = self.rng.choice((0, 1, None, None) if os.environ.get("NIGHT_FOCUS") and was is not None else (0, 0, 1, 1, None)) if was is not None else self.rng.choice((0, 1))
            say, early = [], self.rng.random() < 0.7
            def go(at=at):
                try:
                    say.append(self.pick("TGIF", "9050") if at is None else self.pick(self.b.name, self.places[at][1]))
                except Exception as e:
                    say.append((0, repr(e)))
            press = threading.Thread(target=go); before = len(self.lines); press.start()
            wait, length = round(self.rng.uniform(*((0.8, 2.4) if os.environ.get("NIGHT_FOCUS") else (0, 4))), 2), self.rng.randint(10, 80)
            early = early or bool(os.environ.get("NIGHT_FOCUS"))
            if early:
                time.sleep(wait); self.talk(9, length, T.SPEECH)
            press.join(60)
            if press.is_alive(): self.note("bad", n=n, what="press hung", target=at)
            if say and say[0][0] != 200: self.note("bad", n=n, what="press refused", target=at, said=say[0], wait=wait if early else None)
            mixed = [line.split("Call out from ")[1] for line in self.lines[before:] if "Call out from " in line]
            lost = [line for line in mixed if ", 0 lost" not in line]
            if lost: self.note("mixed", n=n, target=at, wait=wait if early else None, length=length, lost=lost)
            if at is None:
                ok = self.wait_for(lambda: self.row()["text"] == "Ready, no room linked", 50)
            else:
                ok = self.linked(at)
            if not ok:
                self.note("bad", n=n, what="not linked", target=at, was=was, early=early, wait=wait, length=length, row=self.row()["text"], said=say and say[0], lines=self.lines[-14:])
            was = at
            if at is not None and ok:
                time.sleep(self.rng.uniform(1.6, 4))
                said, got = self.call_out(self.places[at][0])
                if len(said) != 1 or ", 0 lost" not in said[0] or got < self.places[at][5]:
                    self.note("bad", n=n, what="call out", target=at, said=said, got=got, lines=self.lines[-8:])
                time.sleep(3.6)
                said, got = self.call_in(at)
                if len(said) != 1 or ", 0 lost" not in said[0] or len(got) != 1 or got[0] < 15:
                    self.note("bad", n=n, what="call in", target=at, said=said, got=got, lines=self.lines[-8:])
            gone = self.dead()
            if gone:
                self.note("bad", n=n, what="program ended", gone=gone, lines=self.lines[-14:])
                for name in gone: self.unit("restart", name)
            if n % 10 == 0: self.note("use", n=n, use=self.usage(), threads=threading.active_count())
            del self.lines[:-400]
            time.sleep(self.rng.uniform(0.3, 2.5))
        self.note("end", n=n, use=self.usage())

    def bad_line(self, at, loss, jitter, dup=0, gap=0, ends=False):
        room, _, _, make, wait, _ = self.places[at]
        frames = make(self.took); self.took += 1
        out, when, whole = [], 0.0, len(frames)
        for n, data in enumerate(frames):
            when = n * wait + (gap if n > whole // 2 else 0)
            edge = n == 0 or n == whole - 1
            if self.rng.random() < loss and not (ends and edge): continue
            heapq.heappush(out, (when + self.rng.uniform(0, jitter), n, data))
            if self.rng.random() < dup: heapq.heappush(out, (when + self.rng.uniform(0, jitter), n, data))
        self.heard.clear(); before, began = len(self.lines), time.time()
        while out:
            when, _, data = heapq.heappop(out)
            time.sleep(max(0, began + when - time.time())); room.sock.sendto(data, room.peer)
        self.wait_for(lambda: any("Call in from" in line for line in self.lines[before:]) and not self.told, 4); time.sleep(3.2)
        return [line.split("Call in from ")[1] for line in self.lines[before:] if "Call in from " in line], [call[2] for call in self.heard]

    def test_line(self):
        self.pick(self.b.name, self.places[0][1]); self.assertTrue(self.linked(0)); time.sleep(3)
        for loss, jitter, dup, gap in ((0, 0, 0, 0), (.01, 0, 0, 0), (.03, 0, 0, 0), (.1, 0, 0, 0), (.2, 0, 0, 0), (0, .03, 0, 0), (0, .08, 0, 0), (0, .2, 0, 0), (0, 0, .1, 0), (0, 0, 0, .5), (0, 0, 0, 1.2), (0, 0, 0, 2.5), (.05, .08, .02, 0)):
            rows = [self.bad_line(0, loss, jitter, dup, gap) for _ in range(6)]
            self.note("line", loss=loss, jitter=jitter, dup=dup, gap=gap, bursts=[got for _, got in rows], said=[said for said, _ in rows][:2], ended=self.dead(), row=self.row()["text"])
        said, got = self.call_in(0); self.note("after", said=said, got=got)

    def spoil(self, data):
        kind, data = self.rng.randrange(6), bytearray(data)
        if kind == 0:
            for _ in range(self.rng.randint(1, 12)): data[self.rng.randrange(len(data))] ^= 1 << self.rng.randrange(8)
        elif kind == 1: del data[self.rng.randrange(1, len(data)):]
        elif kind == 2: data += self.rng.randbytes(self.rng.randint(1, 900))
        elif kind == 3: data[self.rng.randint(4, 10):] = self.rng.randbytes(self.rng.randint(1, 120))
        elif kind == 4:
            a = self.rng.randrange(len(data)); data[a:a + 8] = b"\xff" * len(data[a:a + 8])
        else: data = bytearray(self.rng.randbytes(self.rng.randint(1, 400)))
        return bytes(data)

    def test_spoiled(self):
        room, _, _, make, _, _ = self.places[0]
        self.pick(self.b.name, self.places[0][1]); self.linked(0); time.sleep(3)
        gate = ("127.0.0.1", self.m.GATE_UDP); crashes = 0
        rf = [T.dmrd(1234567, 9, voice=T.RF_HEAD)] + [T.dmrd(1234567, 9, kind=0x10 if k % 6 == 0 else k % 6, count=k, voice=T.SPEECH) for k in range(1, 7)] + [T.dmrd(1234567, 9, kind=0x22, voice=T.RF_TAIL)]
        for batch in range(int(os.environ.get("NIGHT_BATCHES", "40"))):
            last, good = collections.deque(maxlen=60), make(batch)
            for k in range(400):
                side = self.rng.randrange(3)
                if side < 2 and room.peer:
                    data = good[k % len(good)] if self.rng.random() < .35 else self.spoil(self.rng.choice(good)); last.append(("room", data.hex())); room.sock.sendto(data, room.peer)
                else:
                    data = rf[k % 8] if self.rng.random() < .35 else self.spoil(self.rng.choice(rf)); last.append(("radio", data.hex())); self.host.sendto(data, gate)
                time.sleep(0.004)
                if k % 25 == 0 and self.dead(): break
            time.sleep(0.6); gone = self.dead()
            if gone:
                crashes += 1
                self.note("bad", what="program ended", batch=batch, gone=gone, lines=self.lines[-10:], last=list(last)[-40:] if crashes < 4 else [])
                for name in gone: self.unit("restart", name)
                time.sleep(2)
            if batch % 5 == 4 or gone:
                time.sleep(float(os.environ.get('NIGHT_REST', '4'))); self.pick(self.b.name, self.places[0][1]); ok = self.linked(0, 40); time.sleep(3)
                out, got = self.call_out(room) if ok else ([], 0); time.sleep(3.6); said, inn = self.call_in(0) if ok else ([], [])
                good_now = ok and len(out) == 1 and ", 0 lost" in out[0] and got >= self.places[0][5] and len(said) == 1 and ", 0 lost" in said[0]
                self.note("check" if good_now else "bad", what="after damage", batch=batch, ok=ok, out=out, got=got, said=said, inn=inn, use=self.usage(), row=self.row()["text"])
            del self.lines[:-400]
        self.note("end", crashes=crashes)


class NYsf(Night, T.RealRooms):
    names, mode = ("YSF",), "YSF"
    @property
    def places(self):
        make = lambda n: T.YSF_FRAMES[:1] + T.YSF_FRAMES[1:4] * 8 + T.YSF_FRAMES[4:]
        return [(self.rooms[0], "52", "GB-Echo", make, .1, 15), (self.rooms[1], "74", "ES-Parrot", make, .1, 15)]


class NNxdn(Night, T.RealRooms):
    names, mode = ("NXDN",), "NXDN"
    @property
    def places(self):
        return [(self.rooms[2], "22022", "PA Parrot", lambda n: T.nxdn_frames(77, 22022, 32), .08, 20), (self.rooms[3], "10200", "NXDN NA", lambda n: T.nxdn_frames(77, 10200, 32), .08, 20)]


class NP25(Night, T.RealRooms):
    names, mode = ("P25",), "P25"
    @property
    def places(self):
        return [(self.rooms[4], "22022", "US-PA Parrot", lambda n: T.p25_frames(3101234, 22022, 7), .02, 80), (self.rooms[5], "9050", self.m.spot(self.m.look(self.m.settings_now()), self.b.name, "9050")["name"], lambda n: T.p25_frames(3101234, 9050, 7), .02, 80)]


class NDStar(Night, T.RealRooms):
    names, mode, plus = ("DSTAR",), "DSTAR", int(os.environ.get("NIGHT_PLUS", "0"))
    @property
    def places(self):
        return [(self.rooms[8], "XRF012 A", "XRF012 A", lambda n: T.star_frames("W9NOID", n % 60000 + 1, "XRF012 A", 126), .02, 85), (self.rooms[8], "XRF012 C", "XRF012 C", lambda n: T.star_frames("W9NOID", n % 60000 + 1, "XRF012 C", 126), .02, 85)]

    def test_stop(self):
        unit = self.b.units[0]
        for wait in map(float, os.environ['NIGHT_WAITS'].split()):
            run = self.unit("restart", unit) and self.runs[unit]
            before = len(self.lines); time.sleep(wait); began = time.time(); run.terminate()
            try: run.wait(60); took = round(time.time() - began, 1)
            except subprocess.TimeoutExpired: took = "over 60"; run.kill()
            self.note("stop", case=os.environ.get("NIGHT_CASE"), wait=wait, took=took, code=run.poll(), said=[line for line in self.lines[before:] if re.search("uthent|D-?P|egistered", line)][-5:])


class NM17(Night, T.RealRooms):
    names, mode = ("M17",), "M17"
    @property
    def places(self):
        make = lambda n: T.m17_frames("W9NOID M", n % 60000 + 1, 64)
        return [(self.rooms[6], "440484", "M17-M17 C", make, .04, 40), (self.rooms[7], "M17-USA A", "M17-USA A", make, .04, 40)]


if __name__ == "__main__":
    unittest.main(verbosity=1)

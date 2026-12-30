import base64, glob, os, sys, time, unittest, zlib
sys.argv[0] = "voice"; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import night as N
AUDIO = os.environ["AUDIO"]
LONG = int(os.environ.get("BURSTS", "100"))


def kept(path):
    lines = open(path, encoding="ascii").read().split("\n")
    data, rows = zlib.decompress(base64.b64decode("".join(line for line in lines if " " not in line))), []
    while data:
        size = int.from_bytes(data[3:5], "big")
        rows.append((data[0], int.from_bytes(data[1:3], "big"), data[5:5 + size]))
        data = data[5 + size:]
    return rows


def bursts(path, first=0):
    if path.endswith(".txt"):
        return [row[20:53] for way, _gap, row in kept(path) if way == 0 and row[:4] == b"DMRD" and not row[15] & 0x20]
    data = open(path, "rb").read()
    data = data[4:] if data[:4] == b"AMBE" else data
    out = []
    for at in range(first * 27, len(data) - 26, 27):
        bits = "".join("{:08b}".format(x) for x in data[at:at + 27])
        bits = bits[:108] + "0" * 48 + bits[108:]
        out.append(int(bits, 2).to_bytes(33, "big"))
    return out


class V:
    def say(self, voices):
        gate = ("127.0.0.1", self.m.GATE_UDP)
        for n in range(3):
            self.host.sendto(N.T.dmrd(1234567, 9, count=n, voice=N.T.RF_HEAD), gate)
        began = time.time()
        for n, voice in enumerate(voices):
            self.host.sendto(N.T.dmrd(1234567, 9, kind=0x10 if n % 6 == 0 else n % 6, count=(n + 3) % 256, voice=voice), gate)
            time.sleep(max(0, began + 0.06 * (n + 1) - time.time()))
        self.host.sendto(N.T.dmrd(1234567, 9, kind=0x22, count=(len(voices) + 3) % 256, voice=N.T.RF_TAIL), gate)

    def test_voice(self):
        room, _, _, _, wait, _ = self.places[0]
        self.pick(self.b.name, self.places[0][1])
        self.assertTrue(self.linked(0))
        for level in map(int, os.environ.get("LEVEL", "0").split()):
            if level:
                self.m.bridge_level(self.b, level)
                time.sleep(3)
                self.talk(9, 20, N.T.SPEECH)
                self.linked(0)
                time.sleep(3)
            for path in sorted(glob.glob(AUDIO if AUDIO.endswith(".txt") else os.path.join(AUDIO, os.environ.get("NAMES", "en_US") + ".ambe"))):
                room.heard.clear()
                before = len(self.lines)
                self.say(bursts(path, 10)[:LONG])
                time.sleep(1.5)
                back = list(room.heard)
                room.say(back, 5.0 * LONG / 100 / max(1, len(back)) * 1.2)
                self.wait_for(lambda: sum("Voice from the room" in line for line in self.lines[before:]), 12)
                for line in self.lines[before:]:
                    if "Voice " in line or "Call " in line:
                        print(self.mode, level, os.path.basename(path)[:5], line.split("Z: ")[-1].split(".000 ")[-1][-330:], flush=True)


class VY(V, N.NYsf): pass
class VN(V, N.NNxdn): pass
class VP(V, N.NP25): pass
class VD(V, N.NDStar): pass
class VM(V, N.NM17): pass


if __name__ == "__main__": unittest.main()

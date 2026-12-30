import os, sys, threading, time, unittest
sys.argv[0] = "pending"; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import night as N


class P:
    def change(self, room, wait, length):
        said = []
        press = threading.Thread(target=lambda: said.append(self.pick(*(("TGIF", "9050") if room is None else (self.b.name, self.places[room][1]))))); press.start()
        if wait is not None:
            time.sleep(wait); self.talk(9, length, N.T.SPEECH)
        press.join()
        ok = self.linked(room, 12) if room is not None else self.wait_for(lambda: self.row()["text"] == "Ready, no room linked", 40)
        print(self.mode, "to", room, "at", wait, "ok" if ok else "MISSED: " + self.row()["text"], flush=True)
        return ok

    def test_pending(self):
        for pause in map(float, os.environ.get("PAUSES", "3 30").split()):
            self.change(None, None, 0); time.sleep(3); self.talk(9, 40, N.T.SPEECH); time.sleep(12)
            self.change(1, 1.2, 49); time.sleep(pause)
            print(self.mode, "pause", pause, end=" "); self.change(0, 1.38, 16)
            if self.row()["text"] != "Linked to " + self.places[0][2]:
                time.sleep(12); self.talk(9, 40, N.T.SPEECH)
                print(self.mode, "next key-up:", "linked" if self.linked(0, 8) else "still " + self.row()["text"], flush=True)


class PY(P, N.NYsf): pass
class PN(P, N.NNxdn): pass
class PP(P, N.NP25): pass
class PD(P, N.NDStar): pass
class PM(P, N.NM17): pass


if __name__ == "__main__": unittest.main()

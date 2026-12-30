import re, os, sys, threading, time, unittest
sys.argv[0] = "early"; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import night as N
class E:
    def test_early(self):
        self.pick(self.b.name, self.places[1][1]); self.assertTrue(self.linked(1)); time.sleep(5)
        for n, wait in enumerate(map(float, os.environ.get("WAITS", "0.0 0.2 0.4 0.6 0.8 1.0 1.4 1.8 2.3 2.8").split())):
            at = n % 2; before = len(self.lines); said = []
            if os.environ.get('SHOW') and not n:
                real=self.m.hand_keyed
                def heard(sock, ours, wait):
                    got=real(sock, ours, wait)
                    if got: self.lines.append('XX '+time.strftime('%F %H:%M:%S.',time.gmtime())+'%03d heard kind %x seq %d TG from hand, count wait %.2f'%(time.time()%1*1000, got[15], got[4], wait))
                    return got
                self.m.hand_keyed=heard
            press = threading.Thread(target=lambda: said.append(self.pick(self.b.name, self.places[at][1]))); press.start(); time.sleep(wait); self.talk(9, 60, N.T.SPEECH); press.join()
            ok = self.linked(at, 12); told = [l.split("Call out from ")[1][:75] for l in self.lines[before:] if "Call out from " in l]
            print(self.mode, wait, "linked" if ok else "NOT LINKED: " + self.row()["text"], said[0][1][:44], told, flush=True)
            if not ok and os.environ.get("SHOW"): print("\n".join(l[3:125] for l in self.lines[before:] if re.search("eflector|header|end of voice|ransmission|Logged|starting|Call out|TG|inked", l) and "Rewrite" not in l))
            if not ok: self.pick(self.b.name, self.places[at][1]); self.linked(at)
            time.sleep(4)
class EY(E, N.NYsf): pass
class EN(E, N.NNxdn): pass
class EP(E, N.NP25): pass
class ED(E, N.NDStar): pass
class EM(E, N.NM17): pass
if __name__ == "__main__": unittest.main()

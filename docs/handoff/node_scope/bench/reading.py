#!/usr/bin/env python3
import array
import math
import random

FRAME, RATE, TOP = 160, 8000, 32767
LOUD, HIGH, LOW, QUIET = -13.0, -14.0, -24.0, -30.0
CLIP_SHARE, GAP_ROOM, LOST_SHARE, SPEECH_MIN = 1.0, 15.0, 1.0, 5.0
TIERS = ("one way", "lost", "clipped", "clipped earlier", "too loud", "too quiet", "noisy")
WORDS = {
    "one way": "is keyed but carries no sound",
    "lost": "loses pieces of the sound",
    "clipped": "makes the voice too loud: the top of the sound is cut off",
    "clipped earlier": "brings sound that was already cut off before it got here",
    "too loud": "makes the voice too loud",
    "too quiet": "makes the voice too quiet",
    "noisy": "adds noise behind the voice",
}


def db(power):
    return 10.0 * math.log10(max(power, 1e-12))


def runs(pcm, top):
    longest = now = 0
    last = None
    for x in pcm:
        now = now + 1 if x == last and abs(x) >= top else 1 if abs(x) >= top else 0
        longest, last = max(longest, now), x
    return longest


def measure(frames, lost=0):
    levels = [db(sum(map(int.__mul__, pcm, pcm)) / len(pcm) / 32768.0 ** 2) for pcm in frames]
    peaks = [max(max(pcm), -min(pcm)) for pcm in frames]
    ranked = sorted(levels)
    floor, top = ranked[len(ranked) // 10], ranked[-1]
    voiced = [n for n, level in enumerate(levels) if level > -50.0 and level > top - 20.0 and (level > floor + 6.0 or top < floor + 6.0)]
    peak = max(peaks)
    flat = sum(runs(frames[n], 0.97 * peak) >= 4 for n in voiced)
    share = 100.0 * flat / len(voiced) if voiced else 0.0
    return {"seconds": len(voiced) * FRAME / RATE, "voice": db(sum(10.0 ** (levels[n] / 10.0) for n in voiced) / len(voiced)) if voiced else None,
            "peak": 20.0 * math.log10(max(peak, 1) / 32768.0), "noise": max(floor, -90.0), "clip": share if peak >= TOP else 0.0,
            "flat": share if peak < TOP else 0.0, "lost": 100.0 * lost / (len(frames) + lost)}


def faults(m):
    if m["voice"] is None:
        return {"one way"}
    found = {name for name, wrong in (("lost", m["lost"] > LOST_SHARE), ("clipped", m["clip"] > CLIP_SHARE), ("clipped earlier", m["flat"] > CLIP_SHARE),
                                      ("too loud", m["voice"] > LOUD), ("too quiet", m["voice"] < QUIET),
                                      ("noisy", m["noise"] > -60.0 and m["voice"] - m["noise"] < GAP_ROOM)) if wrong}
    return found


def read(wires):
    known, causes = set(), []
    for box, m in wires:
        now = faults(m)
        new = now - known - ({"clipped earlier"} if "clipped" in known else set()) - ({"too loud"} if "clipped" in now else set())
        causes += [(name, box) for name in new]
        known |= now
    return sorted(causes, key=lambda row: TIERS.index(row[0]))


def say(wires):
    causes = read(wires)
    if wires[0][1]["voice"] is not None and wires[0][1]["seconds"] < SPEECH_MIN:
        return "Too little voice to judge: %.0f seconds, 5 are needed." % wires[0][1]["seconds"]
    return " ".join("%s %s." % (box, WORDS[name]) for name, box in causes[:2]) or "Good all the way through."


def speech(level, seconds=20, noise=-75.0, seed=1):
    rnd, out, phase = random.Random(seed), [], 0.0
    for k in range(int(seconds * RATE / FRAME)):
        beat = max(0.0, math.sin(2 * math.pi * k / 11.0)) * (k % 60 < 44)
        pitch = 130.0 + 25.0 * math.sin(k / 17.0)
        for _n in range(FRAME):
            phase += 2 * math.pi * pitch / RATE
            out.append(beat * sum(math.sin(h * phase) / h ** 0.8 for h in (2, 3, 4, 5, 7, 9)))
    voiced = [x for x in out if x]
    size = 10.0 ** (level / 20.0) * 32768.0 / math.sqrt(sum(x * x for x in voiced) / len(voiced))
    hiss = 10.0 ** (noise / 20.0) * 32768.0
    return [x * size + rnd.gauss(0.0, hiss) for x in out]


def box(sound, gain=0.0, drop=0.0, mute=False, seed=2):
    rnd, factor = random.Random(seed), 0.0 if mute else 10.0 ** (gain / 20.0)
    pcm = [max(-TOP - 1, min(TOP, round(x * factor))) for x in sound]
    frames = [array.array("h", pcm[n:n + FRAME]) for n in range(0, len(pcm), FRAME)]
    kept = [f for f in frames if rnd.random() >= drop]
    return [x for f in kept for x in f], measure(kept, len(frames) - len(kept))


def path(start, *steps):
    sound, first = box(start)
    wires = [("The station", first)]
    for name, how in steps:
        sound, m = box(sound, **how)
        wires.append((name, m))
    return wires


CASES = (
    ("nothing wrong", path(speech(-20), ("DVSwitch", {}), ("ASL", {})), []),
    ("usrpGain at 4", path(speech(-20), ("DVSwitch", {"gain": 12.0}), ("ASL", {})), [("clipped", "DVSwitch")]),
    ("the same, turned down later", path(speech(-20), ("DVSwitch", {"gain": 12.0}), ("ASL", {"gain": -9.0})), [("clipped", "DVSwitch")]),
    ("a gain that is 9 dB too high", path(speech(-20), ("DVSwitch", {"gain": 9.0}), ("ASL", {})), [("too loud", "DVSwitch")]),
    ("two faults at once", path(speech(-20), ("The link", {"drop": 0.05}), ("DVSwitch", {"gain": -14.0})), [("lost", "The link"), ("too quiet", "DVSwitch")]),
    ("a quiet station", path(speech(-36), ("DVSwitch", {}), ("ASL", {})), [("too quiet", "The station")]),
    ("tlvGain at 0.2", path(speech(-20), ("ASL", {}), ("DVSwitch", {"gain": -14.0})), [("too quiet", "DVSwitch")]),
    ("cut off before it came in", path([max(-9000, min(9000, x)) for x in speech(-13)], ("DVSwitch", {}), ("ASL", {})), [("clipped earlier", "The station")]),
    ("a line that loses 5%", path(speech(-20), ("The link", {"drop": 0.05}), ("ASL", {})), [("lost", "The link")]),
    ("a noisy room", path(speech(-20, noise=-32), ("DVSwitch", {}), ("ASL", {})), [("noisy", "The station")]),
    ("a wrong port", path(speech(-20), ("DVSwitch", {}), ("ASL", {"mute": True})), [("one way", "ASL")]),
    ("two seconds of a quiet voice", path(speech(-36, seconds=5), ("DVSwitch", {})), [("too quiet", "The station")]),
)

if __name__ == "__main__":
    for title, wires, wanted in CASES:
        print("%s\n  %s" % (title, say(wires)))
        for name, m in wires:
            print("    after %-12s voice %s, peak %5.1f, background %5.1f, cut off %4.1f%%, flat %4.1f%%, lost %.1f%%" % (
                name + ":", "none " if m["voice"] is None else "%5.1f" % m["voice"], m["peak"], m["noise"], m["clip"], m["flat"], m["lost"]))
        assert read(wires) == wanted, (title, read(wires))
    print("Passed: %d of %d." % (len(CASES), len(CASES)))

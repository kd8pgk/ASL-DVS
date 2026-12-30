import math
import random
import sys

RATE = 8000
LOW = (697, 770, 852, 941)
HIGH = (1209, 1336, 1477, 1633)
KEYS = ("123A", "456B", "789C", "*0#D")
WIN = 205
HOP = 41
MIN_MS = 30
CHUNK = 40
THRESH_DB = -30.0
RATIO_DB = 6.0


def tone_for(key):
    for r, row in enumerate(KEYS):
        if key in row:
            return LOW[r], HIGH[row.index(key)]
    raise ValueError(key)


def digit_of(lo, hi):
    return KEYS[LOW.index(lo)][HIGH.index(hi)]


def make(keys, level_db=-12.0, twist_db=0.0, offset_hz=0.0, tone_ms=40, gap_ms=40, noise_db=None, seed=1):
    rnd = random.Random(seed)
    a_lo = 10 ** (level_db / 20)
    a_hi = 10 ** ((level_db + twist_db) / 20)
    out = []
    for k in keys:
        lo, hi = tone_for(k)
        for i in range(int(RATE * tone_ms / 1000)):
            t = i / RATE
            out.append(a_lo * math.sin(2 * math.pi * (lo + offset_hz) * t) + a_hi * math.sin(2 * math.pi * (hi + offset_hz) * t))
        out.extend([0.0] * int(RATE * gap_ms / 1000))
    if noise_db is not None:
        sd = 10 ** (level_db / 20) * 10 ** (noise_db / 20)
        out = [x + rnd.gauss(0, sd) for x in out]
    return out


def amp_db(x, f):
    n = len(x)
    c = 2 * math.cos(2 * math.pi * f / RATE)
    s1 = s2 = 0.0
    for v in x:
        s1, s2 = v + c * s1 - s2, s1
    mag2 = s1 * s1 + s2 * s2 - c * s1 * s2
    return 10 * math.log10(max(4 * mag2 / (n * n), 1e-12))


def best_freq(x, nominal):
    bf = max((nominal + d / 2 for d in range(-60, 61)), key=lambda f: amp_db(x, f))
    return bf


def analyse(samples):
    rows = []
    for start in range(0, len(samples) - WIN + 1, HOP):
        seg = samples[start:start + WIN]
        lo = max(LOW, key=lambda f: amp_db(seg, f))
        hi = max(HIGH, key=lambda f: amp_db(seg, f))
        plo, phi = amp_db(seg, lo), amp_db(seg, hi)
        on = (plo > THRESH_DB and phi > THRESH_DB
              and plo - max(amp_db(seg, f) for f in LOW if f != lo) > RATIO_DB
              and phi - max(amp_db(seg, f) for f in HIGH if f != hi) > RATIO_DB)
        rows.append((start, on, lo, hi))
    events, cur = [], None
    for start, on, lo, hi in rows:
        if on and cur and cur["lo"] == lo and cur["hi"] == hi and start - cur["last"] <= HOP:
            cur["last"] = start
        elif on:
            cur = {"lo": lo, "hi": hi, "first": start, "last": start}
            events.append(cur)
        else:
            cur = None
    report = []
    for e in events:
        span = samples[e["first"]:e["last"] + WIN]
        energy = [sum(v * v for v in span[i:i + CHUNK]) / CHUNK for i in range(0, len(span) - CHUNK + 1, CHUNK)]
        peak = max(energy)
        ms = 1000 * CHUNK / RATE * sum(1 for x in energy if x > peak * 0.1)
        best = max((s for s in range(e["first"], e["last"] + 1, HOP)), key=lambda s: amp_db(samples[s:s + WIN], e["lo"]) + amp_db(samples[s:s + WIN], e["hi"]))
        seg = samples[best:best + WIN]
        flo = best_freq(seg, e["lo"])
        fhi = best_freq(seg, e["hi"])
        plo, phi = amp_db(seg, flo), amp_db(seg, fhi)
        report.append({
            "digit": digit_of(e["lo"], e["hi"]),
            "start_ms": round(e["first"] * 1000 / RATE),
            "ms": round(ms),
            "level_db": round((plo + phi) / 2, 1),
            "twist_db": round(phi - plo, 1),
            "freq_error_hz": round(((flo - e["lo"]) + (fhi - e["hi"])) / 2, 1),
            "ok": ms >= MIN_MS,
        })
    return report


def check(name, got, digits, **want):
    seen = "".join(r["digit"] for r in got if r["ok"])
    good = seen == digits
    for k, (lo, hi) in want.items():
        vals = [r[k] for r in got if r["ok"]]
        good = good and bool(vals) and all(lo <= v <= hi for v in vals)
    print("PASS" if good else "FAIL", name, "->", repr(seen), [(r["level_db"], r["twist_db"], r["freq_error_hz"]) for r in got if r["ok"]][:2])
    return good


def main():
    keys = "123A456B789C*0#D"
    voice = [0.2 * math.sin(2 * math.pi * f * i / RATE) for i in range(RATE) for f in (300, 1100, 2500)]
    tests = [
        check("clean, twist +3 dB", analyse(make(keys, twist_db=3.0)), keys, twist_db=(2.5, 3.5), freq_error_hz=(-0.5, 0.5)),
        check("frequency +12 Hz", analyse(make("5", offset_hz=12.0)), "5", freq_error_hz=(11, 13)),
        check("high group 8 dB low", analyse(make("9", twist_db=-8.0)), "9", twist_db=(-8.5, -7.5)),
        check("noise 25 dB below", analyse(make(keys, noise_db=-25.0)), keys),
        check("level 6 dB down", analyse(make(keys, level_db=-18.0)), keys, level_db=(-18.5, -17.5)),
        check("tone 20 ms is not counted", analyse(make("7", tone_ms=20)), ""),
        check("tone 40 ms is counted", analyse(make("7", tone_ms=40)), "7"),
        check("voice-like mix gives no digit", analyse(voice), ""),
    ]
    print("passed", sum(tests), "of", len(tests))
    return 0 if all(tests) else 1


if __name__ == "__main__":
    sys.exit(main())

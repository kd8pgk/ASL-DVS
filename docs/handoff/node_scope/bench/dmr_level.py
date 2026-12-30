import math

GAINS = (-2.0, -0.67, 0.297941, 0.663728, 1.036829, 1.438136, 1.890077, 2.227970, 2.478289, 2.667544, 2.793619, 2.893261, 3.020630, 3.138586, 3.237579, 3.322570,
         3.432367, 3.571863, 3.696650, 3.814917, 3.920932, 4.022503, 4.123569, 4.228291, 4.370569, 4.543700, 4.707695, 4.848879, 5.056757, 5.326468, 5.777581, 6.874496)
FLOOR = 300.0
OFFSET = -74.7


def places(start):
    row = []
    for n in range(72):
        at = start + (n * 4 % 71 if n < 71 else 71)
        row.append(at + 48 if at >= 108 else at)
    return tuple(row)


PLACES = tuple(places(n * 72) for n in range(3))


def golay24(word):
    code = word << 11
    for n in range(22, 10, -1):
        if code >> n & 1:
            code ^= 0xC75 << (n - 11)
    code |= word << 11
    return code << 1 | bin(code).count("1") & 1


class DmrLevel:
    def __init__(self):
        self.gain = 0.0
        self.pieces = self.damaged = self.voiced = 0
        self.power = 0.0

    def burst(self, burst):
        bits = int.from_bytes(burst, "big")
        out = []
        for row in PLACES:
            self.pieces += 1
            head = 0
            for at in row[:24]:
                head = head << 1 | bits >> 263 - at & 1
            first = head >> 12
            if golay24(first) != head:
                self.damaged += 1
                continue
            low = 0
            for n in (60, 61, 62):
                low = low << 1 | bits >> 263 - row[n] & 1
            tone = first >> 8 << 3 | low
            if tone >= 120 and tone not in (124, 125):
                continue
            self.gain = GAINS[(first & 15) << 1 | bits >> 263 - row[59] & 1] + 0.5 * self.gain
            power = 2.0 ** (2.0 * self.gain)
            if tone < 120 and power > FLOOR:
                self.voiced += 1
                self.power += power
                out.append(10.0 * math.log10(power) + OFFSET)
        return out

    def call(self):
        return 10.0 * math.log10(self.power / self.voiced) + OFFSET if self.voiced else None

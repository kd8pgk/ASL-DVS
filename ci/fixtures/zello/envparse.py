def words(rest):
    out, cur, quote, started, i = [], [], "", False, 0
    while i < len(rest):
        ch = rest[i]
        if quote:
            if ch == "\\" and i + 1 < len(rest):
                cur.append(rest[i + 1]); i += 2; continue
            if ch == quote:
                quote = ""
            else:
                cur.append(ch)
        elif ch in "\"'":
            quote = ch; started = True
        elif ch in " \t":
            if started:
                out.append("".join(cur)); cur, started = [], False
        else:
            cur.append(ch); started = True
        i += 1
    if started:
        out.append("".join(cur))
    return [w.replace("%%", "%") for w in out]

def parse(path):
    env = {}
    try:
        text = open(path, encoding="utf-8").read()
    except OSError:
        return env
    for raw in text.splitlines():
        line = raw.strip()
        if line.lower().startswith("environment="):
            for w in words(line.split("=", 1)[1]):
                if "=" in w:
                    k, v = w.split("=", 1)
                    env[k] = v
    return env

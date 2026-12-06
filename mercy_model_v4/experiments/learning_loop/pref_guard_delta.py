import json, glob, os, sys
sys.path.insert(0, "src")
from mercy_v4 import preferences

orig = preferences._RULES


def read_old(text):
    t = " ".join((text or "").split())
    if not t:
        return None
    for b, d, pat in orig:
        if pat.search(t):
            return (b, d)
    return None


roots = ["runs/mirror-20260913T042916Z",
         sorted(glob.glob("runs/mirror-cloud-*"))[-1]]
roots += sorted(glob.glob("runs/lp-20260922-*"))
roots += sorted(glob.glob("runs/lp-cloud-20260923-*"))
old_hits = new_hits = blocked = 0
blocked_ex = []
for root in roots:
    for p in glob.glob(os.path.join(root, "**", "*.jsonl"), recursive=True):
        for line in open(p, encoding="utf-8"):
            if not line.strip():
                continue
            try:
                r = json.loads(line)
            except Exception:
                continue
            text = r.get("them") or r.get("incoming")
            if not text:
                continue
            o, n = read_old(text), preferences.read(text)
            if o:
                old_hits += 1
            if n:
                new_hits += 1
            if o and not n:
                blocked += 1
                if len(blocked_ex) < 10:
                    blocked_ex.append(text)
print("old %d new %d blocked %d (%.1f%%)"
      % (old_hits, new_hits, blocked, 100.0 * blocked / max(old_hits, 1)))
print("blocked sample:", blocked_ex)
print("pilot self-talk:", preferences.read("i need to stop repeating the phrase"))
print("legit loop complaint:", preferences.read("i think we're just looping"))
print("second-person directive:", preferences.read("you keep saying the same thing"))

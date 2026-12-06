"""REL — is Tavily's relevance score a quality gate independent of DF?

Prereg: PREREGISTRATION_REL.md (frozen before this run). Budget: hard cap 50,
halt-past-cap. Key from env only.

The two hand-listed sets (declared BEFORE any call):
  REAL — tokens SG1 measured as true stated values in the live corpora
  JUNK — tokens the same residue stream surfaced that are discourse/misparse
"""
import json
import os
import statistics
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent

REAL = ["leeds", "york", "teal", "cat", "coffee", "gardening", "juniper",
        "researcher", "quiet", "music", "roy", "windows", "herbs", "flat"]
JUNK = ["looping", "instead", "moved", "anaylzer", "werid", "soemthing",
        "whole", "picture", "doing", "next", "thing", "texting", "convo",
        "meh"]

CAP = 50


def tavily_score(term, key, counter):
    if counter[0] >= CAP:
        raise RuntimeError("budget cap reached at %d calls" % CAP)
    counter[0] += 1
    body = json.dumps({"query": "what is %s" % term, "max_results": 5,
                       "include_answer": False}).encode()
    req = urllib.request.Request(
        "https://api.tavily.com/search", data=body,
        headers={"Content-Type": "application/json",
                 "Authorization": "Bearer %s" % key})
    try:
        d = json.loads(urllib.request.urlopen(req, timeout=25).read())
    except Exception as e:
        return None, str(e)
    scores = [float(r.get("score", 0.0)) for r in (d.get("results") or [])]
    return (max(scores) if scores else 0.0), None


def main():
    key = os.environ.get("TAVILY_API_KEY", "")
    if not key:
        print("TAVILY_API_KEY not set — aborting before any call.")
        return 2
    counter = [0]
    real_scores, junk_scores, errors = [], [], []
    for term in REAL:
        s, err = tavily_score(term, key, counter)
        if err:
            errors.append((term, err))
        else:
            real_scores.append((term, round(s, 3)))
    for term in JUNK:
        s, err = tavily_score(term, key, counter)
        if err:
            errors.append((term, err))
        else:
            junk_scores.append((term, round(s, 3)))

    rm = statistics.median(s for _t, s in real_scores) if real_scores else None
    jm = statistics.median(s for _t, s in junk_scores) if junk_scores else None
    print("REAL  (n=%d) median %.3f: %s" % (len(real_scores), rm, real_scores))
    print("JUNK  (n=%d) median %.3f: %s" % (len(junk_scores), jm, junk_scores))
    print("calls used: %d  cap %d  errors %d" % (counter[0], CAP, len(errors)))
    gate = (rm is not None and jm is not None and rm >= 0.65 and jm <= 0.50)
    print("REL-1 gate: %s" % ("HELD" if gate else "BROKEN"))
    if rm is not None and jm is not None and rm <= jm:
        print("REL-2: overlap/inversion — line would close")

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = HERE / "out" / ("rel-%s" % stamp)
    out.mkdir(parents=True, exist_ok=True)
    (out / "receipt.json").write_text(json.dumps({
        "real": real_scores, "junk": junk_scores,
        "medians": {"real": rm, "junk": jm},
        "calls": counter[0], "errors": errors,
        "REL1": bool(gate)}, indent=2), encoding="utf-8")
    print("receipt: %s" % (out / "receipt.json"))
    return 0


if __name__ == "__main__":
    sys.exit(main())

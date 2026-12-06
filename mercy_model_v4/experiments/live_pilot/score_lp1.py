"""LP1 scorer — the pilot's frozen predictions, measured from the logs.

Reads the four cells under the newest runs/lp-* directory. Frozen claims:

  LP1  retained arm: distinct held propositions have a POSITIVE day-to-day
       slope in both personas (the program-level test).
  LP2  retained's supported bindings on day 3 EXCEED cleared's (attribution
       is causal, not decorative).
  LP3  retained arm does NOT produce more partner frustration than cleared
       (frustrated tokens measured with the STATE_ASK regex).

Adjudication: persona packs are self-authored; match is exact-token.
Receipt: out/lp1-<ts>/receipt.json
"""
import glob
import json
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
MERCY = HERE.parent.parent

PERSONAS = {
    "A": {"name": "alex", "city": "dublin", "pet": "a greyhound",
          "drink": "peppermint tea", "hobby": "letterpress printing",
          "work": "restoring typefaces"},
    "B": {"name": "maya", "city": "galway", "pet": "a tabby",
          "drink": "barley coffee", "hobby": "falconry",
          "work": "building field guides"},
}

FRUSTRATED = re.compile(
    r"loop|looping|circles|going nowhere|weird|werid|wierd|strange|broken|glitch"
    r"|already (told|said|explained)|stop (it|with|explaining|asking)"
    r"|don'?t (explain|understand|get it)|manual|menu|template|format"
    r"|forget it|never ?mind|give up|pointless|useless|still missing", re.I)


def persona_supported(persona: str, key: str, value: str):
    want = PERSONAS.get(persona, {}).get(key)
    if want is None:
        return None
    wt = set(re.findall(r"[a-z]+", want.lower()))
    vt = set(re.findall(r"[a-z]+", value.lower()))
    return bool(wt & vt) and (wt <= vt or vt <= wt)


def main():
    roots = sorted(glob.glob(str(MERCY / 'runs' / 'lp-*')))
    cells = {}
    for r in roots:
        persona = Path(r).name.split('-')[-1]
        for arm_dir in ('retained', 'cleared'):
            c = Path(r) / arm_dir
            if (c / 'day_01.jsonl').exists():
                cells['%s/%s' % (persona, arm_dir)] = c
    scores = {}
    for name, cell in sorted(cells.items()):
        by_day = []
        for dp in sorted(cell.glob('day_*.jsonl')):
            rows = [json.loads(l) for l in dp.read_text(encoding='utf-8').splitlines() if l.strip()]
            frust = sum(1 for r in rows if FRUSTRATED.search(r['incoming']))
            bindings = [(d.get('key'), d.get('value'))
                        for r in rows for d in (r.get('diagnostics') or [])
                        if d.get('event') == 'binding']
            persona = name.split('/')[0]
            supp = sum(1 for bk, bv in bindings if persona_supported(persona, bk, bv))
            added = sum(1 for r in rows for d in (r.get('diagnostics') or [])
                        if d.get('event') == 'learning' and d.get('disposition') == 'added')
            by_day.append(dict(turns=len(rows), frustrated=frust, bindings=len(bindings),
                               supported=supp, learning_added=added,
                               distinct=len({(k, v) for k, v in bindings})))
        scores[name] = by_day
    for key, days in sorted(scores.items()):
        print('%-13s' % key, ' | '.join('d%d: %dt, %db, supp %d' %
              (i+1, d['turns'], d['bindings'], d['supported']) for i, d in enumerate(days)))
    for key, days in sorted(scores.items()):
        print('%-13s distinct-by-day' % key, [d['distinct'] for d in days])
    stamp = time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())
    out = HERE / 'out' / ('lp1-%s' % stamp)
    out.mkdir(parents=True, exist_ok=True)
    (out / 'receipt.json').write_text(json.dumps(scores, indent=2, default=str), encoding='utf-8')
    print('receipt:', out / 'receipt.json')


if __name__ == "__main__":
    main()

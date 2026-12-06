"""AUDIT of the G0 and G1 results, 2026-09-06.

Three challenges raised against the write-up, audited here rather than defended:

  A. "How does it shrink to 21 types?"  -> is 21 a count of CONTENT or of ACTS?
  B. Are the G1 licensing labels correct?
  C. If phatic responses are canned, how does a phatic channel help
     OPEN-ENDED CONTEXTUAL PROSE at all?

    py -3 experiments/generator/audit_g0_g1.py
"""

from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from mercy_v4.agent import Agent           # noqa: E402
from mercy_v4.subject import user          # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from availability import CORPUS, classify  # noqa: E402


# ===========================================================================
print("=" * 74)
print("AUDIT A — is '21' a count of content, or of acts?")
print("=" * 74)

# Drive one act (`answer`) with different store states and show the content
# differs every time while the ACT stays constant.
samples = []
for n_beliefs, extra in ((1, []), (2, ["my city is oslo"]),
                         (3, ["my city is oslo", "my job is research"])):
    a = Agent(speaker="roy")
    a.handle("my favorite color is blue")
    for e in extra:
        a.handle(e)
    r = a.handle("what is my favorite color?")
    samples.append((r.act, r.text))

print("one ACT ('answer'), three store states:")
for act, text in samples:
    print(f"  act={act!r:10} -> {text!r}")

a = Agent(speaker="roy")
a.handle("my favorite color is blue")
a.handle("actually my favorite color is green")
r1 = a.handle("what do you know about me?")
a.handle("my city is oslo")
a.handle("my job is research")
r2 = a.handle("what do you know about me?")
print()
print("one ACT ('self:known'), content scales with the store:")
print(f"  after 1 key : {r1.text!r}")
print(f"  after 3 keys: {r2.text!r}")

print()
print("VERDICT A: 21 counts ACT TYPES (speech-act templates), NOT distinct")
print("           things the system can say. Content within an act is")
print("           unbounded — any key, any value, any number of beliefs.")
print("           Calling 21 'the generator's output space' was WRONG.")


# ===========================================================================
print()
print("=" * 74)
print("AUDIT B — re-check the G1 licensing labels")
print("=" * 74)

# Corrections found by re-reading the code. v4 has NO representation of its own
# capabilities (perception.self_query covers only known/changed/unsure/
# conflicts/self), so questions about what it can do are NOT store-licensed.
CORRECTIONS = {
    "what can you do?":            (False, "capability",
                                    "no capability representation exists in v4"),
    "do you ever forget things?":  (False, "capability",
                                    "a question about the architecture, not store content"),
}
BORDERLINE = {
    "thanks, that helps": "valence branch replies from store state ('nothing changed'); "
                          "counted unlicensed, but it is arguably a null content report",
}

orig_lic = sum(1 for _c, _t, lic, _m in CORPUS if lic)
corrected = []
for cat, txt, lic, miss in CORPUS:
    if txt in CORRECTIONS:
        new_lic, new_miss, _why = CORRECTIONS[txt]
        corrected.append((cat, txt, new_lic, new_miss))
    else:
        corrected.append((cat, txt, lic, miss))

new_lic_n = sum(1 for _c, _t, lic, _m in corrected if lic)
n = len(CORPUS)

print("corrections applied:")
for txt, (lic, miss, why) in CORRECTIONS.items():
    print(f"  {txt!r}")
    print(f"      licensed True -> {lic}   reason: {why}")
print()
print("borderline calls left as-is (flagged, not changed):")
for txt, why in BORDERLINE.items():
    print(f"  {txt!r}\n      {why}")

rows = [(c, t, lic, m, classify(t, lic)) for c, t, lic, m in corrected]
v = Counter(r[4] for r in rows)
readable = v["LICENSED_AND_READ"] + v["READ_BUT_EMPTY"]

print()
print(f"  licensed        : {orig_lic}/{n} ({orig_lic/n:.1%})  ->  "
      f"{new_lic_n}/{n} ({new_lic_n/n:.1%})")
print(f"  usable today    : {v['LICENSED_AND_READ']}/{n} ({v['LICENSED_AND_READ']/n:.1%})")
print(f"  parse-blocked   : {v['PARSE_BLOCKED']}/{n} ({v['PARSE_BLOCKED']/n:.1%})")
print(f"  parser cost     : {(new_lic_n - v['LICENSED_AND_READ'])/n:.1%} of turns")

meta = [r for r in rows if r[0] == "meta"]
print()
print(f"  meta licensed   : {sum(1 for r in meta if r[2])}/5  (was 5/5 — OVERSTATED)")
print(f"  meta parsed     : {sum(1 for r in meta if r[4] in ('LICENSED_AND_READ','READ_BUT_EMPTY'))}/5")

print()
print("VERDICT B: 2 of 60 labels were wrong, both over-licensing `meta`.")
print("           Finding 3 ('meta is 5/5 licensed, 0/5 parsed') is CORRECTED")
print("           to 3/5 licensed, 0/5 parsed. It survives directionally but")
print("           was overstated.")


# ===========================================================================
print()
print("=" * 74)
print("AUDIT C — does a phatic channel help OPEN-ENDED CONTEXTUAL PROSE?")
print("=" * 74)
print("""
The write-up said a phatic channel 'closes 43% of the gap'. That conflated two
different metrics:

  RESPONSE COVERAGE  fraction of turns that get some appropriate response
                     instead of "I don't follow".
                     -> a greeting lexicon helps enormously.

  PROSE QUALITY      whether the response is contextual, varied, generated.
                     -> a greeting lexicon contributes NOTHING. Canned strings
                        are the opposite of open-ended prose.

G1 measured content AVAILABILITY, which is a PRECONDITION for generation, not a
substitute for it. Raising availability increases the number of turns where a
generator COULD say something faithful. It does not generate anything.

So the conclusion 'mostly, don't build a generator yet' OVERREACHED. What G0+G1
actually license is narrower:

  * generation cannot help on unlicensed turns  — there is nothing faithful to
    say, so a generator would have to confabulate;
  * generation's value is therefore confined to the LICENSED turns, where it
    changes quality, not coverage;
  * that set is currently 23.3% of the corpus and would be ~40% with a perfect
    parser. Small, but it is the set where prose quality is the ONLY remaining
    question.

And the sharpest version of the challenge stands: fixing the PARSER is input-side.
It raises what can be READ. It produces no output. Prose still requires a
generator, and nothing in G0 or G1 says otherwise.
""")

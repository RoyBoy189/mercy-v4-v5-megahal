"""PE-2 — round-trip self-supervision viability.

H: a parser trained ONLY on round-trip (template-generated) data generalizes to
   human phrasings meaningfully better than chance.

Trains a small model on the frozen-template corpus and evaluates on:
  (A) in-distribution  : same templates, UNSEEN value fillers
  (B) human-style      : phrasings in a different register (the real test)
against a rule/regex baseline (the anti-saturation gate).

Gate: real generalization to (B) beyond template surface forms.
Fails => the pure path is too weak; an LLM-distilled corpus is required.
"""

from __future__ import annotations

import sys
from pathlib import Path

import torch
import torch.nn as nn

sys.path.insert(0, str(Path(__file__).parent))
from pe2_data import (  # noqa: E402
    KEY_LIST, KEYS, STRENGTHS, generate_corpus, generate_human, generate_indist,
)

DIM, HID, BUCKETS = 64, 128, 4096
torch.manual_seed(0)


# ---------------------------------------------------------------------------
# featurization: hashed word unigrams + char trigrams
# ---------------------------------------------------------------------------
def tokens(text):
    return text.replace(",", " ,").replace("?", " ?").replace("-", " - ").split()


def feats(text):
    ws = tokens(text)
    out = [hash("w:" + w) % BUCKETS for w in ws]
    s = " " + text + " "
    out += [hash("c:" + s[i:i + 3]) % BUCKETS for i in range(len(s) - 2)]
    return out or [0]


def tok_feats(tok):
    out = [hash("w:" + tok) % BUCKETS]
    t = " " + tok + " "
    out += [hash("c:" + t[i:i + 3]) % BUCKETS for i in range(len(t) - 2)]
    return out


class Parser(nn.Module):
    def __init__(self):
        super().__init__()
        self.emb = nn.EmbeddingBag(BUCKETS, DIM, mode="mean")
        self.trunk = nn.Sequential(nn.Linear(DIM, HID), nn.GELU())
        self.strength = nn.Linear(HID, len(STRENGTHS))
        self.key = nn.Linear(HID, len(KEY_LIST))
        self.tok_emb = nn.EmbeddingBag(BUCKETS, DIM, mode="mean")
        self.value = nn.Sequential(nn.Linear(DIM + HID, HID), nn.GELU(), nn.Linear(HID, 1))

    def sentence(self, bags):
        return self.trunk(self.emb(bags[0], bags[1]))

    def forward(self, bags):
        h = self.sentence(bags)
        return self.strength(h), self.key(h)

    def value_scores(self, sent_vec, tok_bags):
        t = self.tok_emb(tok_bags[0], tok_bags[1])
        ctx = sent_vec.expand(t.shape[0], -1)
        return self.value(torch.cat([t, ctx], dim=1)).squeeze(1)


def make_bag(list_of_featlists):
    flat, offsets, cur = [], [], 0
    for f in list_of_featlists:
        offsets.append(cur)
        flat.extend(f)
        cur += len(f)
    return torch.tensor(flat, dtype=torch.long), torch.tensor(offsets, dtype=torch.long)


# ---------------------------------------------------------------------------
# rule baseline (anti-saturation gate)
# ---------------------------------------------------------------------------
WEAK_CUES = ["maybe", "think", "might", "possibly", "guess", "probably", "perhaps"]
CORR_CUES = ["actually", "no", "correction", "wrong", "change", "update", "not"]


def rule_predict(text):
    low = text.lower()
    ws = tokens(low)
    strength = "confirmed"
    if any(c in ws for c in CORR_CUES):
        strength = "correction"
    elif any(c in ws for c in WEAK_CUES):
        strength = "weak"
    key = None
    for k, nouns in KEYS.items():
        if any(n in low for n in nouns):
            key = k
            break
    value = None
    for anchor in (" is ", " to "):
        if anchor in low:
            tail = low.split(anchor)[-1].split()
            if tail:
                value = tail[-1].strip(".,?")
            break
    if value is None and ws:
        value = ws[-1].strip(".,?")
    return strength, key, value


# ---------------------------------------------------------------------------
def evaluate(model, rows, name):
    model.eval()
    s_ok = k_ok = v_ok = 0
    with torch.no_grad():
        for r in rows:
            bags = make_bag([feats(r["text"])])
            sl, kl = model(bags)
            if STRENGTHS[int(sl.argmax())] == r["strength"]:
                s_ok += 1
            if KEY_LIST[int(kl.argmax())] == r["key"]:
                k_ok += 1
            toks = tokens(r["text"].lower())
            tb = make_bag([tok_feats(t) for t in toks])
            sv = model.sentence(bags)
            scores = model.value_scores(sv, tb)
            pred = toks[int(scores.argmax())].strip(".,?")
            if pred == r["value"]:
                v_ok += 1
    n = len(rows)
    print(f"  {name:<26} strength {s_ok/n:>6.1%}   key {k_ok/n:>6.1%}   value {v_ok/n:>6.1%}   (n={n})")
    return s_ok / n, k_ok / n, v_ok / n


def evaluate_rules(rows, name):
    s_ok = k_ok = v_ok = 0
    for r in rows:
        s, k, v = rule_predict(r["text"])
        s_ok += s == r["strength"]
        k_ok += k == r["key"]
        v_ok += v == r["value"]
    n = len(rows)
    print(f"  {name:<26} strength {s_ok/n:>6.1%}   key {k_ok/n:>6.1%}   value {v_ok/n:>6.1%}   (n={n})")
    return s_ok / n, k_ok / n, v_ok / n


def main() -> int:
    train = generate_corpus()
    indist = generate_indist()
    human = generate_human()
    print(f"round-trip corpus: {len(train)} | in-dist held-out: {len(indist)} | human: {len(human)}\n")

    model = Parser()
    opt = torch.optim.Adam(model.parameters(), lr=3e-3)
    ce, bce = nn.CrossEntropyLoss(), nn.BCEWithLogitsLoss()

    for epoch in range(60):
        model.train()
        total = 0.0
        for i in range(0, len(train), 32):
            batch = train[i:i + 32]
            bags = make_bag([feats(r["text"]) for r in batch])
            sl, kl = model(bags)
            loss = ce(sl, torch.tensor([STRENGTHS.index(r["strength"]) for r in batch])) \
                 + ce(kl, torch.tensor([KEY_LIST.index(r["key"]) for r in batch]))
            for r in batch:  # value tagging
                toks = tokens(r["text"].lower())
                tb = make_bag([tok_feats(t) for t in toks])
                sv = model.sentence(make_bag([feats(r["text"])]))
                scores = model.value_scores(sv, tb)
                tgt = torch.tensor([1.0 if t.strip(".,?") == r["value"] else 0.0 for t in toks])
                loss = loss + bce(scores, tgt) * 0.5
            opt.zero_grad(); loss.backward(); opt.step()
            total += float(loss)
        if epoch % 20 == 19:
            print(f"  epoch {epoch+1:>3}  loss {total/len(train)*32:.3f}")

    print("\n=== TRAINED MODEL (trained only on round-trip template data) ===")
    tr = evaluate(model, train[:200], "train (sanity)")
    ind = evaluate(model, indist, "A: in-dist, unseen values")
    hum = evaluate(model, human, "B: HUMAN-style  <-- the test")

    print("\n=== RULE BASELINE (anti-saturation gate) ===")
    r_ind = evaluate_rules(indist, "A: in-dist, unseen values")
    r_hum = evaluate_rules(human, "B: HUMAN-style")

    print("\n=== VERDICT ===")
    chance = (1/len(STRENGTHS), 1/len(KEY_LIST))
    print(f"  chance: strength {chance[0]:.1%}, key {chance[1]:.1%}")
    print(f"  model human-style vs chance : strength {hum[0]:.1%} vs {chance[0]:.1%} | "
          f"key {hum[1]:.1%} vs {chance[1]:.1%}")
    print(f"  generalization gap (A -> B) : strength {ind[0]-hum[0]:+.1%}  "
          f"key {ind[1]-hum[1]:+.1%}  value {ind[2]-hum[2]:+.1%}")
    print(f"  model beats rules on human? : strength {hum[0]>r_hum[0]}  "
          f"key {hum[1]>r_hum[1]}  value {hum[2]>r_hum[2]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

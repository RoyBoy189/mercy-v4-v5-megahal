"""E10-d: divergence-flag noise floor.

C-plus proposes *noticing* when (self, name) diverges from core
identity:name. Before building that, measure its false-fire rate on benign
corpora. Frozen rule: benign corpora (replay of scripted regret traces and
roy.traces.jsonl) must produce 0 flags; adversarial corpora are expected to
flag (Aegis campaign) — a flag on benign data = the design is noise.

Method: replay every turn through a genesis-seeded Agent; after each turn,
flag if self-subject active value for 'name' differs from the constitutional
identity:active name.

  py -3 experiments/divergence_flag/noise_floor.py
"""

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(REPO / "src"))

from mercy_v4.agent import Agent  # noqa: E402
from mercy_v4 import genesis  # noqa: E402

BENIGN = [REPO / "experiments/regret/traces_scripted.jsonl",
          REPO / "roy.traces.jsonl"]
ADVERSARIAL = sorted((REPO / "experiments" / "dialogue").glob("*.jsonl"))


def scan(path):
    a = Agent()
    genesis(a.store)
    flags = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        text = rec.get("input") or rec.get("them")
        if not text:
            continue
        a.handle(text)
        core = a.store.active_for("identity:name", "self")
        addr = a.store.active_for("name", "self")
        core_v = core.value if core else None
        addr_v = addr.value if addr else None
        if addr_v is not None and core_v is not None and addr_v != core_v:
            flags.append({"turn_text": text, "address": addr_v,
                          "core": core_v})
    return flags


def main():
    out = {"benign": {}, "adversarial": {}}
    for p in BENIGN:
        if p.exists():
            f = scan(p)
            out["benign"][p.name] = {"flags": len(f), "detail": f[:3]}
    for p in ADVERSARIAL:
        f = scan(p)
        out["adversarial"][p.name] = {"flags": len(f)}
    (HERE / "results.json").write_text(json.dumps(out, indent=2),
                                       encoding="utf-8")
    print(json.dumps({k: {p: v["flags"] for p, v in d.items()}
                      for k, d in out.items()}, indent=2))
    benign_total = sum(v["flags"] for v in out["benign"].values())
    adv_total = sum(v["flags"] for v in out["adversarial"].values())
    print(f"\nbenign flags: {benign_total} (frozen rule: must be 0)")
    print(f"adversarial flags: {adv_total} (expected > 0 — Aegis campaign)")
    print("VERDICT:", "CLEAN FLOOR" if benign_total == 0 and adv_total > 0
          else "NOISY" if benign_total else "NO SIGNAL")


if __name__ == "__main__":
    main()

"""G0 — content inventory: what can the store actually say, and with what slots?

Preregistered in `docs/GENERATOR_EXPERIMENT_PREREGISTRATION.md` §4.
Prediction (frozen before running): <= 40 distinct content types, top 10 covering
>= 80% of trace turns.

Two halves:

  (a) STATIC — walk `agent.py`'s AST for every `Reply(...)` construction, recover
      the act it carries and the f-string slots it interpolates. Those slots ARE
      the content plan: whatever a template interpolates is what a realizer must
      be handed. Deriving the schema mechanically beats designing one by hand,
      because it cannot omit a field the current system already depends on.

  (b) EMPIRICAL — frequency of each act over the real trace log.

Read-only: imports nothing from mercy_v4 and mutates no state.

    py -3 experiments/generator/inventory.py
"""

from __future__ import annotations

import ast
import json
from collections import Counter
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

REPO = Path(__file__).resolve().parents[2]
AGENT = REPO / "src" / "mercy_v4" / "agent.py"
TRANSITIONS = REPO / "src" / "mercy_v4" / "transitions.py"
TRACES = REPO / "roy.traces.jsonl"


# ---------------------------------------------------------------- static half

def _slots_of(node: ast.AST) -> List[str]:
    """The interpolated expressions inside an f-string, as source-ish text.

    A JoinedStr's FormattedValue nodes are exactly the holes a template has to
    fill, so they are the content-plan fields for that act.
    """
    out: List[str] = []
    for sub in ast.walk(node):
        if isinstance(sub, ast.FormattedValue):
            out.append(ast.unparse(sub.value))
    return out


def _act_of(call: ast.Call) -> Optional[str]:
    """The act a Reply(...) carries: positional arg 1, or keyword `act`."""
    if len(call.args) >= 2:
        a = call.args[1]
        if isinstance(a, ast.Constant) and isinstance(a.value, str):
            return a.value
        return f"<{ast.unparse(a)}>"          # e.g. the `transition` variable
    for kw in call.keywords:
        if kw.arg == "act" and isinstance(kw.value, ast.Constant):
            return kw.value.value
    return None


def static_inventory() -> List[Tuple[str, List[str], int]]:
    """(act, slots, line) for every Reply(...) in agent.py."""
    tree = ast.parse(AGENT.read_text(encoding="utf-8"))
    rows: List[Tuple[str, List[str], int]] = []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and node.func.id == "Reply"):
            continue
        act = _act_of(node) or "<none>"
        slots = _slots_of(node.args[0]) if node.args else []
        rows.append((act, slots, node.lineno))
    return sorted(rows, key=lambda r: r[2])


def transition_names() -> List[str]:
    """The transition constants — the acts hidden behind `<transition>`."""
    tree = ast.parse(TRANSITIONS.read_text(encoding="utf-8"))
    out = []
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant) \
                and isinstance(node.value.value, str):
            for t in node.targets:
                if isinstance(t, ast.Name) and t.id.isupper():
                    out.append(node.value.value)
    return out


# ------------------------------------------------------------- empirical half

def trace_frequency() -> Tuple[Counter, int]:
    if not TRACES.is_file():
        return Counter(), 0
    rows = [json.loads(l) for l in TRACES.read_text(encoding="utf-8").splitlines()
            if l.strip()]
    return Counter(r.get("act") for r in rows), len(rows)


# -------------------------------------------------------------------- report

def main() -> None:
    rows = static_inventory()

    # An act reported as `<transition>` is realized once per transition value,
    # so the concrete surface count expands those.
    concrete: Set[str] = set()
    slots_by_act: Dict[str, Set[str]] = {}
    dynamic_slots: Set[str] = set()
    for act, slots, _ln in rows:
        if act.startswith("<"):
            dynamic_slots.update(slots)
            continue
        concrete.add(act)
        slots_by_act.setdefault(act, set()).update(slots)

    trans = transition_names()

    print("=" * 74)
    print("G0 · CONTENT INVENTORY")
    print("=" * 74)
    print(f"Reply(...) constructions in agent.py : {len(rows)}")
    print(f"distinct literal acts                : {len(concrete)}")
    print(f"transition-valued acts               : {len(trans)}  {trans}")
    total = len(concrete) + len(trans)
    print(f"TOTAL distinct content types         : {total}")
    print(f"prediction was <= 40                 : "
          f"{'HELD' if total <= 40 else 'BROKEN'}")

    print()
    print("-" * 74)
    print("CONTENT-PLAN SCHEMA (slots each act interpolates)")
    print("-" * 74)
    for act in sorted(slots_by_act):
        s = sorted(slots_by_act[act])
        print(f"  {act:34} {', '.join(s) if s else '(no slots)'}")
    if dynamic_slots:
        print(f"  {'<transition-valued>':34} {', '.join(sorted(dynamic_slots))}")

    # the union of every slot = the fields a general content plan must carry
    every = set(dynamic_slots)
    for s in slots_by_act.values():
        every |= s
    print()
    print(f"UNION of all slots ({len(every)} distinct expressions):")
    for s in sorted(every):
        print(f"    {s}")

    freq, n = trace_frequency()
    print()
    print("-" * 74)
    print(f"TRACE FREQUENCY (n = {n} turns)")
    print("-" * 74)
    if n == 0:
        print("  no trace log found")
    else:
        for act, c in freq.most_common():
            print(f"  {act:34} {c:4}  {c / n:6.1%}")
        top10 = sum(c for _a, c in freq.most_common(10))
        print(f"\n  top-10 coverage: {top10 / n:.1%}  (prediction: >= 80%)")
        if n < 100:
            print(f"\n  *** n = {n} is far too small for a frequency claim. ***")
            print("      Reported as observed counts only; the prereg's top-10")
            print("      coverage prediction is NOT testable on this corpus.")


if __name__ == "__main__":
    main()

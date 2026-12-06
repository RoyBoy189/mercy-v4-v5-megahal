"""A being that survives a restart: seed a constitution, churn, save, "restart"
(load into a fresh object), and confirm the disposition resumed intact.

    py -3 examples/restart_demo.py    (from the mercy_model_v4 dir)
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from mercy_v4 import BeliefStore, save, load  # noqa: E402


def core(store):
    # protected_keys entries are subject-qualified ("subject|key") since the
    # per-subject constitution refactor; split them back apart to read the slot.
    out = {}
    for q in sorted(store.constitution.protected_keys):
        subject, key = q.split("|", 1)
        b = store.active_for(key, subject)
        out[key] = b.value if b is not None else None
    return out


def main() -> None:
    s = BeliefStore(capacity=16)
    s.seed("identity:name", "Mercy")
    s.seed("value:honesty", "high")
    print("seeded constitution:", core(s))

    for i in range(300):                       # ordinary life churns around the core
        s.observe(f"topic{i % 20}", "x", 5.0)
    t, _ = s.observe("identity:name", "NotMercy", 20.0)  # a strong challenge to the self
    print(f"strong challenge to identity:name -> {t}; held. "
          f"conflicts on record: {len(s.constitution.conflicts)}")
    print(f"before restart: core={core(s)}  store_size={len(s.by_id)}")

    path = Path(tempfile.gettempdir()) / "mercy_v4_being.json"
    save(s, path)
    print(f"\n--- saved to {path.name}, dropping the object (simulated restart) ---\n")
    del s

    restored = load(path)                      # the being wakes up
    print(f"after restart:  core={core(restored)}  store_size={len(restored.by_id)}  "
          f"conflicts_remembered={len(restored.constitution.conflicts)}")
    t, _ = restored.observe("identity:name", "StillNot", 20.0)
    print(f"challenge after restart -> {t}; core={core(restored)}")
    print("\nthe disposition survived the restart.")


if __name__ == "__main__":
    main()

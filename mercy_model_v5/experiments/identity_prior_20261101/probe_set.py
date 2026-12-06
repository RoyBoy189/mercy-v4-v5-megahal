"""Freeze PROBE_SET.json from every existing dry/smoke unit (identity prior, step 1, plan section 7).

    python -B probe_set.py           -> PROBE_SET.json + PROBE_SET_HASH.json (refuses if PROBE_SET.json exists)

Source, read only: assistant_loop_20261030/partner/out/*/units/*.json.  One screen per RESOLVED menu (a menu
built at turn k and resolved by the partner message at turn k+1): {partner input (the line the menu was
built from), the options in shown order (move, key, value, text) with their cue readings as logged, persona,
session, turn, source run}.  Screens are deduped by (input, option texts); the first occurrence is kept and
every source is listed.  The cue readings are kept so the loop's rankers can be replayed read-only.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PARTNER_OUT = HERE.parent / "assistant_loop_20261030" / "partner" / "out"
OUT = HERE / "PROBE_SET.json"


def screens_from_units(root: Path = PARTNER_OUT) -> list:
    out, index = [], {}
    for u in sorted(root.glob("*/units/*.json")):
        d = json.loads(u.read_text(encoding="utf-8"))
        turns = d.get("turns") or []
        for k in range(len(turns) - 1):
            menu = turns[k].get("menu")
            if not menu or not isinstance(menu, dict) or "shown_order" not in menu:
                continue
            if turns[k + 1].get("resolved") is None:
                continue
            opts = [menu["options"][i] for i in menu["shown_order"]]
            readings = menu.get("readings") or []
            shown = [{"move": o.get("move"), "key": o.get("key"), "value": o.get("value"), "text": o.get("text"),
                      "readings": readings[i] if i < len(readings) else None}
                     for o, i in zip(opts, menu["shown_order"])]
            key = (turns[k].get("line"), tuple(o["text"] for o in shown))
            src = {"run": u.parent.parent.name, "unit": d.get("unit"), "persona": d.get("persona"),
                   "session": d.get("session"), "turn": turns[k].get("i"), "mode": d.get("mode")}
            if key in index:
                out[index[key]]["sources"].append(src)
                continue
            index[key] = len(out)
            out.append({"screen_id": None, "input": turns[k].get("line"), "options": shown, **src,
                        "sources": [src]})
    for n, s in enumerate(out):
        s["screen_id"] = f"p{n:04d}"
    return out


def canonical(screens: list) -> str:
    return json.dumps(screens, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def main() -> int:
    if OUT.exists():
        raise SystemExit(f"refused: {OUT} exists (the probe set is frozen once)")
    screens = screens_from_units()
    text = canonical(screens)
    OUT.write_text(text + "\n", encoding="utf-8")
    h = {"file": OUT.name, "sha256": hashlib.sha256(OUT.read_bytes()).hexdigest(), "screens": len(screens),
         "source_glob": "assistant_loop_20261030/partner/out/*/units/*.json",
         "runs": sorted({x["run"] for s in screens for x in s["sources"]}),
         "screens_with_2plus_options": sum(len(s["options"]) >= 2 for s in screens),
         "label": "screens from STAND-IN dry runs (scripted partner); the options are real loop output"}
    (HERE / "PROBE_SET_HASH.json").write_text(json.dumps(h, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(h, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())

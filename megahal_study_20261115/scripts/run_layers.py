"""Run layers 0-3, write results/LAYERS_0_3.json, exit non-zero on failure."""
from __future__ import annotations

import hashlib
import json
import platform
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from megahal.layers import all_layers  # noqa: E402

FILES = [
    "PREREG_CORE_20261115.md",
    "fixtures/MANIFEST.json",
    "megahal/__init__.py",
    "megahal/segment.py",
    "megahal/model.py",
    "megahal/keywords.py",
    "megahal/generate.py",
    "megahal/score.py",
    "megahal/layers.py",
]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    result = all_layers()
    payload = {
        "run": datetime.now(timezone.utc).isoformat(),
        "python": platform.python_version(),
        "platform": platform.platform(),
        "files": {name: sha256(ROOT / name) for name in FILES},
        "result": result,
    }
    out = ROOT / "results" / "LAYERS_0_3.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    out.write_text(text, encoding="utf-8")
    stamp = payload["run"].replace(":", "").replace("-", "").split(".")[0]
    (out.parent / f"LAYERS_0_3_{stamp}.json").write_text(text, encoding="utf-8")

    print(f"{'layer':28} {'pass':6} key numbers")
    for name, layer in result["layers"].items():
        if name == "layer0_segmentation":
            detail = f"{layer['cases']} cases, {layer['personality_lines']} lines"
        elif name == "layer1_probabilities":
            detail = f"P(b|a,space)={layer['p_b_given_a_space']:.6f} floor={layer['floor']:.6f}"
        elif name == "layer2_attestation":
            detail = (
                f"unattested={layer['unattested_pairs']} "
                f"3gram={layer['trigram_attestation_rate']:.4f} "
                f"4gram={layer['fourgram_attestation_rate']:.4f} "
                f"5gram={layer['fivegram_attestation_rate']:.4f}"
            )
        else:
            detail = (
                f"empty={layer['empty']} identical={layer['identical_to_input']} "
                f"truncated={layer['truncated']} ({layer['truncated_rate']:.3%})"
            )
        print(f"{name:28} {str(layer['pass']):6} {detail}")
    print(f"\nOVERALL {'PASS' if result['pass'] else 'FAIL'} -> {out}")
    return 0 if result["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

"""Score separate diagnostics designed after reading the initial replay."""
import argparse
import json
from pathlib import Path

from run_context_test import MANIFEST, ROOT, digest, freeze, load, run, save, summarize


FIXTURES = ROOT / "CONTEXT_PROBES_20261118.json"
LOCK = ROOT / "CONTEXT_PROBE_FREEZE_20261118.json"
INITIAL = ROOT / "CONTEXT_RESULTS_20261118.json"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--freeze", action="store_true")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if load(ROOT / MANIFEST) != freeze():
        raise ValueError("The primary runtime, scorer, or fixtures changed.")
    manifest = {name.name: digest(name) for name in (Path(__file__), FIXTURES, INITIAL)}
    if args.freeze:
        save(LOCK, manifest)
        return
    if args.out is None or args.out.exists():
        parser.error("Supply a new --out path.")
    if manifest != load(LOCK):
        raise ValueError("The probe, or its first-pass reference, changed.")
    result = run(load(FIXTURES)["pairs"])
    summary = summarize(result)
    save(args.out, {"manifest": manifest, "summary": summary, "pairs": result})
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()

"""Command-line entry points for independently gated perception v5."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .gates import run_v5_heldout_gate, run_v5_preflight
from .gates_v6 import run_v6_heldout_gate, run_v6_preflight


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    preflight = commands.add_parser("perception-v5-preflight")
    preflight.add_argument("--out", type=Path, required=True)
    preflight.add_argument("--authorize-cloud", action="store_true")
    preflight.add_argument("--authorize-max-requests", type=int, required=True)

    gate = commands.add_parser("perception-v5-gate")
    gate.add_argument("--corpus-dir", type=Path, required=True)
    gate.add_argument("--out", type=Path, required=True)
    gate.add_argument("--preflight-artifact", type=Path, required=True)
    gate.add_argument("--authorize-cloud", action="store_true")
    gate.add_argument("--authorize-max-requests", type=int, required=True)

    preflight_v6 = commands.add_parser("perception-v6-preflight")
    preflight_v6.add_argument("--out", type=Path, required=True)
    preflight_v6.add_argument("--authorize-cloud", action="store_true")
    preflight_v6.add_argument("--authorize-max-requests", type=int, required=True)

    gate_v6 = commands.add_parser("perception-v6-gate")
    gate_v6.add_argument("--corpus-dir", type=Path, required=True)
    gate_v6.add_argument("--out", type=Path, required=True)
    gate_v6.add_argument("--preflight-artifact", type=Path, required=True)
    gate_v6.add_argument("--authorize-cloud", action="store_true")
    gate_v6.add_argument("--authorize-max-requests", type=int, required=True)

    args = parser.parse_args()
    if args.command == "perception-v5-preflight":
        result = run_v5_preflight(
            args.out,
            authorized=args.authorize_cloud,
            authorized_max_requests=args.authorize_max_requests,
        )
    elif args.command == "perception-v5-gate":
        result = run_v5_heldout_gate(
            args.corpus_dir,
            args.out,
            args.preflight_artifact,
            authorized=args.authorize_cloud,
            authorized_max_requests=args.authorize_max_requests,
        )
    elif args.command == "perception-v6-preflight":
        result = run_v6_preflight(
            args.out,
            authorized=args.authorize_cloud,
            authorized_max_requests=args.authorize_max_requests,
        )
    else:
        result = run_v6_heldout_gate(
            args.corpus_dir,
            args.out,
            args.preflight_artifact,
            authorized=args.authorize_cloud,
            authorized_max_requests=args.authorize_max_requests,
        )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""CLI for local corpus verification and separately authorized association gates."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .corpus import build_corpus, verify_frozen_corpus
from .gates import run_preflight, run_study


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    verify = commands.add_parser("verify-corpus")
    verify.add_argument("--corpus-dir", type=Path, default=Path("experiments/stable_identity/corpus"))
    build = commands.add_parser("build-corpus")
    build.add_argument("--repo", type=Path, default=Path("."))
    build.add_argument("--external-sgd", type=Path, required=True)
    build.add_argument("--out", type=Path, required=True)
    preflight = commands.add_parser("preflight")
    preflight.add_argument("--out", type=Path, required=True)
    preflight.add_argument("--v6-closure", type=Path, required=True)
    preflight.add_argument("--authorize-cloud", action="store_true")
    preflight.add_argument("--authorize-max-requests", type=int, required=True)
    study = commands.add_parser("study")
    study.add_argument("--corpus-dir", type=Path, default=Path("experiments/stable_identity/corpus"))
    study.add_argument("--out", type=Path, required=True)
    study.add_argument("--v6-closure", type=Path, required=True)
    study.add_argument("--preflight-artifact", type=Path, required=True)
    study.add_argument("--authorize-cloud", action="store_true")
    study.add_argument("--authorize-max-requests", type=int, required=True)
    args = parser.parse_args()
    if args.command == "verify-corpus":
        result = verify_frozen_corpus(args.corpus_dir)
    elif args.command == "build-corpus":
        result = build_corpus(args.repo, args.external_sgd, args.out)
    elif args.command == "preflight":
        result = run_preflight(
            args.out,
            args.v6_closure,
            authorized=args.authorize_cloud,
            authorized_max_requests=args.authorize_max_requests,
        )
    else:
        result = run_study(
            args.corpus_dir,
            args.out,
            args.v6_closure,
            args.preflight_artifact,
            authorized=args.authorize_cloud,
            authorized_max_requests=args.authorize_max_requests,
        )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

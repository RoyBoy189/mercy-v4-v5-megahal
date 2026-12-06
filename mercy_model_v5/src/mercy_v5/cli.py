"""Explicit local entry points for the no-facts runtime."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from .events import EventLog
from .pool_pin import PAIR_FIT_SHA256, POOL_SHA256, VECTORS_SHA256, pair_fit_path, pool_path, vectors_path
from .retrieval import WitnessedPoolSource
from .runtime import NoFactsRuntime


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def _source(path: Path, expected_hash: str, vectors: Path | None = None,
            vectors_hash: str | None = None, pair_fit: Path | None = None,
            pair_fit_hash: str | None = None) -> WitnessedPoolSource:
    actual = _sha256(path)
    if actual != expected_hash.lower():
        raise SystemExit(f"pool hash mismatch: {actual} != {expected_hash.lower()}")
    dense = encoder = fit = None
    if vectors is not None:
        from .encoder import MiniLM
        from .pool_vectors import load

        try:
            dense = load(vectors, vectors_hash)
        except (FileNotFoundError, ValueError) as error:
            raise SystemExit(f"{error}; pass --no-dense to run without the meaning match") from error
        encoder = MiniLM()
    if pair_fit is not None:
        from .pair_fit import load as load_fit

        try:
            fit = load_fit(pair_fit, pair_fit_hash)
        except (FileNotFoundError, ValueError) as error:
            raise SystemExit(f"{error}; pass --no-pair-fit to run without the receipt") from error
    return WitnessedPoolSource.from_jsonl(path, dense=dense, encoder=encoder, pair_fit=fit)


def respond(args: argparse.Namespace) -> None:
    pool = args.pool if args.pool is not None else pool_path()
    expected = args.pool_sha256 if args.pool_sha256 is not None else POOL_SHA256
    pinned = expected.lower() == POOL_SHA256
    use_dense = pinned and not getattr(args, "no_dense", False)
    use_fit = pinned and PAIR_FIT_SHA256 is not None and not getattr(args, "no_pair_fit", False)
    source = _source(pool, expected, vectors_path() if use_dense else None, VECTORS_SHA256,
                     pair_fit_path() if use_fit else None, PAIR_FIT_SHA256)
    with NoFactsRuntime(EventLog(args.events), source, checkpoint_path=args.checkpoints) as runtime:
        reply = runtime.respond(
            session=args.session,
            turn=args.turn,
            partner_text=args.text,
            previous_partner=args.previous_partner,
            previous_mercy=args.previous_mercy,
            partner=getattr(args, "partner", ""),
        )
        runtime.idle_tick()
    print(
        json.dumps(
            {
                "text": reply.text,
                "candidate_id": reply.receipt.selected.candidate_id,
                "move_identity": reply.receipt.selected.move_identity,
                "provenance": reply.receipt.selected.provenance,
                "winning_margin": reply.receipt.winning_margin,
                "partner_event_id": reply.partner_event_id,
                "mercy_event_id": reply.mercy_event_id,
                "partner": getattr(args, "partner", ""),
                "chooser_version": reply.receipt.chooser_version,
                "retrieval_version": source.version,
                **({"pair_fit": reply.receipt.selected.metadata["pair_fit"]}
                   if "pair_fit" in reply.receipt.selected.metadata else {}),
                "pool_pinned": pinned,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


def main() -> None:
    parser = argparse.ArgumentParser(prog="mercy-v5")
    sub = parser.add_subparsers(dest="command", required=True)
    command = sub.add_parser("respond", help="choose one witnessed reply and persist its trace")
    command.add_argument("--pool", type=Path, default=None,
                         help="defaults to the pinned v5 pool (mercy_v5.pool_pin)")
    command.add_argument("--pool-sha256", default=None,
                         help="defaults to the pinned v5 pool hash")
    command.add_argument("--events", required=True, type=Path)
    command.add_argument("--checkpoints", type=Path)
    command.add_argument("--session", required=True)
    command.add_argument("--turn", required=True, type=int)
    command.add_argument("--text", required=True)
    command.add_argument("--previous-partner", default="")
    command.add_argument("--previous-mercy", default="")
    command.add_argument("--no-dense", action="store_true",
                         help="skip the MiniLM meaning match (reported as retrieval_version)")
    command.add_argument("--no-pair-fit", action="store_true",
                         help="skip the PAIR-FIT-1 receipt (it never changes the reply)")
    command.add_argument("--partner", default="",
                         help="explicit partner identity; repetition then spans that partner's sessions")
    command.set_defaults(function=respond)
    args = parser.parse_args()
    args.function(args)


if __name__ == "__main__":
    main()

"""Explicit CLI: prepare/check, offline dry-run, live pilot, or judge-free report."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.dont_write_bytecode = True

from analyze import export_reports
from core import FakeEncoder, FrozenEncoder, Journal, RunLock, canonical
from pilot import check_manifest, freeze, initialize, run
from provider import Caller, FakeTransport, HTTPTransport, Suspended


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("prepare", "check", "dry-run", "run", "report", "verify"))
    parser.add_argument("--out", type=Path)
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    if args.command in ("prepare", "dry-run", "run"):
        from retired import MESSAGE
        parser.error(MESSAGE)
    if args.command in ("prepare", "check"):
        result = freeze() if args.command == "prepare" else check_manifest()
        print(canonical({"version": result["version"], "scope": result["scope"], "attempt_cap": result["attempt_cap"]}))
        return 0
    if args.out is None:
        parser.error("--out is required")
    if args.command in ("report", "verify"):
        check_manifest()
        result = export_reports(args.out)
        print(canonical({"decision": result["decision"], "pilot": result["pilot"], "requests": result["requests"]}))
        return 0
    if args.command == "run" and not args.live:
        parser.error("live pilot requires the explicit --live switch")
    if args.command == "dry-run" and args.live:
        parser.error("dry-run never accepts --live")
    manifest = check_manifest()
    with RunLock(args.out):
        journal = Journal(args.out)
        live = args.command == "run"
        initialize(journal, "live" if live else "synthetic_test", manifest)
        encoder = FrozenEncoder() if live else FakeEncoder()
        caller = Caller(journal, HTTPTransport() if live else FakeTransport(), sleep=__import__("time").sleep if live else lambda _: None)
        status = 0
        try:
            run(journal, caller, encoder, live=live)
            if journal.get("smoke_failed"):
                status = 3
        except Suspended as error:
            print("SUSPENDED: " + str(error), flush=True)
            status = 2
        finally:
            check = encoder.verify_unchanged()
            key = "encoder_check:" + str(len(journal.of_kind("encoder_check")))
            journal.append(key, "encoder_check", check)
            result = export_reports(args.out)
            print(canonical({"decision": result["decision"], "pilot": result["pilot"],
                             "attempts": caller.used(), "run_complete": result["run_complete"]}), flush=True)
        return status


if __name__ == "__main__":
    raise SystemExit(main())

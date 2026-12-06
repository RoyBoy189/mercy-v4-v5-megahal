"""Command line entry point; every stage starts by asserting frozen hashes."""
from __future__ import annotations

import argparse
import json
from collections.abc import Callable
from typing import Any

from . import runner
from .sources import verify_design


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("build", "verify", "k0", "k1", "k3", "score"))
    args = parser.parse_args(argv)
    verified = verify_design()
    stages: dict[str, Callable[[], dict[str, Any]]] = {
        "build": runner.build,
        "verify": lambda: verified,
        "k0": runner.k0,
        "k1": runner.k1,
        "k3": runner.k3,
        "score": runner.score,
    }
    result = stages[args.stage]()
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

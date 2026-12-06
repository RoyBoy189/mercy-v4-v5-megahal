"""The oracle loader and adapters (BUILD_SPEC S20.4; PREREG P3.2, P4.7, P8.5). Test code.

It lives under tests/, never under oracles/ (that folder is closed at the stage-1 freeze),
and it is not a module of the package.

    o = load()
    o.ref          the namespace of oracles/ref2.py after execution (REF)
    o.core         oracles/v3check_rederive3/core.py (CHK)
    o.walks        oracles/v3check_rederive3/walks.py (CHK seed_weights only)
    o.ref_output_ok   whether REF's captured output equals oracles/ref2_output.txt

What load() does, in this order:
  1. reads the four executed oracle files and checks each sha256 against
     oracles/ORACLE_MANIFEST.json; a file that does not match, or is not listed there with
     the role "executed", raises InputHashError and nothing is executed (P4.7.6);
  2. executes ref2.py with its printed output captured, and compares the output with
     ref2_output.txt after CRLF is turned into LF (P4.7.2). A difference does not raise:
     it is recorded in `ref_output_ok`, and every check that uses REF must then fail with
     the reason "oracle output differs";
  3. executes core.py;
  4. executes walks.py with sys.modules["core"] set to that core module only while
     walks.py runs (P4.7.3).

The oracles are fed word tuples, never raw text (P4.7.1). REF's sentinels are <s> and
</s>; to_ref and from_ref map them to and from <START> and <END> (P4.7.2).
"""

import contextlib
import io
import json
import sys
import types

from parta import errors
from parta import paths
from parta import symbols

ROOT = paths.HERE  # tests point this at a copy to show that a changed file is refused
MANIFEST = "oracles/ORACLE_MANIFEST.json"
REF_FILE = "oracles/ref2.py"
REF_OUTPUT_FILE = "oracles/ref2_output.txt"
CORE_FILE = "oracles/v3check_rederive3/core.py"
WALKS_FILE = "oracles/v3check_rederive3/walks.py"
EXECUTED = (REF_FILE, REF_OUTPUT_FILE, CORE_FILE, WALKS_FILE)
OUTPUT_DIFFERS = "oracle output differs"  # the reason of P4.7.2

_CACHE = {}
_MISSING = object()


def read_verified():
    """{relative path: raw bytes} of the four executed oracle files, each checked against
    the manifest. Raises InputHashError before anything is executed."""
    manifest = json.loads((ROOT / MANIFEST).read_bytes().decode("utf-8"))
    rows = {row["file"]: row for row in manifest["files"]}
    blobs = {}
    for rel in EXECUTED:
        row = rows.get(rel)
        if row is None or row.get("role") != "executed":
            raise errors.InputHashError(
                "%s is not listed as an executed oracle in %s" % (rel, MANIFEST))
        data = (ROOT / rel).read_bytes()
        errors.require_sha256(rel, data, row["sha256"])
        blobs[rel] = data
    return blobs


def _run(rel, data, name):
    module = types.ModuleType(name)
    module.__file__ = str(ROOT / rel)
    exec(compile(data, rel, "exec", dont_inherit=True), module.__dict__)
    return module


class Oracles:
    """The executed oracles and their adapters (P4.7)."""

    def __init__(self, blobs):
        self.files = [{"file": rel, "sha256": errors.sha256_hex(blobs[rel]),
                       "bytes": len(blobs[rel])} for rel in EXECUTED]
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):  # ref2.py prints at module level
            self.ref = _run(REF_FILE, blobs[REF_FILE], "parta_oracle_ref2")
        self.ref_output = buf.getvalue()
        self.ref_saved_output = blobs[REF_OUTPUT_FILE].decode("utf-8").replace("\r\n", "\n")
        self.ref_output_ok = self.ref_output == self.ref_saved_output

        self.core = _run(CORE_FILE, blobs[CORE_FILE], "parta_oracle_chk_core")
        saved = sys.modules.get("core", _MISSING)
        sys.modules["core"] = self.core  # walks.py does `from core import *`
        try:
            self.walks = _run(WALKS_FILE, blobs[WALKS_FILE], "parta_oracle_chk_walks")
        finally:
            if saved is _MISSING:
                del sys.modules["core"]
            else:
                sys.modules["core"] = saved
        if (self.core.START, self.core.END) != (symbols.START, symbols.END):
            raise ValueError("core.py does not use the sentinels <START> and <END>")

    # ---- the sentinel map (P4.7.2)
    def to_ref(self, sym):
        """A package symbol as REF writes it."""
        if sym == symbols.START:
            return self.ref.START
        if sym == symbols.END:
            return self.ref.END
        return sym

    def from_ref(self, sym):
        """A REF symbol as the package writes it."""
        if sym == self.ref.START:
            return symbols.START
        if sym == self.ref.END:
            return symbols.END
        return sym

    # ---- REF on any corpus: its Tab class (P4.7.5)
    def ref_tab(self, lines, backward=False):
        """A REF Tab that has learned `lines`, an iterable of (line id, word tuple)."""
        tab = self.ref.Tab(backward)
        for lid, words in lines:
            tab.learn(list(words), lid)  # ref2 needs a list
        return tab

    def ref_P(self, tab, w, ctx):
        """REF Tab.P of package symbol `w` after the package symbols `ctx`."""
        return tab.P(self.to_ref(w), [self.to_ref(s) for s in ctx])

    def ref_G(self, tab, ctx, tau):
        """REF Tab.G after the package symbols `ctx`, keyed by package symbols; or None."""
        g = tab.G([self.to_ref(s) for s in ctx], tau)
        if g is None:
            return None
        return {self.from_ref(w): p for w, p in g.items()}

    # ---- CHK
    def chk_tables(self, lines, cls):
        """CHK ClassTables of `lines`, an iterable of (line id, word tuple)."""
        return self.core.ClassTables([(lid, list(words)) for lid, words in lines], cls)

    def chk_exact_prob(self, reply, voice, tau, seed=None):
        """CHK exact_prob with an empty heard table and beta = 0 (P4.7.4)."""
        heard = self.core.ClassTables([], "partner:human")
        return self.core.exact_prob(list(reply), voice, heard, tau, 0, seed)


def load():
    """The verified, executed oracles. One load per process for each root."""
    key = str(ROOT)
    if key not in _CACHE:
        _CACHE[key] = Oracles(read_verified())
    return _CACHE[key]

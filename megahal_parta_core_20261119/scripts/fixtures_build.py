"""Step 0b: build FIXTURES.json, the literal expected values the checks C0 to C10 need.

Run (pinned interpreter, from the folder root):

    C:/Users/roypo/miniconda3/envs/mercy311new/python.exe -I -B -X utf8 scripts/fixtures_build.py
    ... scripts/fixtures_build.py --out <other path>      (second run, for the byte comparison)

--out must name a new file: an existing file is never overwritten. Keep it under the folder
or the local data folder, or in a scratch folder that is no part of the record. Once
FROZEN_SPEC.json exists, FIXTURES.json in the folder root is not rebuilt, with or without
--out.

What this script does, in order:

1. Checks the four executed oracle files against oracles/ORACLE_MANIFEST.json (sha256 and
   byte count). It then executes exactly the bytes it checked. A mismatch stops the run.
2. Executes oracles/ref2.py with its output captured and compares that output with
   oracles/ref2_output.txt (line ends normalised). A difference stops the run.
3. Loads oracles/v3check_rederive3/core.py, and walks.py with sys.modules["core"] set
   only while walks.py loads (triage T18).
4. Computes every fixture value. Oracles are fed word tuples only, never raw text (T18).
5. Writes one JSON file in a canonical form: sorted keys, LF line ends, ASCII only.
   It writes no other file.

Where a value comes from (triage T10). Every item carries a "source" entry:

- an executed oracle function or a printed oracle line (tags are explained in the output
  under meta.source_tags);
- "adapt:<name>": the oracle uses a different convention from BUILD_SPEC.md, so the value
  is computed from oracle outputs by a short rule written in this file. Both the oracle
  value and the adapted value are recorded. The rules are listed under meta.adaptations;
- "hand": no oracle can produce the value. The item carries a derivation in words and
  arithmetic. Where this file also computes the value with a few lines written from the
  spec text, the item says so.

Exact arithmetic. The oracles divide Python integers, which gives floats. To get exact
fractions out of the oracle's own code, this script runs the oracle function G on a second
copy of the oracle's tables in which every count is wrapped as fractions.Fraction. The
counts keep their values; only the number type changes. The plain run is executed too and
the two are compared.

The numbers of BUILD_SPEC.md S21. The group build_spec_s21_comparison holds a hand copy of
every number printed in S21 and compares it with the value computed here. The copy is tied
to one version of BUILD_SPEC.md by its sha256 (S21_COPIED_FROM below). If the file on disk
has another sha256 the script stops: read S21 again, correct the copy, then change the pin.

Cross-checks. Every assertion made while building is counted under cross_checks. A check
whose name ends with "[true by construction]" cannot fail and is no evidence (triage T14);
those are counted apart.

This file and FIXTURES.json are stage-1 files. They are drafts until FROZEN_SPEC.json
exists and frozen after that.
"""
from __future__ import annotations

import argparse
import collections  # noqa: F401  not used here; see the note below
import contextlib
import hashlib
import io
import itertools
import json
import math
import random  # noqa: F401  not used here; see the note below
import re  # noqa: F401  not used here; see the note below
import sys
import time  # noqa: F401  not used here; see the note below
import types
import unicodedata
from fractions import Fraction
from pathlib import Path

# Standard-library imports first, so that nothing in the folder root can shadow them
# (BUILD_SPEC S20.8). collections, random, re and time are imported here because the executed
# oracles import them: a module that is already loaded cannot be shadowed by a file in the
# folder root when an oracle imports it.
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:  # [T21] -I leaves the script's folder off sys.path
    sys.path.insert(0, str(ROOT))

# sha256 of BUILD_SPEC.md when the "printed" column of group_spec_comparison() was last read
# against S21 (2026-11-19, after the third round of step-0b corrections; S21 itself was
# byte for byte unchanged by the second and the third round).
S21_COPIED_FROM = "0036800165ee60dc829ef585b9e150f535239529ce1d92c4eca86b696c256f65"

START, END = "<START>", "<END>"
SEED_CLS, HEARD_CLS, LLM_CLS = "seed", "partner:human", "partner:llm"
TAUS = (Fraction(0), Fraction(1, 2), Fraction(1))
DEV_SEED = "dev-20261119"
EXECUTED = (
    "oracles/ref2.py",
    "oracles/ref2_output.txt",
    "oracles/v3check_rederive3/core.py",
    "oracles/v3check_rederive3/walks.py",
)

CORE = None   # oracles/v3check_rederive3/core.py, loaded in main()
WALKS = None  # oracles/v3check_rederive3/walks.py
REF = None    # the namespace of oracles/ref2.py after execution
REF_OUT = []  # its captured output, one string per line

CHECKS = {}          # name -> [passed, failed]
FAILED = []          # details of failed cross-checks
CONVENTIONS = []     # places where an oracle and BUILD_SPEC.md use different conventions
DISAGREE = []        # places where the oracles disagree with each other


# --------------------------------------------------------------------------- small helpers
def fs(x):
    """A Fraction as the string "a/b" in lowest terms ("0/1", "1/1" included)."""
    x = Fraction(x)
    return "%d/%d" % (x.numerator, x.denominator)


def tau_pair(tau):
    return [tau.numerator, tau.denominator]


def tau_plain(tau):
    """The dial as the oracles were written to take it: 0, 0.5 or 1."""
    return int(tau) if tau.denominator == 1 else float(tau)


def check(name, ok, **detail):
    row = CHECKS.setdefault(name, [0, 0])
    if ok:
        row[0] += 1
    else:
        row[1] += 1
        FAILED.append({"check": name, "detail": {k: repr(v) for k, v in detail.items()}})
    return ok


def lid_of(i):
    return "E%08d" % i


def sha256_hex(data):
    return hashlib.sha256(data).hexdigest()


# --------------------------------------------------------------------------- oracle loading
def verify_and_load():
    global CORE, WALKS, REF, REF_OUT
    manifest = json.loads((ROOT / "oracles" / "ORACLE_MANIFEST.json").read_bytes().decode("utf-8"))
    rows = {r["file"]: r for r in manifest["files"]}
    blobs, record = {}, []
    for rel in EXECUTED:
        row = rows.get(rel)
        if row is None or row.get("role") != "executed":
            raise SystemExit("not listed as an executed oracle in ORACLE_MANIFEST.json: " + rel)
        data = (ROOT / rel).read_bytes()
        if sha256_hex(data) != row["sha256"] or len(data) != row["bytes"]:
            raise SystemExit("oracle file does not match ORACLE_MANIFEST.json: " + rel)
        blobs[rel] = data
        record.append({"file": rel, "sha256": row["sha256"], "bytes": row["bytes"]})

    # ref2.py prints at module level, so it is executed with its output captured.
    ns = {"__name__": "parta_oracle_ref2"}
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        exec(compile(blobs["oracles/ref2.py"].decode("utf-8"), "oracles/ref2.py", "exec"), ns)
    REF = ns
    REF_OUT = buf.getvalue().splitlines()
    saved = blobs["oracles/ref2_output.txt"].decode("utf-8").replace("\r\n", "\n").splitlines()
    if REF_OUT != saved:
        raise SystemExit("ref2.py output differs from oracles/ref2_output.txt")

    core = types.ModuleType("parta_oracle_r3_core")
    core.__file__ = str(ROOT / "oracles/v3check_rederive3/core.py")
    exec(compile(blobs["oracles/v3check_rederive3/core.py"].decode("utf-8"),
                 "oracles/v3check_rederive3/core.py", "exec"), core.__dict__)
    CORE = core

    walks = types.ModuleType("parta_oracle_r3_walks")
    walks.__file__ = str(ROOT / "oracles/v3check_rederive3/walks.py")
    had, old = "core" in sys.modules, sys.modules.get("core")
    sys.modules["core"] = core  # walks.py does "from core import *"; aliased only while loading
    try:
        exec(compile(blobs["oracles/v3check_rederive3/walks.py"].decode("utf-8"),
                     "oracles/v3check_rederive3/walks.py", "exec"), walks.__dict__)
    finally:
        if had:
            sys.modules["core"] = old
        else:
            del sys.modules["core"]
    WALKS = walks
    if (CORE.START, CORE.END) != (START, END):
        raise SystemExit("core.py sentinels are not <START>/<END>")
    return record


def to_ref(sym):
    """BUILD_SPEC sentinel -> ref2 sentinel (ref2 uses <s> and </s>)."""
    return REF["START"] if sym == START else REF["END"] if sym == END else sym


def from_ref(sym):
    return START if sym == REF["START"] else END if sym == REF["END"] else sym


# --------------------------------------------------------------------------- intake (S4), written from the spec text
def intake_spec(text):
    """Pieces, words, forms and separators of a line, written from BUILD_SPEC S2 and S4.

    A piece is a maximal run of characters that are all str.isalnum() or all not. This is
    NOT the vendored segment(); it is a second statement of the same rule, used to produce
    word tuples for the oracles and the expected values of check C0.
    """
    pieces = [["word" if k else "sep", "".join(g)] for k, g in itertools.groupby(text, key=str.isalnum)]
    forms = [p for kind, p in pieces if kind == "word"]
    words = [p.lower() for p in forms]
    seps = [""] * (len(forms) + 1)
    j = 0
    for kind, p in pieces:
        if kind == "word":
            j += 1
        else:
            seps[j] = p
    return pieces, tuple(words), tuple(forms), tuple(seps)


def rebuild_spec(forms, seps):
    out = [seps[0]]
    for j, f in enumerate(forms):
        out.append(f)
        out.append(seps[j + 1])
    return "".join(out)


# --------------------------------------------------------------------------- oracle tables
def wrap_r3(ct):
    """A second copy of an R3 ClassTables with every count wrapped as a Fraction."""
    ct2 = CORE.ClassTables(ct.lines, ct.cls)
    for tab in (ct2.fwd, ct2.bwd):
        for k in range(3):
            for d in tab.c[k].values():
                for w in d:
                    d[w] = Fraction(d[w])
            for ctx in tab._n[k]:
                tab._n[k][ctx] = Fraction(tab._n[k][ctx])
    return ct2


def ref_tab(lines, backward=False, exact=False):
    """A ref2 Tab learned from (lid, words) lines; with exact=True the counts are Fractions."""
    tab = REF["Tab"](backward)
    for lid, ws in lines:
        tab.learn(list(ws), lid)
    if exact:
        for k in range(3):
            for x in list(tab.c[k]):
                for w in list(tab.c[k][x]):
                    tab.c[k][x][w] = Fraction(tab.c[k][x][w])
    return tab


class Corpus:
    """A small fixture corpus. Every line is logged in order with learn = now, so line j
    has the id E%08d % j. Tables are the oracle's own (R3 ClassTables and ref2 Tab)."""

    def __init__(self, log):
        self.log = [[lid_of(i), cls, text] for i, (cls, text) in enumerate(log)]
        self.words = {}
        for lid, cls, text in self.log:
            words = intake_spec(text)[1]
            self.words[lid] = words
        learned = [(lid, cls) for lid, cls, _ in self.log
                   if cls in (SEED_CLS, HEARD_CLS) and self.words[lid]]
        self.said = []  # no own line in a corpus logged with learn = now
        self._build(learned)

    def _build(self, learned):
        """Everything that follows from the learned lines, given as [(lid, class)] in the order
        they were learned (S5.8). The oracle tables are fed the lines in that order, so their
        source lists come out in learning order (S5.13)."""
        self.learned = [lid for lid, _ in learned]
        self.voice_lines = [(lid, self.words[lid]) for lid, cls in learned if cls == SEED_CLS]
        self.heard_lines = [(lid, self.words[lid]) for lid, cls in learned if cls == HEARD_CLS]
        self.voice = CORE.ClassTables([(l, list(w)) for l, w in self.voice_lines], SEED_CLS)
        self.heard = CORE.ClassTables([(l, list(w)) for l, w in self.heard_lines], HEARD_CLS)
        self.empty_heard = CORE.ClassTables([], HEARD_CLS)
        self.voice_x = wrap_r3(self.voice)
        # N and df as in S5.7; walks.py run() lines 39-44 compute them the same way.
        self.N = len(self.voice_lines) + len(self.heard_lines)
        self.df = {}
        for _, ws in self.voice_lines + self.heard_lines:
            for w in set(ws):
                self.df[w] = self.df.get(w, 0) + 1
        self.refF = ref_tab(self.voice_lines)
        self.refB = ref_tab(self.voice_lines, backward=True)
        self.refFx = ref_tab(self.voice_lines, exact=True)
        self.refBx = ref_tab(self.voice_lines, backward=True, exact=True)
        self.seed_sources = [(lid, SEED_CLS, ws) for lid, ws in self.voice_lines]
        self.heard_sources = [(lid, HEARD_CLS, ws) for lid, ws in self.heard_lines]
        self._cross_check()

    def _cross_check(self):
        """The two oracles' tables are equal cell by cell, and their G agree at every context."""
        for r3, ref in ((self.voice.fwd, self.refF), (self.voice.bwd, self.refB)):
            a = {(k, ctx, w): (c, list(r3.src[k][ctx][w])) for k in range(3) for ctx, d in r3.c[k].items() for w, c in d.items()}
            b = {(k, tuple(from_ref(s) for s in x), from_ref(w)): (c, list(ref.src[k][x][w]))
                 for k in range(3) for x, d in ref.c[k].items() for w, c in d.items() if c}
            check("tables: R3.ClassTables equals ref2.Tab cell by cell (counts and source lists)", a == b)
        syms = sorted(self.voice.vocab) + [START, END]
        if len(syms) > 14:
            return
        ok_exact = ok_int = True
        n = 0
        for tab, tabx, refx in ((self.voice.fwd, self.voice_x.fwd, self.refFx), (self.voice.bwd, self.voice_x.bwd, self.refBx)):
            ctxs = [(s,) for s in syms] + [(s, t) for s in syms for t in syms]
            for ctx in ctxs:
                for tau in TAUS:
                    ge = G_exact(tabx, ctx, tau)
                    gr = refx.G([to_ref(s) for s in ctx], tau)
                    gr = None if gr is None else {from_ref(w): Fraction(p) for w, p in gr.items()}
                    gi = G_int(tab, ctx, tau)
                    n += 1
                    ok_exact = ok_exact and ge == gr
                    if gi is None:
                        ok_int = ok_int and ge is None
                    else:
                        ok_int = ok_int and ge == {w: Fraction(W, gi[1]) for w, W in gi[0]} and sum(W for _, W in gi[0]) == gi[1]
        check("G sweep: R3.G/exact equals ref2.Tab.G/exact at every one- and two-symbol context, both directions, three taus", ok_exact, n=n)
        check("G sweep: the integer form W/T of S8.3 equals R3.G/exact at every such context, and the W sum to T", ok_int, n=n)

    def describe(self):
        return {
            "log": [list(r) for r in self.log],
            "words": [[lid, list(self.words[lid])] for lid, _, _ in self.log],
            "learned": list(self.learned),
            "N": self.N,
            "df": [[w, self.df[w]] for w in sorted(self.df)],
            "voice_V_n0_q0": [self.voice.fwd.q(0, ()), self.voice.fwd.n(0, ()), self.voice.fwd.q(0, ())],
            "source": {"log": "hand: the corpus is a literal input",
                       "words": "adapt:intake", "learned": "adapt:N_df",
                       "N": "adapt:N_df", "df": "adapt:N_df",
                       "voice_V_n0_q0": "R3.ClassTables (fwd.q(0,()), fwd.n(0,()), fwd.q(0,()))"},
        }


def replay_spec(events):
    """hand rule S3.9: the learning schedule, written from the spec text.
    events: [[lid, class, learn, answers, status, text], ...] in file order.
    Returns (learned [(lid, class)] in learning order, said [(lid, words)], pending [lid])."""
    by_lid = {e[0]: e for e in events}
    learned, said, pending = [], [], []

    def learn(lid):
        if intake_spec(by_lid[lid][5])[1]:  # S5.9 step 1: a line with no word changes nothing
            learned.append((lid, by_lid[lid][1]))

    for lid, cls, when, answers, _status, text in events:
        if when == "now":            # S3.9 step 1
            learn(lid)
        elif when == "on_answer":    # S3.9 step 2
            pending.append(lid)
        if cls == "self":            # S3.9 step 3
            words = intake_spec(text)[1]
            if words:
                said.append((lid, words))
            if answers in pending:
                pending.remove(answers)
                learn(answers)
    return learned, said, pending


class LogCorpus(Corpus):
    """A fixture corpus given as whole log events (class, learn, answers, status, text), so
    that the order in which lines are learned can differ from log order (S3.9). Event j has
    the id E%08d % j. The learning order comes from replay_spec()."""

    def __init__(self, events):
        self.events = [[lid_of(i)] + list(e) for i, e in enumerate(events)]
        self.log = [[e[0], e[1], e[5]] for e in self.events]
        self.words = {lid: intake_spec(text)[1] for lid, _, text in self.log}
        learned, said, pending = replay_spec(self.events)
        self.said = [(lid, tuple(ws)) for lid, ws in said]
        self.pending = list(pending)
        self._build(learned)


# --------------------------------------------------------------------------- scoring estimator (S7)
def P_exact(tab, w, ctx):
    """adapt:P_exact. S7.1 in Fractions over the oracle's counts (R3 Tab.n, Tab.q, Tab.cnt)."""
    p = Fraction(1, tab.q(0, ()) + 1)
    for k in range(0, min(len(ctx), 2) + 1):
        x = tuple(ctx[len(ctx) - k:])
        if tab.n(k, x) > 0:
            q = tab.q(k, x)
            p = (tab.cnt(k, x, w) + q * p) / (tab.n(k, x) + q)
    return p


def p_item(cp, w, ctx):
    exact = P_exact(cp.voice.fwd, w, list(ctx))
    fl = cp.refF.P(w, [to_ref(s) for s in ctx])
    check("P: float(exact) equals ref2.Tab.P within 1e-15", abs(float(exact) - fl) <= 1e-15, w=w, ctx=ctx)
    return {"w": w, "ctx": list(ctx), "exact": fs(exact), "float": fl,
            "source": {"float": "ref2.Tab.P", "exact": "adapt:P_exact"}}


def scope_of(cut_fwd, cut_bwd):
    return "cut_both" if (cut_fwd and cut_bwd) else "cut_fwd" if cut_fwd else "cut_bwd" if cut_bwd else "full"


def H_spec(cp, words, cut_fwd=False, cut_bwd=False):
    """adapt:H. S7.6 and S7.7 over ref2.Tab.P, one call per predicted symbol."""
    z = ([] if cut_bwd else [START]) + list(words) + ([] if cut_fwd else [END])
    bits, terms, per = 0.0, 0, []
    for i, s in enumerate(z):
        if s == START:
            continue
        ctx = z[max(0, i - 2):i]
        p = cp.refF.P(to_ref(s), [to_ref(c) for c in ctx])
        px = P_exact(cp.voice.fwd, s, ctx)
        check("H: each term's P equals the exact P within 1e-15", abs(float(px) - p) <= 1e-15)
        bits += -math.log2(p)
        terms += 1
        per.append([s, list(ctx), fs(px)])
    return {"words": list(words), "cut": {"fwd": cut_fwd, "bwd": cut_bwd}, "z": z,
            "bits": bits, "terms": terms, "bits_per_word": bits / terms,
            "scope": scope_of(cut_fwd, cut_bwd), "predicted": per,
            "source": {"bits": "adapt:H", "bits_per_word": "adapt:H", "terms": "adapt:H",
                       "predicted": "adapt:P_exact (symbol, context, exact P)"}}


# --------------------------------------------------------------------------- generation estimator (S8)
def G_int(tab, ctx, tau):
    """adapt:G_int. The integer form of S8.3 from the oracle's counts. Returns
    (sorted [(w, W)], T) or None."""
    a, b = tau.numerator, tau.denominator
    x1 = ctx[-1]
    n1 = tab.n(1, (x1,))
    if n1 == 0:
        return None
    d1 = tab.c[1][(x1,)]
    if len(ctx) == 2 and tab.n(2, tuple(ctx)) > 0:
        n2, q2 = tab.n(2, tuple(ctx)), tab.q(2, tuple(ctx))
        W = {w: b * n1 * tab.cnt(2, tuple(ctx), w) + a * q2 * d1[w] for w in d1}
        T = n1 * (b * n2 + a * q2)
    else:
        W = dict(d1)
        T = n1
    return sorted((w, W[w]) for w in W if W[w] > 0), T


def G_exact(tabx, ctx, tau):
    """R3 core.G executed on fraction-wrapped tables: {symbol: Fraction}, zeros dropped."""
    g = CORE.G(tabx, tuple(ctx), tau)
    if g is None:
        return None
    return {w: Fraction(p) for w, p in g.items() if p > 0}


def g_item(cp, ctx, direction="fwd"):
    """The dial table at one context: exact fractions from both oracles, and W, T."""
    tab = cp.voice.fwd if direction == "fwd" else cp.voice.bwd
    tabx = cp.voice_x.fwd if direction == "fwd" else cp.voice_x.bwd
    refx = cp.refFx if direction == "fwd" else cp.refBx
    ref = cp.refF if direction == "fwd" else cp.refB
    out = []
    for tau in TAUS:
        ge = G_exact(tabx, ctx, tau)
        gr = refx.G([to_ref(s) for s in ctx], tau)
        gr = None if gr is None else {from_ref(w): Fraction(p) for w, p in gr.items()}
        gi = G_int(tab, tuple(ctx), tau)
        if ge is None:
            check("G: all three forms agree that the step is undefined", gr is None and gi is None, ctx=ctx)
            out.append({"tau": tau_pair(tau), "undefined": True})
            continue
        check("G: R3 exact equals ref2 exact", ge == gr, ctx=ctx, tau=tau)
        cands, T = gi
        check("G: integer form W/T equals the oracle fraction",
              {w: Fraction(W, T) for w, W in cands} == ge, ctx=ctx, tau=tau)
        check("G: integer weights sum to T", sum(W for _, W in cands) == T, ctx=ctx, tau=tau)
        gp = CORE.G(tab, tuple(ctx), tau_plain(tau))
        gf = ref.G([to_ref(s) for s in ctx], tau_plain(tau))
        dev = max([abs(float(gp.get(w, 0.0)) - float(p)) for w, p in ge.items()] +
                  [abs(float(gf.get(to_ref(w), 0.0)) - float(p)) for w, p in ge.items()])
        check("G: plain oracle floats equal the exact fractions within 1e-15", dev <= 1e-15, ctx=ctx, tau=tau)
        out.append({"tau": tau_pair(tau), "T": T,
                    "candidates": [[w, W, fs(Fraction(W, T))] for w, W in cands]})
    return {"ctx": list(ctx), "dir": direction, "rows": out,
            "row_layout": "candidates: [symbol, W, probability W/T], sorted by symbol",
            "source": {"probability": "R3.G/exact and ref2.Tab.G/exact (equal)",
                       "W": "adapt:G_int", "T": "adapt:G_int"}}


# --------------------------------------------------------------------------- walks (S10): enumeration and exact probability
def enum_walks(cp, seed, tau, maxlen):
    """adapt:enum. Every outcome of the walk of S10 at beta = 0, with its exact probability.
    Step distributions are R3 core.G on fraction-wrapped tables. Returns a list of
    (words, seed_pos, cut_fwd, cut_bwd, p, footprint). footprint counts the draws at
    depth 1 other than the first forward draw (S12.3, S12.7)."""
    vx = cp.voice_x

    def grow(tab, ctx, stop, got, p, foot):
        if len(got) == maxlen:
            yield tuple(got), True, p, foot
            return
        g = G_exact(tab, ctx, tau)
        if g is None:
            raise RuntimeError("undefined step in an enumeration")
        for w in sorted(g):
            f = foot + (1 if (len(ctx) == 2 and tab.cnt(2, ctx, w) == 0) else 0)
            if w == stop:
                yield tuple(got), False, p * g[w], f
            else:
                yield from grow(tab, (ctx[-1], w), stop, got + [w], p * g[w], f)

    out = []
    if seed is None:
        for fwd, cf, p, foot in grow(vx.fwd, (START,), END, [], Fraction(1), 0):
            out.append((fwd, None, cf, False, p, foot))
        return out
    for fwd, cf, pf, ff in grow(vx.fwd, (seed,), END, [], Fraction(1), 0):
        f1 = fwd[0] if fwd else END
        for bwd, cb, pb, fb in grow(vx.bwd, (f1, seed), START, [], Fraction(1), 0):
            out.append((tuple(reversed(bwd)) + (seed,) + fwd, len(bwd) + 1, cf, cb, pf * pb, ff + fb))
    return out


def exact_prob_spec(cp, words, seed_word, tau, maxlen):
    """adapt:exact_prob. S10.15: probability of exactly `words` as a walk cut at neither end.
    Returns (Fraction, per-split list [seed_pos, Fraction or None when dropped])."""
    vx = cp.voice_x
    words = tuple(words)

    def prod(tab, ctx, symbols):
        p = Fraction(1)
        for w in symbols:
            g = G_exact(tab, ctx, tau)
            if g is None or w not in g:
                return Fraction(0)
            p *= g[w]
            ctx = (ctx[-1], w)
        return p

    if seed_word is None:
        if len(words) >= maxlen:
            return Fraction(0), [[None, None]]
        return prod(vx.fwd, (START,), list(words) + [END]), []
    total, splits = Fraction(0), []
    for j, w in enumerate(words):
        if w != seed_word:
            continue
        after, before = words[j + 1:], words[:j]
        if len(after) >= maxlen or len(before) >= maxlen:
            splits.append([j + 1, None])
            continue
        f1 = after[0] if after else END
        p = prod(vx.fwd, (seed_word,), list(after) + [END]) * \
            prod(vx.bwd, (f1, seed_word), list(reversed(before)) + [START])
        splits.append([j + 1, fs(p)])
        total += p
    return total, splits


def r3_exact_prob(cp, words, seed_word, tau):
    """R3 core.exact_prob with an empty heard table and beta = 0 (triage T2, T18). Float."""
    return CORE.exact_prob(list(words), cp.voice, cp.empty_heard, tau_plain(tau), 0, seed=seed_word)


def ref_p_seeded(cp, words, j, tau):
    """ref2.p_seeded for seed position j (from 0) on corpus cp. ref2.p_seeded reads the
    module-level tables F and B of ref2.py, so they are pointed at cp's ref2 tables for the
    call and put back afterwards."""
    oldF, oldB = REF["F"], REF["B"]
    REF["F"], REF["B"] = cp.refF, cp.refB
    try:
        return REF["p_seeded"](list(words), j, tau_plain(tau))
    finally:
        REF["F"], REF["B"] = oldF, oldB


def enum_item(cp, seed, tau, maxlen, compare=True):
    """Enumeration of one walk start, as fixture rows, with oracle comparisons."""
    leaves = enum_walks(cp, seed, tau, maxlen)
    total = sum(l[4] for l in leaves)
    check("enumeration: total probability is exactly 1", total == 1, seed=seed, tau=tau, maxlen=maxlen)
    by, feet = {}, {}
    for words, sp, cf, cb, p, foot in leaves:
        by[(words, cf, cb)] = by.get((words, cf, cb), Fraction(0)) + p
        feet.setdefault((words, cf, cb), set()).add(foot)
        if tau == 0:
            check("enumeration: at tau 0 every path has footprint 0 (S12.7)", foot == 0, words=words, seed=seed)
    # pairs and three-symbol windows of the seed lines, straight from the word tuples
    pairs, triples, wholes = set(), set(), set()
    for _, ws in cp.voice_lines:
        s = [START] + list(ws) + [END]
        pairs.update(zip(s, s[1:]))
        triples.update(zip(s, s[1:], s[2:]))
        wholes.add(tuple(ws))
    outcomes, excluded = [], 0
    for (words, cf, cb), p in sorted(by.items()):
        z = ([] if cb else [START]) + list(words) + ([] if cf else [END])
        x = x_spec(words, cp.seed_sources, open_start=cb, open_end=cf)
        bad3 = sum(1 for t in zip(z, z[1:], z[2:]) if t not in triples)
        check("enumeration: every adjacent pair of z is in a seed line (S10.11)", all(t in pairs for t in zip(z, z[1:])), words=words)
        check("enumeration: X is defined for every outcome (S13.10)", x["defined"], words=words)
        check("enumeration: three-symbol windows in no seed line number at most 2X (S13.9)", bad3 <= 2 * x["value"], words=words)
        if tau == 0:
            check("enumeration: at tau 0 every three-symbol window of z is in a seed line (S10.12)", bad3 == 0, words=words)
        if not cf and not cb:
            check("enumeration: for an uncut reply X = 0 exactly when it is a whole seed line (S13.9)",
                  (x["value"] == 0) == (words in wholes), words=words)
        row = {"words": list(words), "cut_fwd": cf, "cut_bwd": cb, "p": fs(p), "X": x["value"],
               "footprints": sorted(feet[(words, cf, cb)]), "H_scope": scope_of(cf, cb),
               "fallbacks": ([["sep", 0]] if cb else []) + ([["sep", len(words)]] if cf else [])}
        if not cf and not cb:
            ep, splits = exact_prob_spec(cp, words, seed, tau, maxlen)
            check("enumeration: complete-walk mass equals adapt:exact_prob", ep == p, words=words, seed=seed)
            reaches = any(s[1] is None for s in splits) if seed is not None else False
            row["reaches_guard"] = reaches
            if compare:
                o = r3_exact_prob(cp, words, seed, tau)
                row["oracle_exact_prob"] = o
                if reaches:
                    excluded += 1
                else:
                    check("enumeration: equals R3.exact_prob within 1e-12 where no split reaches the guard",
                          abs(float(p) - o) <= 1e-12, words=words, seed=seed, tau=tau)
        outcomes.append(row)
    cut_mass = sum(p for (w, cf, cb), p in by.items() if cf or cb)
    paths = sorted([list(words), sp, cf, cb, fs(p), foot] for words, sp, cf, cb, p, foot in leaves)
    return {"seed": seed, "tau": tau_pair(tau), "maxlen": maxlen, "leaves": len(leaves),
            "outcomes": outcomes, "total": fs(total), "cut_mass": fs(cut_mass),
            "paths": paths,
            "path_layout": "one row per path of the walk: [words, seed position from 1 (null from START), cut_fwd, cut_bwd, "
                           "probability, footprint]. The probability is given the seed word; it does not include the seed draw.",
            "excluded_from_oracle_comparison": excluded,
            "outcome_layout": "one row per (words, cut flags): p summed over the seed positions that give it; X over the "
                              "seed lines with the cut ends open; footprints = the distinct footprint values of its paths",
            "source": {"p": "adapt:enum (step distributions: R3.G/exact)",
                       "X": "adapt:X (open_start = cut_bwd, open_end = cut_fwd)",
                       "footprints": "adapt:enum (draws at depth 1 other than the first forward draw)",
                       "paths": "adapt:enum",
                       "H_scope": "adapt:H (S7.8: the scope follows from the two cut flags)",
                       "fallbacks": "hand rule S14.6, S14.7: a walked reply has exactly one fallback per cut end, "
                                    "['sep', 0] for the backward end and ['sep', number of words] for the forward end",
                       "oracle_exact_prob": "R3.exact_prob (empty heard table, beta 0, no length guard)",
                       "reaches_guard": "adapt:exact_prob (true when some split has a half of maxlen words or more)"}}


# --------------------------------------------------------------------------- ledger (S12): the oracle walk, driven along a path
class ScriptRng:
    """Feeds core.walk the numbers that make its own sampler follow a chosen path."""

    def __init__(self, values):
        self.values, self.i = list(values), 0

    def random(self):
        v = self.values[self.i]
        self.i += 1
        return v


def r3_drive(cp, seed, tau, fwd, bwd, maxlen):
    """Run R3 core.walk so that it draws exactly `fwd` then `bwd` (backward words in the
    order drawn). For each step the number handed to core.sample is the middle of the
    target symbol's interval in the oracle's own distribution."""
    tp = tau_plain(tau)
    rs = []

    def mid(tab, ctx, w):
        g = CORE.G(tab, ctx, tp)
        acc = 0.0
        for s in sorted(g):
            if g[s] <= 0:
                continue
            if s == w:
                return acc + g[s] / 2.0
            acc += g[s]
        raise RuntimeError("path not reachable: %r after %r" % (w, ctx))

    ctx = (seed,) if seed is not None else (START,)
    for w in list(fwd) + ([END] if len(fwd) < maxlen else []):
        rs.append(mid(cp.voice.fwd, ctx, w))
        ctx = (ctx[-1], w)
    if seed is not None:
        ctx = ((fwd[0] if fwd else END), seed)
        for w in list(bwd) + ([START] if len(bwd) < maxlen else []):
            rs.append(mid(cp.voice.bwd, ctx, w))
            ctx = (ctx[-1], w)
    rng = ScriptRng(rs)
    R = CORE.walk(cp.voice, cp.heard, seed, tp, 0, rng, maxlen=maxlen)
    want = list(reversed(bwd)) + ([seed] if seed is not None else []) + list(fwd)
    if R.reply != want or rng.i != len(rs) or R.undef:
        raise RuntimeError("the oracle walk did not follow the scripted path")
    return R


def adapt_rows(cp, R, tau):
    """adapt:rows. Turn the oracle's ledger rows into the rows of S12.2.

    The oracle (core.walk) stores rows in the order forward, seed, backward, has one cut
    flag for both directions, no row index, no draw index, no first_fwd mark and no
    integer weights. The rule here:
    - cut_fwd: no END row among the forward rows. cut_bwd: seeded and no START row among
      the backward rows (walks.py lines 67-68 infer the same two facts).
    - z = [START unless cut_bwd] + reply + [END unless cut_fwd]  (S10.9).
    - i is the row symbol's index in z. A walk from START has no row for START (S12.11).
    - draw: seed row 0, forward rows 1.., backward rows after them; with no seed the
      forward rows are 0.. (S11.7, S12.10).
    - first_fwd: true on the first forward row only (S12.6).
    - p = [W, T] of S8.3 for the drawn symbol (adapt:G_int).
    """
    seeded = R.seed is not None
    fr = [r for r in R.rows if r["direction"] == "fwd"]
    br = [r for r in R.rows if r["direction"] == "bwd"]
    sr = [r for r in R.rows if r["direction"] == "seed"]
    cut_fwd = not (fr and fr[-1]["word"] == END)
    cut_bwd = seeded and not (br and br[-1]["word"] == START)
    check("rows: the oracle's single cut flag equals cut_fwd or cut_bwd", R.cut == (cut_fwd or cut_bwd))
    nb = R.nb
    z = ([] if cut_bwd else [START]) + list(R.reply) + ([] if cut_fwd else [END])
    off = 0 if cut_bwd else 1
    rows = []

    def one(i, r, direction, tab, draw, first):
        ctx = tuple(r["ctx"])
        cands, T = G_int(tab, ctx, tau)
        W = dict(cands)[r["word"]]
        depth = 2 if (len(ctx) == 2 and tab.cnt(2, ctx, r["word"]) > 0) else 1
        check("rows: depth rule of S12.3 equals the oracle's depth", depth == r["depth"])
        return {"i": i, "sym": r["word"], "dir": direction, "table": "voice", "depth": r["depth"],
                "ctx": list(ctx), "support": [[l, p] for l, p in r["support"]],
                "p": [W, T], "draw": draw, "first_fwd": first}

    for k, r in enumerate(br):
        rows.append(one(off + nb - 1 - k, r, "bwd", cp.voice.bwd, (1 + len(fr) + k), False))
    if seeded:
        sup = [[l, p] for l, p in sr[0]["support"]]
        check("rows: the oracle's seed support (voice.holds) equals src_0((), v) of the forward table",
              sup == [[l, p] for l, p in cp.voice.fwd.src[0][()][R.seed]])
        rows.append({"i": off + nb, "sym": R.seed, "dir": "seed", "table": "voice", "depth": 0,
                     "ctx": [], "support": sup, "p": None, "draw": 0, "first_fwd": False})
    for k, r in enumerate(fr):
        rows.append(one(off + nb + (1 if seeded else 0) + k, r, "fwd", cp.voice.fwd,
                        (1 if seeded else 0) + k, k == 0))
    rows.sort(key=lambda r: r["i"])
    check("rows: symbols in row order equal z (without START for a walk from START)",
          [r["sym"] for r in rows] == (z if seeded else z[1:]))
    check("rows: draw indexes are 0..n-1 without gaps [true by construction]",
          sorted(r["draw"] for r in rows) == list(range(len(rows))))
    oracle_order = [[r["word"], r["direction"], r["depth"]] for r in R.rows]
    return rows, z, cut_fwd, cut_bwd, oracle_order


# --------------------------------------------------------------------------- minimum source switches (S13)
def x_spec(words, sources, open_start=False, open_end=False):
    """adapt:X. The domain check of S13.4 and the pass of S13.5, with the runs of S13.7.
    sources: list of (lid, class, words)."""
    res = {"defined": False, "value": None, "reason": None, "missing": [],
           "open_start": open_start, "open_end": open_end, "runs": []}
    if not sources:
        res["reason"] = "empty_source_set"
        return res
    z = ([] if open_start else [START]) + list(words) + ([] if open_end else [END])
    if not z:
        res["reason"] = "empty_sequence"
        return res
    hold, cls_of = {}, {}
    for lid, cls, ws in sources:
        cls_of[lid] = cls
        for p, s in enumerate([START] + list(ws) + [END]):
            hold.setdefault(s, set()).add((lid, p))
    missing = sorted({w for w in words if w not in hold})
    if missing:
        res["reason"], res["missing"] = "missing_symbols", missing
        return res
    active = set(hold[z[0]]) if open_start else {(lid, 0) for lid, _, _ in sources}
    current, X, runs = [z[0]], 0, []

    def close(cur, act):
        runs.append({"symbols": list(cur),
                     "holders": sorted([l, p - (len(cur) - 1), cls_of[l]] for l, p in act)})

    for s in z[1:]:
        nxt = {(l, p) for (l, p) in hold[s] if (l, p - 1) in active}
        if not nxt:
            X += 1
            close(current, active)
            current, nxt = [], set(hold[s])
        active = nxt
        current.append(s)
    close(current, active)
    res.update(defined=True, value=X, runs=runs)
    return res


def x_cuts_exact(z, sources):
    """Exact minimum by trying every set of cut points of z (no pass, no skipping).
    A piece is allowed when it is a contiguous stretch of one source line."""
    subs = set()
    for _, _, ws in sources:
        seq = [START] + list(ws) + [END]
        for i in range(len(seq)):
            for j in range(i + 1, len(seq) + 1):
                subs.add(tuple(seq[i:j]))
    z = tuple(z)
    n, best = len(z), None
    for mask in range(1 << (n - 1)):
        k = bin(mask).count("1")
        if best is not None and k >= best:
            continue
        st, ok = 0, True
        for g in range(n - 1):
            if mask >> g & 1:
                if z[st:g + 1] not in subs:
                    ok = False
                    break
                st = g + 1
        if ok and z[st:] in subs:
            best = k
    return best


def x_bestpath(z, sources):
    """Exact minimum as a best path over (line, position) assignments (open ends allowed)."""
    hold = {}
    for lid, _, ws in sources:
        for p, s in enumerate([START] + list(ws) + [END]):
            hold.setdefault(s, set()).add((lid, p))
    if any(s not in hold for s in z):
        return None
    cost = {e: 0 for e in hold[z[0]]}
    for s in z[1:]:
        low = min(cost.values())
        cost = {(l, p): min(cost.get((l, p - 1), 10 ** 9), low + 1) for (l, p) in hold[s]}
    return min(cost.values())


def x_item(words, sources, open_start=False, open_end=False, label=None):
    """One X fixture: the build-spec result, the oracles' closed values, exact searches."""
    words = list(words)
    res = x_spec(words, sources, open_start, open_end)
    item = {"words": words, "result": res, "source": {"result": "adapt:X"}}
    if label:
        item["source_set"] = label
    if not sources:
        item["derivation"] = "hand: S13.4 rule 1. The source set has no line, so X is undefined."
        return item
    z = ([] if open_start else [START]) + words + ([] if open_end else [END])
    if not z:
        item["derivation"] = "hand: S13.4 rule 2. No word and both ends open: the sequence is empty."
        return item
    # the oracles always score START words END (the proposal's text definition)
    idx = CORE.SrcIndex([(lid, cls, [START] + list(ws) + [END]) for lid, cls, ws in sources])
    occ = REF["occ_index"]({lid: list(ws) for lid, _, ws in sources})
    g_r3, runs_r3 = CORE.X_greedy(words, idx, True)
    g_ref = REF["min_switches"](words, occ)[0]
    dp_ref = REF["min_switches_dp"](words, REF["occ_index"]({lid: list(ws) for lid, _, ws in sources}))
    b_assign = CORE.X_brute_assign(words, idx)
    b_cuts = CORE.X_brute_cuts(words, idx)
    item["oracle_closed"] = {"R3.X_greedy": g_r3, "ref2.min_switches": g_ref, "ref2.min_switches_dp": dp_ref,
                             "R3.X_brute_assign": b_assign, "R3.X_brute_cuts": b_cuts}
    item["source"]["oracle_closed"] = "the five oracle functions named, executed; they always add START and END"
    closed = x_spec(words, sources, False, False)
    if closed["defined"]:
        check("X closed: adapt:X equals R3.X_greedy, ref2 greedy, ref2 DP and R3 cut search",
              closed["value"] == g_r3 == g_ref == dp_ref == b_cuts, words=words)
        check("X closed: equals R3.X_brute_assign (or that search skipped)",
              b_assign in (closed["value"], "skip"), words=words)
        runs = [{"symbols": list(cur),
                 "holders": sorted([l, p - (len(cur) - 1), dict((s[0], s[1]) for s in idx.sources)[l]]
                                   for l, p in act)} for cur, act in runs_r3]
        check("X closed: runs and holders from R3.X_greedy equal adapt:X", runs == closed["runs"], words=words)
    else:
        check("X undefined: the exact oracle searches return None",
              dp_ref is None and b_assign is None and b_cuts is None, words=words)
        if not any(d["topic"] == "X when a word is in no source line" for d in DISAGREE):
            DISAGREE.append({
                "topic": "X when a word is in no source line",
                "detail": "The two greedy passes return a count. ref2.min_switches_dp, R3.X_brute_assign and "
                          "R3.X_brute_cuts return None. BUILD_SPEC S13.4 says undefined, never a count.",
                "example": {"words": words, "R3.X_greedy": g_r3, "ref2.min_switches": g_ref,
                            "ref2.min_switches_dp": dp_ref, "R3.X_brute_assign": b_assign,
                            "R3.X_brute_cuts": b_cuts}})
    if res["defined"]:
        c, v = x_cuts_exact(z, sources), x_bestpath(z, sources)
        item["exact_searches"] = {"cut_subsets": c, "best_path": v}
        item["source"]["exact_searches"] = "adapt:X_exact (two searches written in this file; neither uses the pass)"
        check("X: the pass equals both exact searches", res["value"] == c == v, words=words,
              open_start=open_start, open_end=open_end)
        check("X: runs join to z and number X + 1",
              [s for r in res["runs"] for s in r["symbols"]] == z and len(res["runs"]) == res["value"] + 1)
        lines = {lid: [START] + list(ws) + [END] for lid, _, ws in sources}
        check("X: every holder holds its run at the stated position",
              all(lines[l][p:p + len(r["symbols"])] == r["symbols"] for r in res["runs"] for l, p, _ in r["holders"])
              and all(r["holders"] for r in res["runs"]))
        check("X: the holders of a run are every place a source line holds it (S13.7)",
              all(sorted([l, p] for l in lines for p in range(len(lines[l]))
                         if lines[l][p:p + len(r["symbols"])] == r["symbols"]) == [h[:2] for h in r["holders"]]
                  for r in res["runs"]))
        if (open_start or open_end) and closed["defined"] and closed["value"] != res["value"]:
            item["closed_value"] = closed["value"]
            item["source"]["closed_value"] = "adapt:X with both ends closed (equals the oracles' value)"
    return item


def whole_line(cp, words, said=()):
    """adapt:whole_line. S12.8 on the word sequence; an empty reply matches no line."""
    t = tuple(words)
    return {"seed": bool(t) and t in {tuple(ws) for _, ws in cp.voice_lines},
            "self": bool(t) and t in {tuple(ws) for ws in said},
            "heard": bool(t) and t in {tuple(ws) for _, ws in cp.heard_lines}}


# --------------------------------------------------------------------------- one reply, everything about it
def reply_item(cp, words, seed_pos, tau, maxlen=40, with_h=True):
    """The rows, flags, X, H and probabilities of one walk path (S12, S13, S7, S10.15)."""
    words = tuple(words)
    if seed_pos is None:
        seed, fwd, bwd = None, list(words), []
    else:
        seed = words[seed_pos - 1]
        fwd, bwd = list(words[seed_pos:]), list(reversed(words[:seed_pos - 1]))
    R = r3_drive(cp, seed, tau, fwd, bwd, maxlen)
    rows, z, cut_fwd, cut_bwd, oracle_order = adapt_rows(cp, R, tau)
    p_path = Fraction(1)
    for r in rows:
        if r["p"] is not None:
            p_path *= Fraction(r["p"][0], r["p"][1])
    d1 = sum(1 for r in rows if r["depth"] == 1)
    foot = sum(1 for r in rows if r["depth"] == 1 and not r["first_fwd"])
    oracle_d1 = sum(1 for r in R.rows if r["direction"] != "seed" and r["depth"] == 1)
    check("rows: the first forward row is depth 1", [r["depth"] for r in rows if r["first_fwd"]] == [1])
    item = {
        "words": list(words), "seed_pos": seed_pos, "seed_word": seed, "tau": tau_pair(tau), "maxlen": maxlen,
        "cut": {"fwd": cut_fwd, "bwd": cut_bwd}, "z": z, "rows": rows, "p_path": fs(p_path),
        "depth1_total": d1, "footprint": foot,
        "oracle": {"rows_in_oracle_order": oracle_order, "depth1_words_counting_the_first_step": oracle_d1,
                   "single_cut_flag": bool(R.cut)},
        "X_seed": x_item(words, cp.seed_sources, open_start=cut_bwd, open_end=cut_fwd),
        "whole_line": whole_line(cp, words),
        "source": {"rows": "adapt:rows from R3.walk (driven along this path)",
                   "p_path": "adapt:rows (product of the rows' W/T)",
                   "depth1_total": "adapt:rows (number of rows at depth 1; equals the oracle's figure)",
                   "footprint": "adapt:rows (depth-1 rows with first_fwd false, S12.7)",
                   "oracle": "R3.walk rows as the oracle stores them [symbol, direction, depth]",
                   "whole_line": "adapt:whole_line", "cut": "adapt:rows", "z": "adapt:rows"},
    }
    check("rows: oracle depth-1 figure equals depth1_total [true by construction]", oracle_d1 == d1)
    if with_h:
        item["H"] = H_spec(cp, words, cut_fwd, cut_bwd)
    if not cut_fwd and not cut_bwd:
        ep, splits = exact_prob_spec(cp, words, seed, tau, maxlen)
        o = r3_exact_prob(cp, words, seed, tau)
        item["exact_prob"] = {"value": fs(ep), "splits": splits, "oracle_float": o}
        item["source"]["exact_prob"] = "adapt:exact_prob; oracle_float: R3.exact_prob (empty heard, beta 0)"
        if not any(s[1] is None for s in splits):
            check("exact_prob: adapt equals R3.exact_prob within 1e-12", abs(float(ep) - o) <= 1e-12, words=words)
        if seed is not None and list(words).count(seed) == 1:
            check("exact_prob: p_path equals exact_prob when the seed word occurs once", ep == p_path)
        if seed is None:
            check("exact_prob: p_path equals exact_prob for a walk from START", ep == p_path)
    return item


# --------------------------------------------------------------------------- seed words (S9)
def seed_item(cp, partner_text):
    """Seed candidates of one partner line: the oracle's float weights and the integer form."""
    pw = intake_spec(partner_text)[1]
    item = {"partner_text": partner_text, "partner_words": list(pw), "N": cp.N}
    if not pw:
        item.update(reason="wordless_partner", candidates=[], seed_draws=0)
        item["derivation"] = "hand: S9.6. The partner line has no word, so there is no seed and no draw."
        item["source"] = {"reason": "hand", "candidates": "hand", "N": "adapt:N_df", "seed_draws": "hand rule S9.7"}
        return item
    sw = WALKS.seed_weights(list(pw), cp.voice, cp.N, cp.df)
    if sw is None:
        item.update(reason="no_voice_word", candidates=[], seed_draws=0, oracle_seed_weights=None)
        item["source"] = {"candidates": "walks.seed_weights returned None", "reason": "adapt:seed (S9.6)",
                          "oracle_seed_weights": "walks.seed_weights (it returned None)",
                          "N": "adapt:N_df", "seed_draws": "hand rule S9.7"}
        return item
    ws, wt = sw
    cands = sorted([w, math.floor(x * 4294967296.0 + 0.5), cp.df[w]] for w, x in zip(ws, wt))
    total = sum(c[1] for c in cands)
    item["oracle_seed_weights"] = [[w, x] for w, x in sorted(zip(ws, wt))]
    item["candidates"] = cands
    item["seed_draws"] = 1
    if total > 0:
        item["reason"] = "drawn"
        item["total"] = total
        item["P_seed"] = [[c[0], fs(Fraction(c[1], total)), c[1] / total] for c in cands]
        fsum = sum(wt)
        item["oracle_P_seed_from_float_weights"] = [[w, x / fsum] for w, x in sorted(zip(ws, wt))]
        dev = max(abs(a[2] - b[1]) for a, b in zip(item["P_seed"], item["oracle_P_seed_from_float_weights"]))
        check("seed: integer-form probabilities are within 1e-9 of the float-weight probabilities", dev <= 1e-9)
    else:
        item["reason"] = "uniform_all_zero"
        item["total"] = len(cands)
        item["P_seed"] = [[c[0], fs(Fraction(1, len(cands))), 1.0 / len(cands)] for c in cands]
    item["row_layouts"] = {"candidates": "[word, w_int, df], sorted by word",
                           "oracle_seed_weights": "[word, idf as a float], sorted by word",
                           "P_seed": "[word, exact probability, float]"}
    item["source"] = {"oracle_seed_weights": "walks.seed_weights (N and df by adapt:N_df)",
                      "candidates": "adapt:seed (w_int = floor(idf * 2**32 + 0.5) on the oracle's float idf)",
                      "P_seed": "adapt:seed (w_int / total; each weight 1 when all are 0)",
                      "oracle_P_seed_from_float_weights": "walks.seed_weights (weight / sum, the oracle's own draw rule)",
                      "reason": "adapt:seed (S9.4 to S9.6)",
                      "N": "adapt:N_df",
                      "total": "adapt:seed (the sum of the w_int; the number of candidates when every w_int is 0, S9.5)",
                      "seed_draws": "hand rule S9.7"}
    return item


# --------------------------------------------------------------------------- surface (S4.7 to S4.9, S14), written from the spec text
def surface_tables(cp, wrong_first_seen_by_learning_order=False):
    """hand rule: CASE and SEP per class with [count, first_lid, first_index] (S4.7 to S4.9).
    The learned lines are read in log order, so the first occurrence met is the smallest
    (lid, index): the first-seen entry of S4.9, whatever the order of learning. With the
    flag set the lines are read in learning order instead. That is NOT the rule of S4.9; it
    is used once, to show that a fixture tells the two apart."""
    case = {SEED_CLS: {}, HEARD_CLS: {}}
    sep = {SEED_CLS: {}, HEARD_CLS: {}}
    log = list(cp.log)
    if wrong_first_seen_by_learning_order:
        log.sort(key=lambda r: cp.learned.index(r[0]) if r[0] in cp.learned else -1)
    for lid, cls, text in log:
        if lid not in cp.learned:
            continue
        _, words, forms, seps = intake_spec(text)
        for j, (w, f) in enumerate(zip(words, forms), 1):
            e = case[cls].setdefault(w, {}).setdefault(f, [0, lid, j])
            e[0] += 1
        syms = [START] + list(words) + [END]
        for j in range(len(words) + 1):
            e = sep[cls].setdefault((syms[j], syms[j + 1]), {}).setdefault(seps[j], [0, lid, j])
            e[0] += 1
    return case, sep


def restore_spec(cp, words, cut_fwd=False, cut_bwd=False):
    """hand rule: S14.2 to S14.6. Returns (text, fallbacks, from_heard)."""
    case, sep = surface_tables(cp)
    n = len(words)
    fallbacks, from_heard, out = [], [], []

    def pick(entry):
        return min(entry.items(), key=lambda kv: (-kv[1][0], kv[1][1], kv[1][2]))[0]

    def sep_slot(j):
        if (j == 0 and cut_bwd) or (j == n and cut_fwd):
            fallbacks.append(["sep", j])
            return ""
        a = START if j == 0 else words[j - 1]
        b = END if j == n else words[j]
        if (a, b) in sep[SEED_CLS]:
            return pick(sep[SEED_CLS][(a, b)])
        if (a, b) in sep[HEARD_CLS]:
            from_heard.append(["sep", j])
            return pick(sep[HEARD_CLS][(a, b)])
        fallbacks.append(["sep", j])
        return " " if 0 < j < n else ""

    if n == 0:
        return "", [], []
    out.append(sep_slot(0))
    for j, w in enumerate(words, 1):
        if w in case[SEED_CLS]:
            out.append(pick(case[SEED_CLS][w]))
        elif w in case[HEARD_CLS]:
            from_heard.append(["case", j])
            out.append(pick(case[HEARD_CLS][w]))
        else:
            fallbacks.append(["case", j])
            out.append(w)
        out.append(sep_slot(j))
    return "".join(out), fallbacks, from_heard


def canonical_obj(cp, wrong_first_seen_by_learning_order=False):
    """The object of S6.2 for a fixture corpus. cells and totals come from the oracle's tables
    (R3 ClassTables, fed the lines in learning order). The other keys follow the hand rules
    of S4.7 to S4.9 and S5.7 to S5.8. 'said' is empty unless the corpus is a LogCorpus with
    an own line."""
    cells, totals, lines = [], [], []
    for cls, ct in ((SEED_CLS, cp.voice), (HEARD_CLS, cp.heard)):
        for dname, tab in (("fwd", ct.fwd), ("bwd", ct.bwd)):
            for k in range(3):
                for ctx, d in tab.c[k].items():
                    for w, c in d.items():
                        cells.append([cls, dname, k, list(ctx), w, c, [[l, p] for l, p in tab.src[k][ctx][w]]])
                    totals.append([cls, dname, k, list(ctx), tab.n(k, ctx), tab.q(k, ctx)])
        for lid, ws in ct.lines:
            lines.append([cls, lid, list(ws)])
    case, sep = surface_tables(cp, wrong_first_seen_by_learning_order)
    return {
        "format": "parta-tables-v1",
        "N": cp.N,
        "learned": [[i, lid] for i, lid in enumerate(cp.learned)],
        "df": [[w, cp.df[w]] for w in sorted(cp.df)],
        "said": sorted([lid, list(ws)] for lid, ws in cp.said),
        "lines": sorted(lines),
        "cells": sorted(cells, key=lambda r: (r[0], r[1], r[2], r[3], r[4])),
        "totals": sorted(totals, key=lambda r: (r[0], r[1], r[2], r[3])),
        "case": sorted([cls, w, f, e[0], e[1], e[2]] for cls in case for w in case[cls] for f, e in case[cls][w].items()),
        "sep": sorted([cls, a, b, s, e[0], e[1], e[2]] for cls in sep for (a, b) in sep[cls] for s, e in sep[cls][(a, b)].items()),
    }


def canonical_bytes(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")


# --------------------------------------------------------------------------- the random stream (S11), written from the spec text
class Stream:
    """hand rule: S11.1 to S11.3 with hashlib. No oracle has this stream."""

    def __init__(self, run_seed, label):
        self.key = hashlib.sha256(("parta-core-v1|" + run_seed + "|" + label).encode("utf-8")).digest()
        self.block, self.draws = 0, 0

    def below(self, total):
        limit = (2 ** 128 // total) * total
        while True:
            u = int.from_bytes(hashlib.sha256(self.key + self.block.to_bytes(8, "big")).digest()[:16], "big")
            self.block += 1
            if u < limit:
                self.draws += 1
                return u % total


def gen_corpus(run_seed, name, index, p):
    """The small-corpus generator (clauses G1 to G6 in the output). Returns a log: [(class, text)]."""
    st = Stream(run_seed, "gen|%s|%d" % (name, index))
    A = p["alphabet_min"] + st.below(p["alphabet_max"] - p["alphabet_min"] + 1)
    letters = "abcdefgh"[:A]
    L = p["lines_min"] + st.below(p["lines_max"] - p["lines_min"] + 1)
    log = []
    for j in range(L):
        m = p["words_min"] + st.below(p["words_max"] - p["words_min"] + 1)
        ws = [letters[st.below(A)] for _ in range(m)]
        cls = SEED_CLS
        if p["heard_num"] > 0 and j > 0 and st.below(p["heard_den"]) < p["heard_num"]:
            cls = HEARD_CLS
        log.append((cls, " ".join(ws)))
    return log


# --------------------------------------------------------------------------- fixture groups
C0_CASES = [
    # (name, text, hand-written expected pieces; None = given by a rule stated in the note)
    ("port_01", "", []),
    ("port_02", "a", [["word", "a"]]),
    ("port_03", "...", [["sep", "..."]]),
    ("port_04", "123", [["word", "123"]]),
    ("port_05", "abc123", [["word", "abc123"]]),
    ("port_06", "  leading and trailing  ",
     [["sep", "  "], ["word", "leading"], ["sep", " "], ["word", "and"], ["sep", " "], ["word", "trailing"], ["sep", "  "]]),
    ("port_07", "double  spaces and\ttab",
     [["word", "double"], ["sep", "  "], ["word", "spaces"], ["sep", " "], ["word", "and"], ["sep", "\t"], ["word", "tab"]]),
    ("port_08", "line one\nline two",
     [["word", "line"], ["sep", " "], ["word", "one"], ["sep", "\n"], ["word", "line"], ["sep", " "], ["word", "two"]]),
    ("port_09", "caf\u00e9 \u2014 na\u00efve", [["word", "caf\u00e9"], ["sep", " \u2014 "], ["word", "na\u00efve"]]),
    ("port_10", "\u65e5\u672c\u8a9e\u306e\u30c6\u30ad\u30b9\u30c8", [["word", "\u65e5\u672c\u8a9e\u306e\u30c6\u30ad\u30b9\u30c8"]]),
    ("port_11", "\U0001F642 ok \U0001F642", [["sep", "\U0001F642 "], ["word", "ok"], ["sep", " \U0001F642"]]),
    ("port_12", ("the quick brown fox jumps over the lazy dog. " * 9)[:300], None),
    ("added_13_capital_i_with_dot", "\u0130stanbul", [["word", "\u0130stanbul"]]),
    ("added_14_sharp_s", "Stra\u00dfe \u00df", [["word", "Stra\u00dfe"], ["sep", " "], ["word", "\u00df"]]),
    ("added_15_apostrophe", "don't", [["word", "don"], ["sep", "'"], ["word", "t"]]),
    ("added_16_underscore", "x_y", [["word", "x"], ["sep", "_"], ["word", "y"]]),
    ("added_17_no_break_space", "a\u00a0b", [["word", "a"], ["sep", "\u00a0"], ["word", "b"]]),
    ("added_18_fullwidth", "\uff21\uff22\uff23\u3000\uff11\uff12\uff13",
     [["word", "\uff21\uff22\uff23"], ["sep", "\u3000"], ["word", "\uff11\uff12\uff13"]]),
    ("added_19_combining_mark", "cafe\u0301 e\u0301",
     [["word", "cafe"], ["sep", "\u0301 "], ["word", "e"], ["sep", "\u0301"]]),
    ("added_20_superscripts", "\u00b2\u00b3", [["word", "\u00b2\u00b3"]]),
    ("added_21_cr_lf_tab", "\r\n\t", [["sep", "\r\n\t"]]),
    ("added_22_titlecase_digraph", "\u01c5", [["word", "\u01c5"]]),
    ("added_23_empty_again", "", []),
]
C0_NOTES = {
    "port_12": "The text is ('the quick brown fox jumps over the lazy dog. ' * 9)[:300]. One sentence is 45 "
               "characters: 9 words and 9 separators (8 single spaces and '. '). 300 = 6 * 45 + 30, and the "
               "first 30 characters of a sentence are 'the quick brown fox jumps over' (6 words, 5 spaces). "
               "So there are 6 * 9 + 6 = 60 words, 6 * 9 + 5 = 59 separators, 119 pieces; the text starts and "
               "ends with a word, so seps[0] and seps[60] are empty.",
    "added_13_capital_i_with_dot": "U+0130 is alphanumeric. str.lower() gives 'i' followed by U+0307, so the word "
               "has 9 characters and holds a character that is not alphanumeric (S4.6, triage T14).",
    "added_14_sharp_s": "str.lower() keeps U+00DF (casefold would give 'ss').",
    "added_15_apostrophe": "The apostrophe is not alphanumeric (S4.1).",
    "added_16_underscore": "'_'.isalnum() is False, so the underscore is a separator.",
    "added_17_no_break_space": "U+00A0 is a separator and is kept exactly.",
    "added_18_fullwidth": "Fullwidth letters and digits are alphanumeric; U+3000 is not. lower() maps U+FF21..FF23 "
               "to U+FF41..FF43. Intake does not apply NFKC.",
    "added_19_combining_mark": "U+0301 (category Mn) is not alphanumeric, so decomposed text splits at the mark.",
    "added_20_superscripts": "U+00B2 and U+00B3 are alphanumeric in Python (str.isdigit is True).",
    "added_21_cr_lf_tab": "A wordless line: one separator holding the whole text (S4.5).",
    "added_22_titlecase_digraph": "U+01C5 is a titlecase letter; lower() gives U+01C6.",
    "added_23_empty_again": "The planner's list of 11 added cases ends with the empty string, which is already "
               "port case 1. It is kept so that the list has the 23 entries the plan names. It adds no evidence.",
}


def group_c0():
    items = {}
    for name, text, hand in C0_CASES:
        pieces, words, forms, seps = intake_spec(text)
        if hand is not None:
            check("C0: hand-written pieces equal the rule (maximal str.isalnum runs)", hand == pieces, case=name)
        check("C0: rebuild(forms, seps) equals the text", rebuild_spec(forms, seps) == text, case=name)
        check("C0: pieces alternate and none is empty [true by construction]",
              all(p for _, p in pieces) and all(a[0] != b[0] for a, b in zip(pieces, pieces[1:])), case=name)
        item = {"text": text, "code_points": ["U+%04X" % ord(ch) for ch in text] if len(text) <= 24 else None,
                "pieces": pieces, "words": list(words), "forms": list(forms), "seps": list(seps),
                "source": {"text": ("hand: copied from megahal_study_20261115/megahal/layers.py lines 23-36 (LAYER0_CASES)"
                                    if name.startswith("port_") else
                                    "hand: literal chosen in scripts/fixtures_build.py for the planner's added case "
                                    "(DESIGN_PLANNER section 4, C0)"),
                           "pieces": "hand: written out in scripts/fixtures_build.py; the script asserts that "
                                     "they equal the rule of S2 (maximal runs of str.isalnum() characters)"
                                     if hand is not None else "hand: by the rule of S2; see derivation",
                           "words": "hand rule S4.2 (str.lower() of each word piece)",
                           "forms": "hand rule S4.3", "seps": "hand rule S4.3 to S4.5"}}
        item["derivation"] = ("Pieces are the maximal runs of characters that are all alphanumeric (str.isalnum()) or all "
                              "not (S2). Words are the word pieces after str.lower() (S4.2). seps has one more entry than "
                              "words; a missing separator at either end is '' (S4.3)."
                              + (" " + C0_NOTES[name] if name in C0_NOTES else ""))
        if name == "port_12":
            check("C0: port_12 has 119 pieces, 60 words, 59 inner separators",
                  len(pieces) == 119 and len(words) == 60 and sum(1 for s in seps if s) == 59
                  and seps[0] == "" and seps[60] == "" and forms[0] == "the" and forms[-1] == "over")
        r3w = CORE.words_of(text)
        item["oracle_tokeniser_words"] = r3w
        item["oracle_tokeniser_agrees"] = (r3w == list(words))
        item["source"]["oracle_tokeniser_words"] = ("R3.words_of (core.py line 9), executed on the raw text only to show where "
                                                    "it differs from S4; the fixtures never feed an oracle raw text")
        if name == "added_13_capital_i_with_dot":
            w = words[0]
            item["word_code_points"] = ["U+%04X" % ord(ch) for ch in w]
            item["re_intake_of_the_word"] = {"text": w, "words": list(intake_spec(w)[1]), "seps": list(intake_spec(w)[3])}
            item["source"]["re_intake_of_the_word"] = ("hand rule S4: what intake gives if the word itself is used as "
                                                       "text (the forced case fallback of S14.9)")
        items[name] = item
    differ = [name for name, _, _ in C0_CASES if not items[name]["oracle_tokeniser_agrees"]]
    check("C0: the oracle tokeniser differs from S4 on the U+0130 case only", differ == ["added_13_capital_i_with_dot"], differ=differ)
    CONVENTIONS.append({
        "topic": "tokenisers",
        "oracle": "R3 core.words_of lowers the whole text and then takes runs of [^\\W_]. ref2 uses str.split(). "
                  "On '\u0130stanbul' words_of gives two words, 'i' and 'stanbul', because lower() puts U+0307 inside the word.",
        "build_spec": "S4.1, S4.2, S4.6: split first (maximal str.isalnum() runs), then lower each word piece once; a word is "
                      "never split again. '\u0130stanbul' is one word of 9 characters.",
        "fixture": "c0_intake items record oracle_tokeniser_words and oracle_tokeniser_agrees. Of the 23 cases only "
                   "added_13_capital_i_with_dot differs. This is why oracles are fed word tuples (triage T18)."})
    return {"about": "Check C0. The 23 hand cases: 12 from the port's layer 0 and 11 added by the planner. Each has "
                     "the expected pieces, words, forms and separators. No oracle splits text, so every value here "
                     "is a hand value by the rule of S2 and S4; the script recomputes the rule and asserts equality.",
            "interpreter_note": "str.isalnum and str.lower depend on the Unicode tables of the interpreter "
                                "(see meta.interpreter).",
            "order": [name for name, _, _ in C0_CASES],
            "items": items}


TINY_REPLIES = ["i love my dog", "i love my cat", "my name is hal", "i like green tea"]
TINY_CUES = ["do you like dogs", "do you like cats", "what is your name", "do you like tea"]


def cells_rows(cp):
    obj = canonical_obj(cp)
    return obj["cells"], obj["totals"]


def group_tiny(tiny4):
    items = {}
    cp = tiny4
    items["corpus"] = cp.describe()
    items["corpus"]["note"] = ("The four replies of the worked example, class seed, logged alone. Line k of the "
                               "proposal and of ref2.py is E%08d % (k - 1).")

    # ---- counts
    V, n0, q0 = cp.voice.fwd.q(0, ()), cp.voice.fwd.n(0, ()), cp.voice.fwd.q(0, ())
    check("tiny: R3 counts equal ref2's printed V, n0, q0",
          REF_OUT[0] == "V %d n0 %d q0 %d floor %s" % (V, n0, q0, 1 / (V + 1)))
    check("tiny: ref2's own tables give the same V, n0, q0",
          (len(REF["F"].vocab), REF["F"].n(0, ()), REF["F"].q(0, ())) == (V, n0, q0))
    items["counts"] = {"V": V, "n0": n0, "q0": q0, "floor": fs(Fraction(1, V + 1)), "floor_float": 1 / (V + 1),
                       "voice_vocabulary": sorted(cp.voice.vocab), "voice_vocabulary_size": len(cp.voice.vocab),
                       "source": {"V": "R3.ClassTables fwd.q(0, ()); ref2.stdout:1", "n0": "R3.ClassTables fwd.n(0, ()); ref2.stdout:1",
                                  "q0": "R3.ClassTables fwd.q(0, ()); ref2.stdout:1", "floor": "adapt:P_exact (1 / (V + 1)); ref2.stdout:1",
                                  "voice_vocabulary": "R3.ClassTables vocab (END excluded, S5.14)"}}
    CONVENTIONS.append({
        "topic": "what 'vocab' holds",
        "oracle": "ref2 Tab.vocab holds every predicted symbol, END included (12 on the tiny corpus). "
                  "R3 ClassTables.vocab holds words only (11).",
        "build_spec": "V = q_0(()) counts END (S5.5). The voice vocabulary leaves END out (S5.14).",
        "fixture": "tiny.counts gives V = 12 and voice_vocabulary_size = 11."})

    # ---- the whole count table (for check C1b on the tiny corpus)
    cells, totals = cells_rows(cp)
    for cls, dname, k, ctx, w, c, src in cells:
        reft = REF["F"] if dname == "fwd" else REF["B"]
        x = tuple(to_ref(s) for s in ctx)
        ok = reft.c[k].get(x, {}).get(to_ref(w), 0) == c and \
            [[lid_of(l - 1), p] for l, p in reft.src[k].get(x, {}).get(to_ref(w), [])] == src
        check("tiny: every R3 cell equals ref2's cell (count and source list)", ok, cell=(dname, k, ctx, w))
    n_ref = sum(len(d) for t in (REF["F"], REF["B"]) for k in range(3) for d in t.c[k].values())
    check("tiny: R3 and ref2 have the same number of cells", n_ref == len(cells), r3=len(cells), ref2=n_ref)
    items["cells"] = {"rows": cells, "row_layout": "[class, dir, k, [context], symbol, count, [[lid, position], ...]] (S6.2)",
                      "count": len(cells),
                      "source": {"rows": "R3.ClassTables (fwd and bwd Tab.c and Tab.src), equal to ref2.Tab.learn cell by cell"}}
    items["totals"] = {"rows": totals, "row_layout": "[class, dir, k, [context], n, q] (S6.2)", "count": len(totals),
                       "source": {"rows": "R3.ClassTables (Tab.n and Tab.q)"}}

    # ---- the five probabilities and the sum
    probs = [("dog", ()), ("dog", ("my",)), ("dog", ("love", "my")), ("name", ("love", "my")), ("zebra", ("love", "my"))]
    rows = []
    for i, (w, ctx) in enumerate(probs):
        it = p_item(cp, w, ctx)
        it["printed"] = REF_OUT[1 + i]
        it["source"]["printed"] = "ref2.stdout:%d" % (2 + i)
        check("tiny: the printed probability equals the float to 6 places",
              REF_OUT[1 + i].endswith("= %.6f" % it["float"]))
        rows.append(it)
    items["scoring_probabilities"] = {"rows": rows, "source": {"rows": "each row carries its own source"}}
    types_ = sorted(cp.voice.fwd.c[0][()])
    tot = sum(P_exact(cp.voice.fwd, w, ["love", "my"]) for w in types_) + P_exact(cp.voice.fwd, "<unk>", ["love", "my"])
    check("tiny: the sum over 12 types and the unknown bucket is exactly 1", tot == 1 and len(types_) == 12)
    items["normalisation_at_love_my"] = {
        "sum_exact": fs(tot), "types": types_, "unknown_bucket": fs(P_exact(cp.voice.fwd, "<unk>", ["love", "my"])),
        "printed": REF_OUT[6],
        "source": {"sum_exact": "adapt:P_exact summed over the 12 predicted symbols plus one unknown symbol",
                   "printed": "ref2.stdout:7"}}

    # ---- the dial table
    items["dial_table_love_my"] = g_item(cp, ("love", "my"))
    items["dial_table_love_my"]["printed"] = REF_OUT[7:10]
    items["dial_table_love_my"]["source"]["printed"] = "ref2.stdout:8-10"
    items["dial_inputs_love_my"] = {
        "n1": cp.voice.fwd.n(1, ("my",)), "n2": cp.voice.fwd.n(2, ("love", "my")), "q2": cp.voice.fwd.q(2, ("love", "my")),
        "c1": sorted(cp.voice.fwd.c[1][("my",)].items()), "c2": sorted(cp.voice.fwd.c[2][("love", "my")].items()),
        "source": {"n1": "R3.ClassTables fwd.n(1, (my,))", "n2": "R3.ClassTables fwd.n(2, (love, my))",
                   "q2": "R3.ClassTables fwd.q(2, (love, my))", "c1": "R3.ClassTables", "c2": "R3.ClassTables"}}

    items["dial_table_backward_name_my"] = g_item(cp, ("name", "my"), "bwd")
    items["dial_table_backward_name_my"]["note"] = ("A backward context, in backward reading order (S5.4, S8.7): the word before "
                                                    "'my' when 'my' is followed by 'name'. It is the context of the row 'love' in "
                                                    "the seeded ledgers.")

    # ---- the sampler literal of S21.4 (no oracle)
    st = Stream(DEV_SEED, "0|0")
    block0 = hashlib.sha256(st.key + (0).to_bytes(8, "big")).digest()
    u = int.from_bytes(block0[:16], "big")
    limit = (2 ** 128 // 12) * 12
    r = st.below(12)
    cands = items["dial_table_love_my"]["rows"][2]["candidates"]
    acc, idx = 0, None
    for i, (_, W, _) in enumerate(cands):
        acc += W
        if r < acc:
            idx = i
            break
    items["sampler_literal"] = {
        "run_seed": DEV_SEED, "label": "0|0", "key_hex": st.key.hex(), "block0_hex": block0.hex(), "u": str(u),
        "total": 12, "limit": str(limit), "u_below_limit": u < limit, "below": r,
        "weights": [[w, W] for w, W, _ in cands], "choice_index": idx, "choice": cands[idx][0],
        "source": {"all": "hand"},
        "derivation": "S11.1: key = sha256('parta-core-v1|dev-20261119|0|0'). S11.2: block 0 = sha256(key + eight "
                      "zero bytes); u is its first 16 bytes as a big-endian integer. S11.3: limit = (2**128 // 12) * 12; "
                      "u < limit, so below(12) = u % 12. S11.5: with weights [cat 5, dog 5, name 2] the running sums "
                      "are 5, 10, 12 and the first one above the draw gives the index. Computed with hashlib in "
                      "scripts/fixtures_build.py; no oracle has this stream."}

    # ---- bits per word
    hrows = []
    for i, y in enumerate(("i love my dog", "i love my name is hal", "my dog is green")):
        h = H_spec(cp, y.split())
        o = REF["bits_per_word"](y.split())
        check("tiny: adapt:H equals ref2.bits_per_word exactly on uncut lines", h["bits_per_word"] == o, y=y)
        check("tiny: printed bits per word equals the float to 3 places", REF_OUT[10 + i] == "bits/word %s %s" % (y, round(o, 3)))
        h["oracle_bits_per_word"] = o
        h["printed"] = REF_OUT[10 + i]
        h["source"]["oracle_bits_per_word"] = "ref2.bits_per_word"
        h["source"]["printed"] = "ref2.stdout:%d" % (11 + i)
        hrows.append(h)
    for y, cf, cb in (("i love my", True, False), ("love my dog", False, True), ("love my", True, True)):
        h = H_spec(cp, y.split(), cf, cb)
        h["note"] = "Illustrates S7.7 on given cut flags. Not the output of a walk at maxlen 40."
        hrows.append(h)
    items["bits_per_word"] = {"rows": hrows, "source": {"rows": "each row carries its own source"}}
    CONVENTIONS.append({
        "topic": "bits per word of a cut reply",
        "oracle": "ref2.bits_per_word always scores START words END and divides by words + 1.",
        "build_spec": "S7.6 and S7.7 score the sequence z: END is left off after a forward cut; after a backward cut "
                      "START is left off and y_1 is predicted from the empty context. terms counts the predicted symbols.",
        "fixture": "tiny.bits_per_word rows 4 to 6 and every reply item's H (adapt:H). On uncut lines the two are equal "
                   "bit for bit."})

    # ---- walk from START: steps
    y = "i love my name is hal".split()
    srows = []
    for tau in TAUS:
        z = [START] + y + [END]
        steps, p = [], Fraction(1)
        for i in range(1, len(z)):
            ctx = tuple(z[max(0, i - 2):i])
            g = G_exact(cp.voice_x.fwd, ctx, tau)
            gi = dict(G_int(cp.voice.fwd, ctx, tau)[0])
            T = G_int(cp.voice.fwd, ctx, tau)[1]
            q = g.get(z[i], Fraction(0))
            steps.append([z[i], list(ctx), fs(q), [gi.get(z[i], 0), T]])
            p *= q
        row = {"tau": tau_pair(tau), "p": fs(p), "steps": steps}
        if tau.denominator == 1:
            op = REF["p_fwd_from_start"](y, tau_plain(tau))
            line = REF_OUT[13 if tau == 0 else 14]
            row["oracle_rounded"] = [op[0], op[1]]
            row["printed"] = line
            check("tiny: ref2.p_fwd_from_start equals the exact steps rounded to 4 places",
                  op[0] == round(float(p), 4) and op[1] == [round(float(Fraction(s[2])), 4) for s in steps])
        check("tiny: START-walk product equals R3.exact_prob", abs(float(p) - r3_exact_prob(cp, y, None, tau)) <= 1e-15)
        srows.append(row)
    items["start_walk_i_love_my_name_is_hal"] = {
        "words": y, "rows": srows, "step_layout": "[symbol, [context], probability, [W, T]]",
        "source": {"p": "adapt:exact_prob (product of R3.G/exact steps)", "steps": "R3.G/exact; [W, T] by adapt:G_int",
                   "oracle_rounded": "ref2.p_fwd_from_start", "printed": "ref2.stdout:14-15"}}

    # ---- seeded probabilities
    for key, y in (("seeded_i_love_my_name_is_hal", "i love my name is hal".split()), ("seeded_i_love_my_dog", "i love my dog".split())):
        rows = []
        for tau in TAUS:
            per = []
            for j, w in enumerate(y):
                ep, _ = exact_prob_spec(cp, y, w, tau, 40)
                o_ref = REF["p_seeded"](y, j, tau_plain(tau))
                o_r3 = r3_exact_prob(cp, y, w, tau)
                check("tiny: seeded exact probability equals ref2.p_seeded and R3.exact_prob within 1e-15",
                      abs(float(ep) - o_ref) <= 1e-15 and abs(float(ep) - o_r3) <= 1e-15, y=y, seed=w, tau=tau)
                per.append([w, fs(ep), o_ref, o_r3])
            rows.append({"tau": tau_pair(tau), "per_seed": per})
        items[key] = {"words": y, "rows": rows, "per_seed_layout": "[seed word, exact, ref2.p_seeded float, R3.exact_prob float]",
                      "source": {"exact": "adapt:exact_prob (R3.G/exact steps, maxlen 40)", "floats": "ref2.p_seeded; R3.exact_prob"}}
    items["seeded_i_love_my_name_is_hal"]["printed"] = REF_OUT[15:17]
    items["seeded_i_love_my_name_is_hal"]["source"]["printed"] = "ref2.stdout:16-17"
    items["seeded_i_love_my_dog"]["printed"] = REF_OUT[17]
    items["seeded_i_love_my_dog"]["source"]["printed"] = "ref2.stdout:18 (tau 1 only)"

    # ---- enumerations
    en = []
    for tau in TAUS:
        en.append(enum_item(cp, None, tau, 40))
    for v in sorted(cp.voice.vocab):
        for tau in TAUS:
            en.append(enum_item(cp, v, tau, 40))
    items["enumerations"] = {"rows": en, "source": {"rows": "each row carries its own source"}, "note": "Every outcome of the walk at maxlen 40: from START, then seeded from each "
                             "of the 11 voice words, at tau 0, 1/2 and 1. The corpus has no loop, so no walk is cut."}

    # ---- ledgers
    led = {}
    led["start_i_love_my_name_is_hal_tau_1"] = reply_item(cp, "i love my name is hal".split(), None, Fraction(1))
    led["start_i_love_my_name_is_hal_tau_1_2"] = reply_item(cp, "i love my name is hal".split(), None, Fraction(1, 2))
    led["start_i_love_my_dog_tau_1"] = reply_item(cp, "i love my dog".split(), None, Fraction(1))
    led["start_i_love_my_dog_tau_0"] = reply_item(cp, "i love my dog".split(), None, Fraction(0))
    led["seed_name_i_love_my_name_is_hal_tau_1"] = reply_item(cp, "i love my name is hal".split(), 4, Fraction(1))
    led["seed_my_i_love_my_name_is_hal_tau_1"] = reply_item(cp, "i love my name is hal".split(), 3, Fraction(1))
    led["seed_dog_i_love_my_dog_tau_0"] = reply_item(cp, "i love my dog".split(), 4, Fraction(0))
    led["seed_dog_i_love_my_dog_tau_1"] = reply_item(cp, "i love my dog".split(), 4, Fraction(1))
    led["seed_like_i_like_green_tea_tau_0"] = reply_item(cp, "i like green tea".split(), 2, Fraction(0))
    # compare with ref2's ledgers (rows reduced to symbol, depth, direction, sorted line numbers)
    def reduced(rows, with_dir):
        out = []
        for r in rows:
            lines = sorted({int(l[1:]) + 1 for l, _ in r["support"]})
            out.append((to_ref(r["sym"]), r["depth"], r["dir"], lines) if with_dir else (to_ref(r["sym"]), r["depth"], lines))
        return out
    for key, y in (("start_i_love_my_name_is_hal_tau_1", "i love my name is hal"), ("start_i_love_my_dog_tau_1", "i love my dog")):
        o = REF["ledger_fwd"](y.split())
        check("tiny: forward ledger equals ref2.ledger_fwd", reduced(led[key]["rows"], False) == o[0] and o[2] == led[key]["depth1_total"])
        led[key]["oracle"]["ref2_ledger_fwd"] = [[from_ref(s), d, l] for s, d, l in o[0]]
        led[key]["oracle"]["ref2_depth_1_words"] = o[2]
        led[key]["source"]["oracle"] += "; ref2.ledger_fwd rows [symbol, depth, line numbers] and its 'depth-1 words' figure"
    for key, j in (("seed_my_i_love_my_name_is_hal_tau_1", 2), ("seed_name_i_love_my_name_is_hal_tau_1", 3)):
        o = REF["ledger_seeded"]("i love my name is hal".split(), j)
        check("tiny: seeded ledger equals ref2.ledger_seeded", reduced(led[key]["rows"], True) == o)
        led[key]["oracle"]["ref2_ledger_seeded"] = [[from_ref(s), d, di, l] for s, d, di, l in o]
        led[key]["source"]["oracle"] += "; ref2.ledger_seeded rows [symbol, depth, direction, line numbers]"
    led["start_i_love_my_name_is_hal_tau_1"]["printed"] = REF_OUT[18]
    led["start_i_love_my_dog_tau_1"]["printed"] = REF_OUT[19]
    led["seed_my_i_love_my_name_is_hal_tau_1"]["printed"] = REF_OUT[20]
    led["seed_name_i_love_my_name_is_hal_tau_1"]["printed"] = REF_OUT[21]
    items["ledgers"] = {"replies": led, "source": {"replies": "each reply item carries its own source"}}
    CONVENTIONS.append({
        "topic": "the depth-1 figure and the footprint",
        "oracle": "ref2.ledger_fwd ('depth-1 words') and R3 walks.py (depth1_words) count every sampled symbol at "
                  "depth 1, the first step included: 2 for 'i love my name is hal', 1 for 'i love my dog'.",
        "build_spec": "S12.7: depth1_total is that same count. footprint leaves out the row with first_fwd true, "
                      "and only that row (S12.6): 1 and 0. The first backward step has two context symbols and is "
                      "depth 2 when attested.",
        "fixture": "every reply item records depth1_total, footprint and oracle.depth1_words_counting_the_first_step."})
    CONVENTIONS.append({
        "topic": "ledger row order, cut flags and row fields",
        "oracle": "R3 core.walk stores rows as forward rows, seed row, backward rows; it has one cut flag for both "
                  "directions (and also sets it on an undefined step); rows have no index, no draw number, no "
                  "first_fwd and no integer weights.",
        "build_spec": "S12.1, S12.2, S10.8: rows in the order of z; cut_fwd and cut_bwd separate; i, draw, first_fwd "
                      "and p = [W, T] on every row.",
        "fixture": "reply items: rows (adapt:rows) and oracle.rows_in_oracle_order."})

    # ---- X
    xs = {}
    xs["i_love_my_name_is_hal"] = x_item("i love my name is hal".split(), cp.seed_sources)
    xs["i_love_my_dog"] = x_item("i love my dog".split(), cp.seed_sources)
    xs["my_name_is_hal"] = x_item("my name is hal".split(), cp.seed_sources)
    xs["i_love_my_closed"] = x_item("i love my".split(), cp.seed_sources)
    xs["i_love_my_open_end"] = x_item("i love my".split(), cp.seed_sources, open_end=True)
    xs["i_love_zebra"] = x_item("i love zebra".split(), cp.seed_sources)
    xs["empty_reply_closed"] = x_item([], cp.seed_sources)
    xs["empty_reply_both_open"] = x_item([], cp.seed_sources, open_start=True, open_end=True)
    xs["empty_reply_open_start"] = x_item([], cp.seed_sources, open_start=True)
    xs["any_reply_empty_source_set"] = x_item("i love my dog".split(), [])
    for i, key in enumerate(("i_love_my_name_is_hal", "i_love_my_dog", "my_name_is_hal", "i_love_my_closed")):
        xs[key]["printed"] = REF_OUT[49 + i]
        xs[key]["source"]["printed"] = "ref2.stdout:%d" % (50 + i)
    check("tiny: X fixture values are 1, 0, 0, 1, 0, undefined, 1, undefined",
          [xs[k]["result"]["value"] for k in ("i_love_my_name_is_hal", "i_love_my_dog", "my_name_is_hal", "i_love_my_closed",
                                              "i_love_my_open_end", "i_love_zebra", "empty_reply_closed", "empty_reply_both_open")]
          == [1, 0, 0, 1, 0, None, 1, None])
    items["X"] = {"cases": xs, "source": {"cases": "each case carries its own source"}}
    CONVENTIONS.append({
        "topic": "X and the boundary symbols",
        "oracle": "ref2.min_switches, ref2.min_switches_dp, R3.X_greedy, R3.X_brute_assign and R3.X_brute_cuts always "
                  "score START words END.",
        "build_spec": "S13.1, S13.6: START is left off when the backward end was cut, END when the forward end was cut.",
        "fixture": "X items with an open end give result (adapt:X), oracle_closed (the oracles' value) and "
                   "exact_searches (two searches over the open sequence)."})
    return {"about": "The worked example of the proposal's section 3.5 and BUILD_SPEC S21: four seed lines.", "items": items}


def group_overlap():
    cp = Corpus([(SEED_CLS, "a b c d e"), (SEED_CLS, "x b c d y")])
    items = {"corpus": cp.describe()}
    en = [enum_item(cp, None, tau, 40) for tau in TAUS]
    items["start_walks"] = {"rows": en, "source": {"rows": "each row carries its own source"}}
    four = {tuple(o["words"]): o["p"] for o in en[0]["outcomes"]}
    check("overlap: at tau 0 the four replies each have probability 1/4",
          four == {tuple(s.split()): "1/4" for s in ("a b c d e", "a b c d y", "x b c d e", "x b c d y")})
    check("overlap: ref2 prints P(a b c d y) = 0.25 and X = 1", REF_OUT[53].startswith("overlap example: P(a b c d y) at tau 0 = 0.25  min switches (1, ['y']) dp 1"))
    items["a_b_c_d_y_tau_0"] = reply_item(cp, "a b c d y".split(), None, Fraction(0))
    items["a_b_c_d_y_tau_0"]["printed"] = REF_OUT[53]
    items["a_b_c_d_y_tau_0"]["source"]["printed"] = "ref2.stdout:54"
    items["a_b_c_d_y_tau_1"] = reply_item(cp, "a b c d y".split(), None, Fraction(1))
    return {"about": "Two seed lines that share 'b c d' (the outside review's example). A spliced reply with X = 1 and footprint 0 at tau 0.",
            "items": items}


def group_mixed():
    cp = Corpus([(SEED_CLS, "a b z"), (HEARD_CLS, "d b c")])
    items = {"corpus": cp.describe()}
    w = "a b c".split()
    items["X_over_seed_only"] = x_item(w, cp.seed_sources, label="seed lines only")
    items["X_over_seed_and_heard"] = x_item(w, cp.seed_sources + cp.heard_sources, label="seed and partner:human lines")
    items["X_over_seed_and_heard"]["printed"] = REF_OUT[55]
    items["X_over_seed_and_heard"]["source"]["printed"] = "ref2.stdout:56"
    check("mixed: seed-only is undefined with missing [c]; seed + heard is 1",
          items["X_over_seed_only"]["result"]["reason"] == "missing_symbols" and items["X_over_seed_only"]["result"]["missing"] == ["c"]
          and items["X_over_seed_and_heard"]["result"]["value"] == 1)
    sup = [[l, p] for l, p in cp.voice.holds["b"]]
    check("mixed: seed b voice positions equal ref2's printed [('v1', 2)]", sup == [["E00000000", 2]] and "[('v1', 2)]" in REF_OUT[56])
    items["seed_b_voice_positions"] = {"support": sup, "printed": REF_OUT[56],
                                       "source": {"support": "R3.ClassTables voice.holds['b'] (= src_0((), b) of the forward table)",
                                                  "printed": "ref2.stdout:57 (ref2 names the voice line 'v1')"}}
    cp2 = Corpus([(SEED_CLS, "a b c"), (HEARD_CLS, "a b c")])
    items["same_line_in_two_classes"] = {
        "corpus": cp2.describe(),
        "X_over_seed_and_heard": x_item(w, cp2.seed_sources + cp2.heard_sources, label="seed and partner:human lines"),
        "X_over_seed_only": x_item(w, cp2.seed_sources, label="seed lines only"),
        "whole_line": whole_line(cp2, w),
        "source": {"whole_line": "adapt:whole_line"}}
    check("mixed: the same line in two classes gives one run held by both",
          items["same_line_in_two_classes"]["X_over_seed_and_heard"]["result"]["runs"][0]["holders"]
          == [["E00000000", 0, SEED_CLS], ["E00000001", 0, HEARD_CLS]])
    items["out_of_scope_note"] = {
        "text": "ref2 also prints P(a b c | seed b, tau 0, beta 1) = 0.25 for this example (ref2.stdout:55). That value "
                "needs borrowing (beta > 0) and is not a fixture of the core (BUILD_SPEC S1.5).",
        "source": {"text": "hand"}}
    return {"about": "The mixed example: voice 'a b z', heard 'd b c', words 'a b c'. Only the X values are in scope; "
                     "min_switches takes any source set (S13.2).", "items": items}


def group_guard():
    items = {}
    g7 = Corpus([(SEED_CLS, "a b c d e f g")])
    items["line_a_to_g"] = {"corpus": g7.describe(), "source": {"corpus": "see the corpus item"}}
    en = enum_item(g7, None, Fraction(0), 4)
    check("guard: from START at maxlen 4 the only outcome is 'a b c d', cut forward, probability 1",
          [(o["words"], o["cut_fwd"], o["p"]) for o in en["outcomes"]] == [("a b c d".split(), True, "1/1")])
    it = reply_item(g7, "a b c d".split(), None, Fraction(0), maxlen=4)
    t = restore_spec(g7, "a b c d".split(), cut_fwd=True)
    it["surface"] = {"text": t[0], "fallbacks": t[1], "from_heard": t[2],
                     "derivation": "The line is 'a b c d e f g'. Slot 0 (START, a) has the voice separator ''; the three inner "
                                   "pairs have ' '; every word has its lower-case form. Slot 4 is the forward end the guard "
                                   "cut: it is not looked up, gets '' and is listed as a fallback (S14.6)."}
    it["source"]["surface"] = "hand rule S14 (restore_spec in scripts/fixtures_build.py); see groups.surface"
    it["enumeration"] = en
    items["start_maxlen_4"] = it
    en = enum_item(g7, "d", Fraction(0), 2)
    check("guard: seed d at maxlen 2 gives only 'b c d e f', both ends cut, probability 1",
          [(o["words"], o["cut_fwd"], o["cut_bwd"], o["p"]) for o in en["outcomes"]] == [("b c d e f".split(), True, True, "1/1")])
    it = reply_item(g7, "b c d e f".split(), 3, Fraction(0), maxlen=2)
    t = restore_spec(g7, "b c d e f".split(), cut_fwd=True, cut_bwd=True)
    it["surface"] = {"text": t[0], "fallbacks": t[1], "from_heard": t[2],
                     "derivation": "The four inner pairs have the voice separator ' '. Slots 0 and 5 are the two ends the "
                                   "guard cut: neither is looked up, each gets '' and is listed as a fallback (S14.6)."}
    it["source"]["surface"] = "hand rule S14 (restore_spec in scripts/fixtures_build.py); see groups.surface"
    it["enumeration"] = en
    items["seed_d_maxlen_2"] = it
    check("guard: closed scoring would give 1 and 2; open scoring gives 0 and 0",
          items["start_maxlen_4"]["X_seed"]["result"]["value"] == 0 and items["start_maxlen_4"]["X_seed"].get("closed_value") == 1
          and items["seed_d_maxlen_2"]["X_seed"]["result"]["value"] == 0 and items["seed_d_maxlen_2"]["X_seed"].get("closed_value") == 2)

    aba = Corpus([(SEED_CLS, "a b a")])
    items["line_a_b_a"] = {"corpus": aba.describe(), "source": {"corpus": "see the corpus item"}}
    en = enum_item(aba, None, Fraction(1), 4)
    check("guard: 'a b a' at tau 1, maxlen 4: a b a 9/16, a 1/4, cut a b a b 3/16",
          {(tuple(o["words"]), o["cut_fwd"]): o["p"] for o in en["outcomes"]}
          == {(("a", "b", "a"), False): "9/16", (("a",), False): "1/4", (("a", "b", "a", "b"), True): "3/16"})
    items["a_b_a_tau_1_maxlen_4"] = {"source": {"all": "each part carries its own source"}, "enumeration": en,
                                     "a_b_a": reply_item(aba, "a b a".split(), None, Fraction(1), maxlen=4),
                                     "a": reply_item(aba, ["a"], None, Fraction(1), maxlen=4),
                                     "a_b_a_b_cut": reply_item(aba, "a b a b".split(), None, Fraction(1), maxlen=4)}
    t = restore_spec(aba, "a b a b".split(), cut_fwd=True)
    items["a_b_a_tau_1_maxlen_4"]["a_b_a_b_cut"]["surface"] = {
        "text": t[0], "fallbacks": t[1], "from_heard": t[2],
        "derivation": "The pairs (a, b) and (b, a) have the voice separator ' '. Slot 4 is the cut forward end: '' and a fallback (S14.6)."}
    items["a_b_a_tau_1_maxlen_4"]["a_b_a_b_cut"]["source"]["surface"] = "hand rule S14 (restore_spec)"
    check("guard: X of a b a, a, a b a b (open) is 0, 1, 1 and the closed value of the cut reply is 2",
          [items["a_b_a_tau_1_maxlen_4"][k]["X_seed"]["result"]["value"] for k in ("a_b_a", "a", "a_b_a_b_cut")] == [0, 1, 1]
          and items["a_b_a_tau_1_maxlen_4"]["a_b_a_b_cut"]["X_seed"]["closed_value"] == 2)

    # a line of exactly maxlen words: the cut reply equals a whole line (triage T13, T15; S10.14)
    l4 = Corpus([(SEED_CLS, "a b c d")])
    it = reply_item(l4, "a b c d".split(), None, Fraction(0), maxlen=4)
    it["corpus"] = l4.describe()
    it["enumeration"] = enum_item(l4, None, Fraction(0), 4)
    it["note"] = ("A seed line with exactly maxlen words. The walk draws its four words and is cut before END. "
                  "whole_line.seed is true (the flag is taken on the word sequence, S12.8) while cut.fwd is true; "
                  "X is 0 with the end open; exact_prob of the uncut reply is 0 (S10.15).")
    ep, _ = exact_prob_spec(l4, "a b c d".split(), None, Fraction(0), 4)
    it["exact_prob_uncut"] = {"value": fs(ep), "oracle_without_guard": r3_exact_prob(l4, "a b c d".split(), None, Fraction(0))}
    it["source"]["exact_prob_uncut"] = "adapt:exact_prob at maxlen 4; R3.exact_prob has no length guard"
    check("guard: whole-line flag true on a cut reply; exact_prob 0 at the guard", it["whole_line"]["seed"] and it["cut"]["fwd"] and ep == 0)
    check("guard: the line 'a b c d' at maxlen 4 from START at tau 0: one leaf, mass 1, cut forward, X = 0 with the end open",
          it["enumeration"]["leaves"] == 1
          and [(o["words"], o["cut_fwd"], o["cut_bwd"], o["p"], o["X"]) for o in it["enumeration"]["outcomes"]]
          == [("a b c d".split(), True, False, "1/1", 0)]
          and it["X_seed"]["result"]["value"] == 0 and it["X_seed"]["result"]["open_end"] is True)
    it["what_a_wrong_guard_gives"] = (
        "This item tells the guard of S10.7 from a guard that draws first. S10.7 tests the length before each draw, so "
        "after four words the walk is cut and END is never drawn: cut_fwd true, exact_prob of the uncut reply 0. A guard "
        "that draws first would draw END (the only candidate after 'c d') and give 'a b c d' uncut with probability 1.")
    it["source"]["what_a_wrong_guard_gives"] = "hand: S10.7, S10.8; the oracle value in exact_prob_uncut is that of a walk with no guard"
    items["line_of_exactly_maxlen_words"] = it

    # T2: exact_prob with a guard, against the oracle that has none
    rows = []
    for seed in (None, "a", "b"):
        for tau in (Fraction(0), Fraction(1, 2), Fraction(1)):
            rows.append(enum_item(aba, seed, tau, 3))
    pa, pb = seed_item(aba, "a"), seed_item(aba, "b")
    check("guard: on the one line 'a b a' the partner lines 'a' and 'b' each give one candidate of weight 0, reason uniform_all_zero",
          pa["candidates"] == [["a", 0, 1]] and pb["candidates"] == [["b", 0, 1]]
          and pa["reason"] == pb["reason"] == "uniform_all_zero" and pa["seed_draws"] == pb["seed_draws"] == 1)
    items["a_b_a_maxlen_3_all_starts"] = {
        "rows": rows, "source": {"rows": "each row carries its own source", "partner_lines": "each seed item carries its own source"},
        "maxlen": 3,
        "partner_lines": {"a": pa, "b": pb},
        "partner_lines_note": "The rows with seed 'a' and seed 'b' are reached with the partner lines 'a' and 'b' (PREREG C3 "
                              "inputs b1). Each has one candidate; N = 1 and df = 1, so its w_int is 0 and it is drawn with "
                              "weight 1 (S9.5), with one draw consumed (S9.7).",
        "note": "Triage T2 on the loop corpus 'a b a' at a guard of 3. An outcome with reaches_guard true has a split "
                "in which one half has 3 words or more; the oracle's exact_prob (no guard) also counts that split, so "
                "the two differ there and such replies are left out of the oracle comparison."}
    diff = [o for r in rows for o in r["outcomes"]
            if o.get("reaches_guard") and abs(float(Fraction(o["p"])) - o["oracle_exact_prob"]) > 1e-12]
    check("guard: at least one reply shows the guarded and unguarded exact_prob differ", len(diff) >= 1)
    CONVENTIONS.append({
        "topic": "exact probability and the length guard",
        "oracle": "R3 core.exact_prob has no maxlen. It sums over every position of the seed word.",
        "build_spec": "S10.15: a split in which a half has maxlen words or more is a cut walk and is dropped.",
        "fixture": "guard_cuts.a_b_a_maxlen_3_all_starts (reaches_guard, p, oracle_exact_prob); "
                   "guard_cuts.line_of_exactly_maxlen_words.exact_prob_uncut."})
    return {"about": "Replies the length guard cut: closed scoring (the oracles) against open scoring (BUILD_SPEC), "
                     "cut flags per direction, H scope, boundary fallbacks.", "items": items}


def group_edge(tiny4):
    items = {}
    cp = Corpus([(SEED_CLS, "b x"), (SEED_CLS, "y c"), (SEED_CLS, "a b c d")])
    it = reply_item(cp, "b c".split(), None, Fraction(1))
    it["corpus"] = cp.describe()
    it["enumeration_from_START_tau_1"] = enum_item(cp, None, Fraction(1), 40)
    check("edge: 'b c' has probability 1/48 and X = 1", it["exact_prob"]["value"] == "1/48" and it["X_seed"]["result"]["value"] == 1)
    items["b_c_boundary_switches"] = it
    cp = Corpus([(SEED_CLS, "a b a c")])
    it = reply_item(cp, "a c".split(), None, Fraction(1))
    it["corpus"] = cp.describe()
    it["enumeration_from_START_tau_1"] = enum_item(cp, None, Fraction(1), 5)
    it["enumeration_note"] = ("The line 'a b a c' has a loop (a, b, a, b, ...), so the enumeration is given at maxlen 5, "
                              "the smallest guard at which the whole line can come out uncut. 'a c' has probability 1/4 at "
                              "any maxlen of 3 or more.")
    check("edge: 'a c' has probability 1/4 and X = 1", it["exact_prob"]["value"] == "1/4" and it["X_seed"]["result"]["value"] == 1)
    items["a_c_jump_within_one_line"] = it
    cp = Corpus([(SEED_CLS, "a b c"), (SEED_CLS, "x c e"), (HEARD_CLS, "a b c e")])
    it = reply_item(cp, "a b c e".split(), None, Fraction(1))
    it["corpus"] = cp.describe()
    it["X_over_seed_and_heard"] = x_item("a b c e".split(), cp.seed_sources + cp.heard_sources, label="seed and partner:human lines")
    it["enumeration_from_START_tau_1"] = enum_item(cp, None, Fraction(1), 40)
    it["enumeration_note"] = ("'a b c e' has four words. It comes out uncut only at a maxlen of 5 or more; at maxlen 3 or 4 "
                              "the walk is cut first and the uncut probability is 0 (S10.15).")
    ep3, _ = exact_prob_spec(cp, "a b c e".split(), None, Fraction(1), 3)
    check("edge: at maxlen 3 the uncut probability of 'a b c e' is 0", ep3 == 0)
    it["exact_prob_at_maxlen_3"] = fs(ep3)
    it["source"]["exact_prob_at_maxlen_3"] = "adapt:exact_prob"
    check("edge: 'a b c e' has probability 1/8, X over seed 1, whole_line seed false and heard true, X over seed + heard 0",
          it["exact_prob"]["value"] == "1/8" and it["X_seed"]["result"]["value"] == 1
          and it["whole_line"] == {"seed": False, "self": False, "heard": True}
          and it["X_over_seed_and_heard"]["result"]["value"] == 0)
    items["a_b_c_e_equals_a_heard_line"] = it
    items["empty_reply"] = {"see": "groups.tiny.items.X.cases.empty_reply_closed (X = 1, runs START / END)", "source": {"see": "pointer"}}
    items["unknown_word"] = {"see": "groups.tiny.items.X.cases.i_love_zebra (undefined, missing [zebra])", "source": {"see": "pointer"}}
    return {"about": "The five edge cases: boundary switches, a jump inside one line, a reply equal to a heard line, "
                     "the empty reply and an unknown word (the last two are in the tiny group). Each enumeration states "
                     "the maxlen it was made at in its own 'maxlen' key: 40 for 'b x' / 'y c' / 'a b c d', 5 for "
                     "'a b a c', 40 for 'a b c' / 'x c e'. A check that uses one of them must use that maxlen.",
            "items": items}


def group_seed(tiny8):
    cp = tiny8
    items = {"corpus": cp.describe()}
    items["corpus"]["note"] = ("The eight lines of the worked example logged as cue 1, reply 1, cue 2, reply 2, ... with "
                               "learn = now. Cues are partner:human, replies are seed. N = 8.")
    check("seed: N is 8 and ref2's relevance block prints the same N", cp.N == 8 and REF_OUT[22].startswith("--- before: N 8,"))
    a = seed_item(cp, "do you like birds")
    en = [enum_item(cp, "like", tau, 40) for tau in TAUS]
    check("seed: seed 'like' gives 'i like green tea' with probability 1 at every tau",
          all([(o["words"], o["p"]) for o in e["outcomes"]] == [("i like green tea".split(), "1/1")] for e in en))
    check("seed: idf(like) = ln(9/5) prints as 0.588 in ref2 (Part B idf line)", "'like': 0.588" in REF_OUT[23] and round(a["oracle_seed_weights"][0][1], 6) == 0.587787)
    a["walks_from_seed_like"] = en
    a["printed_idf"] = REF_OUT[23]
    a["source"]["printed_idf"] = "ref2.stdout:24 (ref2's Rel.idf, the same formula, printed to 3 places)"
    a["reply_i_like_green_tea_tau_0"] = reply_item(cp, "i like green tea".split(), 2, Fraction(0))
    items["do_you_like_birds"] = a

    b = seed_item(cp, "dogs")
    b["walks_from_START"] = [enum_item(cp, None, tau, 40) for tau in TAUS]
    check("seed: 'dogs' gives no seed; from START at tau 0 each seed line has probability 1/4",
          b["reason"] == "no_voice_word" and
          {tuple(o["words"]): o["p"] for o in b["walks_from_START"][0]["outcomes"]} == {tuple(s.split()): "1/4" for s in TINY_REPLIES})
    items["dogs"] = b

    c = seed_item(cp, "my dog")
    check("seed: 'my dog' weights round to 0.810930 and 1.504077; P(seed = dog) rounds to 0.649707",
          [round(x[1], 6) for x in c["oracle_seed_weights"]] == [1.504077, 0.81093] and round(c["P_seed"][0][2], 6) == 0.649707)
    items["my_dog"] = c
    d = seed_item(cp, "my my dog")
    check("seed: a repeated partner word gives one candidate", d["candidates"] == c["candidates"])
    items["my_my_dog_repeated_word"] = d
    e = seed_item(cp, "")
    items["wordless_empty_string"] = e
    e2 = seed_item(cp, "...")
    items["wordless_dots"] = e2
    f = seed_item(cp, "i love my dog")
    items["i_love_my_dog_four_candidates"] = f

    one = Corpus([(SEED_CLS, "a b")])
    g = seed_item(one, "a b")
    g["corpus"] = one.describe()
    g["walks"] = [enum_item(one, s, Fraction(1), 40) for s in ("a", "b")]
    check("seed: single line 'a b', input 'a b': both weights 0, uniform; either seed gives 'a b'",
          g["reason"] == "uniform_all_zero" and [x[1] for x in g["candidates"]] == [0, 0]
          and all([(o["words"], o["p"]) for o in e_["outcomes"]] == [(["a", "b"], "1/1")] for e_ in g["walks"]))
    items["single_line_a_b_uniform"] = g

    h = reply_item(cp, "i love my dog".split(), 4, Fraction(0))
    h1 = reply_item(cp, "i love my dog".split(), 4, Fraction(1))
    fr = [r for r in h["rows"] if r["dir"] == "fwd"]
    br = [r for r in h["rows"] if r["dir"] == "bwd"]
    first_bwd = max(br, key=lambda r: r["i"])
    check("seed: seed 'dog' has an empty forward half: END is first_fwd at depth 1; the first backward row is 'my' "
          "with context (END, dog) at depth 2",
          len(fr) == 1 and fr[0]["sym"] == END and fr[0]["first_fwd"] and fr[0]["depth"] == 1
          and first_bwd["sym"] == "my" and first_bwd["ctx"] == [END, "dog"] and first_bwd["depth"] == 2)
    items["seed_dog_empty_forward_half"] = {"tau_0": h, "tau_1": h1,
                                            "source": {"all": "see the two reply items"}}
    items["mode_none"] = {
        "text": "In seed mode 'none' the partner line is not consulted: reason mode_none, candidates [], no seed draw, "
                "walk from START (S9.8). The outcome distribution is the START enumeration (groups.tiny.items.enumerations, "
                "rows with seed null).",
        "source": {"text": "hand: S9.8; no oracle has seed modes"}}
    CONVENTIONS.append({
        "topic": "seed weights",
        "oracle": "walks.seed_weights returns float weights ln((N+1)/(df+1)) in partner-line order and draws with "
                  "rng.choices; when their sum is 0 it draws with rng.choice.",
        "build_spec": "S9.1, S9.3: candidates sorted by word; w_int = floor(idf * 2**32 + 0.5); the draw is exact over "
                      "the integers; if every w_int is 0 each candidate gets weight 1.",
        "fixture": "seed_rule items give oracle_seed_weights, candidates (integer form), P_seed and "
                   "oracle_P_seed_from_float_weights. The two probabilities differ below 1e-9."})
    return {"about": "Seed-rule cases (S9) on the worked example with its four cues learned as partner:human.", "items": items}


def group_surface():
    items = {}

    def case(name, log, words, cut_fwd=False, cut_bwd=False, derivation=""):
        cp = Corpus(log)
        t = restore_spec(cp, words, cut_fwd, cut_bwd)
        cs, sp = surface_tables(cp)
        items[name] = {
            "log": [list(r) for r in cp.log], "words": list(words), "cut": {"fwd": cut_fwd, "bwd": cut_bwd},
            "text": t[0], "fallbacks": t[1], "from_heard": t[2],
            "case_rows": sorted([cls, w, f, e[0], e[1], e[2]] for cls in cs for w in cs[cls] for f, e in cs[cls][w].items()),
            "sep_rows": sorted([cls, a, b, s, e[0], e[1], e[2]] for cls in sp for (a, b) in sp[cls] for s, e in sp[cls][(a, b)].items()),
            "derivation": derivation,
            "source": {"text": "hand (S14); recomputed by restore_spec in scripts/fixtures_build.py",
                       "fallbacks": "hand rule S14.5, S14.6 (restore_spec)", "from_heard": "hand rule S14.3 (restore_spec)",
                       "case_rows": "hand rule S4.7, S4.9", "sep_rows": "hand rule S4.8, S4.9"}}
        return items[name]

    it = case("most_frequent_form", [(SEED_CLS, "HAL"), (SEED_CLS, "Hal"), (SEED_CLS, "HAL"), (SEED_CLS, "HAL")], ["hal"],
              derivation="CASE[hal] = {HAL: 3 (first seen E00000000), Hal: 1 (first seen E00000001)}. The highest count wins: 'HAL' (S14.4).")
    check("surface: {HAL: 3, Hal: 1} restores HAL", it["text"] == "HAL")
    it = case("tie_goes_to_first_seen", [(SEED_CLS, "Hal"), (SEED_CLS, "HAL")], ["hal"],
              derivation="CASE[hal] = {Hal: 1 (E00000000), HAL: 1 (E00000001)}. A 1-1 tie; the form first seen in log order wins: 'Hal' (S14.4).")
    check("surface: a 1-1 tie restores the first seen", it["text"] == "Hal")
    it = case("most_frequent_separator",
              [(SEED_CLS, "hello, there")] + [(SEED_CLS, "hello there")] * 5, ["hello", "there"],
              derivation="SEP[(hello, there)] = {', ': 1 (first seen E00000000), ' ': 5}. The count decides before first-seen: ' '.")
    check("surface: {' ': 5, ', ': 1} restores one space", it["text"] == "hello there")
    it = case("voice_entry_wins_over_more_frequent_heard",
              [(SEED_CLS, "hello there")] + [(HEARD_CLS, "Hello, there")] * 3, ["hello", "there"],
              derivation="Voice has every word and pair once; heard has other forms three times. Voice is looked up first "
                         "and counts are never added across classes (S14.3): 'hello there', from_heard empty.")
    check("surface: the voice entry wins", it["text"] == "hello there" and it["from_heard"] == [])
    it = case("heard_serves_what_voice_lacks", [(SEED_CLS, "hello there"), (HEARD_CLS, "Good day!")], ["good", "day"],
              derivation="Neither word and none of the three pairs has a voice entry; all five items are served by heard: "
                         "'Good day!'. Not reachable by a beta = 0 walk; it tests restore() on a given word sequence.")
    check("surface: heard serves an entry the voice lacks", it["text"] == "Good day!" and len(it["from_heard"]) == 5)
    it = case("fallback_when_no_table_has_it", [], ["zebra", "dog"],
              derivation="No table has any entry. Words are written as they are, the inner pair gets one space, the two "
                         "boundaries get nothing (S14.5): 'zebra dog' with five fallbacks.")
    check("surface: the fallback text is 'zebra dog'", it["text"] == "zebra dog" and len(it["fallbacks"]) == 5)
    it = case("boundary_separators", [(SEED_CLS, "  Hello, World!  ")], ["hello", "world"],
              derivation="SEP holds (START, hello) -> '  ', (hello, world) -> ', ', (world, END) -> '!  '. Restoring gives the line back exactly.")
    check("surface: boundary separators are restored", it["text"] == "  Hello, World!  ")
    it = case("cut_boundaries_are_not_looked_up", [(SEED_CLS, "  Hello, World!  ")], ["hello", "world"], True, True,
              derivation="With both ends cut, slots 0 and 2 are not looked up: separator '' and a fallback each (S14.6). 'Hello, World'.")
    check("surface: cut boundaries give '' and are listed", it["text"] == "Hello, World" and it["fallbacks"] == [["sep", 0], ["sep", 2]])
    w = "\u0130stanbul".lower()
    it = case("capital_i_with_dot_round_trip", [(SEED_CLS, "\u0130stanbul")], [w],
              derivation="The word is 'i' + U+0307 + 'stanbul'. CASE has its form, so restoring gives the original text, and "
                         "intake of that text gives the same word (S14.8, S14.9, triage T14).")
    it["intake_of_text"] = list(intake_spec(it["text"])[1])
    check("surface: U+0130 round trip", it["text"] == "\u0130stanbul" and it["intake_of_text"] == [w])
    it = case("capital_i_with_dot_forced_fallback", [], [w],
              derivation="With no table entry the word itself is written. Intake of that text splits at U+0307 and gives "
                         "two words, 'i' and 'stanbul' (S14.9): the one known case where intake(text).words != words.")
    it["intake_of_text"] = list(intake_spec(it["text"])[1])
    check("surface: U+0130 forced fallback re-reads as two words", it["intake_of_text"] == ["i", "stanbul"] and it["text"] == w)
    items["empty_word_sequence"] = {"words": [], "text": "", "fallbacks": [], "from_heard": [],
                                    "derivation": "S14.10: an empty word sequence restores to '' with no fallback.",
                                    "source": {"text": "hand (S14.10)", "fallbacks": "hand (S14.10)", "from_heard": "hand (S14.10)"}}
    return {"about": "Surface restoration (S14) and the surface tables (S4.7 to S4.9). No oracle restores text, so every "
                     "value is a hand value; the script recomputes each with a few lines written from the spec text.",
            "assumptions": ["Order and form of 'fallbacks' and 'from_heard' follow BUILD_SPEC S14.5."],
            "row_layouts": {"case_rows": "[class, word, form, count, first_lid, first_index] (S6.2)",
                            "sep_rows": "[class, a, b, separator, count, first_lid, first_slot] (S6.2)"},
            "items": items}


def group_canonical(tiny4, tiny8):
    items = {}
    yes = Corpus([(SEED_CLS, "Yes.")])
    for name, cp, full in (("one_line_Yes", yes, True), ("tiny_four_replies", tiny4, False), ("tiny_eight_lines", tiny8, False)):
        obj = canonical_obj(cp)
        b = canonical_bytes(obj)
        it = {"log": [list(r) for r in cp.log], "bytes": len(b), "sha256": sha256_hex(b),
              "rows": {k: (len(v) if isinstance(v, list) else None) for k, v in obj.items() if isinstance(v, list)},
              "source": {"sha256": "adapt:canonical (S6.1, S6.2). cells and totals: R3.ClassTables. N, df, learned, lines: "
                                   "adapt:N_df. case, sep: hand rule S4.7 to S4.9. said is empty (no own line).",
                         "bytes": "adapt:canonical", "rows": "adapt:canonical (row counts)"}}
        if full:
            it["text"] = b.decode("utf-8")
            it["object"] = obj
            it["source"]["text"] = "adapt:canonical"
            it["source"]["object"] = "adapt:canonical"
        items[name] = it
    cells = {(r[1], r[2], tuple(r[3]), r[4]): r[5] for r in canonical_obj(yes)["cells"]}
    want = {("fwd", 0, (), "yes"), ("fwd", 0, (), END), ("fwd", 1, (START,), "yes"), ("fwd", 1, ("yes",), END),
            ("fwd", 2, (START, "yes"), END), ("bwd", 0, (), "yes"), ("bwd", 0, (), START), ("bwd", 1, (END,), "yes"),
            ("bwd", 1, ("yes",), START), ("bwd", 2, (END, "yes"), START)}
    check("canonical: the one-word line has exactly the ten cells of S5.10, each with count 1",
          set(cells) == want and set(cells.values()) == {1})
    return {"about": "The canonical byte form of the tables (S6) for three small logs. The one-line log is given in full; "
                     "the other two by length and sha256.", "items": items}


def group_c6():
    order, humans, llms, wordless = [], 0, 0, 0
    literal = ["", "...", "?!", "   ", "\u2014 \u2014"]
    for k in range(225):
        j = k % 45
        if j == 44:
            order.append({"k": k, "class": HEARD_CLS, "text_from": "wordless", "index": wordless})
            wordless += 1
        elif j in (10, 21, 32, 43):
            order.append({"k": k, "class": LLM_CLS, "text_from": "cue_row", "index": 200 + llms})
            llms += 1
        else:
            order.append({"k": k, "class": HEARD_CLS, "text_from": "cue_row", "index": humans})
            humans += 1
    check("C6: the session has 200 partner:human cue lines, 20 partner:llm lines and 5 wordless lines",
          (humans, llms, wordless) == (200, 20, 5))
    check("C6: every wordless literal has no word", all(not intake_spec(t)[1] for t in literal))
    items = {
        "session_a": {
            "corpus": "S (the 349-line seed), taken in by corpus intake before the session: events E00000000 to E00000348",
            "cue_file": "corpus/pool_cues_v1.jsonl; row r is its r-th line counting from 0; the text is that row's 'text' key; "
                        "the row's own 'class' key is not used",
            "rule": ["The session has 225 scripted entries, k = 0 to 224, in 5 blocks of 45. Let j = k mod 45.",
                     "j = 44: a wordless line, class partner:human. Block number k // 45 picks the literal from wordless_literals.",
                     "j in (10, 21, 32, 43): class partner:llm. These 20 entries take cue rows 200 to 219 in order.",
                     "every other j: class partner:human. These 200 entries take cue rows 0 to 199 in order.",
                     "Every entry has session 'c6a' and turn = k.",
                     "Each entry is one scripted step (S16.3): two log events, the partner line then the reply."],
            "wordless_literals": literal,
            "wordless_code_points": [["U+%04X" % ord(ch) for ch in t] for t in literal],
            "entries": [[e["k"], e["class"], e["text_from"], e["index"]] for e in order],
            "entry_layout": "[k, class, 'cue_row' or 'wordless', cue row number or index into wordless_literals]",
            "counts": {"partner:human from cue rows": humans, "partner:llm from cue rows": llms, "wordless literals": wordless,
                       "entries": 225, "log events after the session": 349 + 450},
            "cue_rows_needed": [0, 219],
            "note": "A cue row may itself have no word (the pool has a few such texts). The counts above are counts of "
                    "entries by kind, not of wordless texts.",
            "source": {"all": "hand: literal inputs chosen in scripts/fixtures_build.py (triage T11). Sizes 200 / 20 / 5 are "
                              "the planner's (DESIGN_PLANNER section 4, C6)."}},
        "prefixes_b": {
            "event_counts": [349, 350, 439, 620, 798],
            "derivation": ["349: the corpus alone (349 seed lines, no session event).",
                           "350: one event more. The partner line of entry 0 is logged and not answered; it must not be learned (S3.9).",
                           "439 = 349 + 2 * 45: the first block is complete; its last entry is a wordless line, answered.",
                           "620 = 349 + 2 * 135 + 1: the partner line of entry 135 is logged and not answered.",
                           "798 = 349 + 2 * 224 + 1: the last partner line (wordless) is logged and not answered."],
            "source": {"event_counts": "hand: arithmetic above; five prefixes as the planner asks (C6 b)"}},
        "child_c": {
            "rule": ["Each child process, for each tau of the grid (0/1, 1/2, 1/1) in that order: a fresh run folder; corpus "
                     "intake of S; then 500 scripted steps.",
                     "Step k (0 to 499) uses cue row k of corpus/pool_cues_v1.jsonl, class partner:human, session 'c6c', turn k.",
                     "seed_mode input_word, maxlen 40."],
            "cue_rows_needed": [0, 499],
            "source": {"rule": "hand: literal inputs (triage T11). 500 turns per tau is the planner's size (C6 c)."}},
        "requirement_on_the_cue_file": {
            "text": "corpus/pool_cues_v1.jsonl must have at least 1,000 rows (the walk set uses its first 1,000). "
                    "scripts/build_pool_sample.py stops if it has fewer (its rule B11).",
            "source": {"text": "hand: follows from the row ranges above and DESIGN_PLANNER section 4 (cues)"}},
    }
    return {"about": "Check C6. The literal session script, the prefix points and the child-process script. Cue lines are named "
                     "by their row number in corpus/pool_cues_v1.jsonl, the file that step 0c builds.", "items": items}


def group_c8(tiny4, tiny8):
    items = {}
    no_voice = {
        "log": [], "script": [["hello there", HEARD_CLS]], "settings": {"tau": [1, 1], "seed_mode": "input_word", "maxlen": 40},
        "expected_record": {"status": "no_voice", "words": [], "text": "",
                            "seed": {"word": None, "reason": "no_voice", "candidates": [], "N": 0},
                            "rows": [], "footprint": 0, "depth1_total": 0, "cut": {"fwd": False, "bwd": False},
                            "X": {"seed": x_spec([], [])}, "whole_line": {"seed": False, "self": False, "heard": False},
                            "H": None, "surface": {"fallbacks": [], "from_heard": []}, "rng_draws": 0},
        "expected_log_after": [["E00000000", HEARD_CLS, "on_answer", None, None, "hello there"],
                               ["E00000001", "self", "never", "E00000000", "no_voice", ""]],
        "log_layout": "[event_id, class, learn, answers, status, text]",
        "expected_tables_after": {"N": 1, "learned": ["E00000000"], "df": [["hello", 1], ["there", 1]],
                                  "said": [], "seed_lines": 0, "partner:human_lines": 1},
        "derivation": "S10.2: no seed line is learned, so there is no walk. S15.4 gives every field of the record. S16.4: "
                      "the reply line is logged with empty text and the partner line is learned at step 5, so N becomes 1. "
                      "The reply has no word, so nothing is added to 'said' (S3.9 step 3a).",
        "source": {"all": "hand"}}
    items["empty_corpus"] = no_voice

    yes = Corpus([(SEED_CLS, "Yes.")])
    it = {"corpus": yes.describe(),
          "cells_of_S5_10": [r[:6] for r in canonical_obj(yes)["cells"]],
          "canonical": "groups.canonical_bytes.items.one_line_Yes",
          "partner_yes": seed_item(yes, "yes"),
          "partner_no": seed_item(yes, "no"),
          "walk_seed_yes": [enum_item(yes, "yes", tau, 40) for tau in TAUS],
          "walk_from_START": [enum_item(yes, None, tau, 40) for tau in TAUS],
          "reply_seed_yes": reply_item(yes, ["yes"], 1, Fraction(1)),
          "reply_from_START": reply_item(yes, ["yes"], None, Fraction(1)),
          "restored_text": restore_spec(yes, ["yes"])[0],
          "restored_text_derivation": "CASE[yes] = {Yes: 1}; SEP[(START, yes)] = {'': 1}; SEP[(yes, END)] = {'.': 1}. So 'Yes.' (S14.2 to S14.4).",
          "source": {"cells_of_S5_10": "R3.ClassTables", "restored_text": "hand rule S14 (restore_spec)"}}
    check("C8: 'yes' walks to 'yes' with probability 1 from a seed and from START; X = 0; whole_line.seed true; text 'Yes.'",
          all([(o["words"], o["p"]) for o in e["outcomes"]] == [(["yes"], "1/1")] for e in it["walk_seed_yes"] + it["walk_from_START"])
          and it["reply_seed_yes"]["X_seed"]["result"]["value"] == 0 and it["reply_seed_yes"]["whole_line"]["seed"]
          and it["restored_text"] == "Yes.")
    check("C8: partner 'yes' on the one-line corpus has one candidate of weight 0, reason uniform_all_zero",
          it["partner_yes"]["reason"] == "uniform_all_zero" and it["partner_yes"]["candidates"] == [["yes", 0, 1]])
    it["note"] = ("With N = 1 and df(yes) = 1 the only candidate has w_int = 0, so the reason recorded is uniform_all_zero "
                  "(S9.5), with one draw consumed (S9.7).")
    items["one_word_line"] = it

    two = Corpus([(SEED_CLS, "Hello there!")])
    it = {"corpus": two.describe(),
          "walks": [enum_item(two, s, Fraction(1), 40) for s in (None, "hello", "there")],
          "reply_seed_there": reply_item(two, ["hello", "there"], 2, Fraction(1)),
          "restored_text": restore_spec(two, ["hello", "there"])[0],
          "restored_text_derivation": "CASE gives 'Hello' and 'there'; SEP gives '', ' ' and '!'. So 'Hello there!' (S14.2 to S14.4).",
          "source": {"restored_text": "hand rule S14 (restore_spec)"}}
    check("C8: the two-word line always comes back whole", all([(o["words"], o["p"]) for o in e["outcomes"]] == [(["hello", "there"], "1/1")] for e in it["walks"])
          and it["restored_text"] == "Hello there!")
    items["two_word_line"] = it

    one = Corpus([(SEED_CLS, "My name is HAL.")])
    ow = ["my", "name", "is", "hal"]
    it = {"corpus": one.describe(),
          "walks": [enum_item(one, s_, tau, 40) for s_ in [None] + ow for tau in (Fraction(0), Fraction(1))],
          "reply_from_START": reply_item(one, ow, None, Fraction(1)),
          "restored_text": restore_spec(one, ow)[0],
          "restored_text_derivation": "CASE gives 'My', 'name', 'is', 'HAL'; SEP gives '', ' ', ' ', ' ' and '.'. So 'My name is HAL.' (S14.2 to S14.4).",
          "canonical": {"bytes": len(canonical_bytes(canonical_obj(one))), "sha256": sha256_hex(canonical_bytes(canonical_obj(one)))},
          "source": {"restored_text": "hand rule S14 (restore_spec)", "canonical": "adapt:canonical"}}
    check("C8: a corpus of one line always gives that line back, with its case and separators",
          all([(o["words"], o["p"]) for o in e["outcomes"]] == [(ow, "1/1")] for e in it["walks"])
          and it["restored_text"] == "My name is HAL." and it["reply_from_START"]["X_seed"]["result"]["value"] == 0)
    items["one_line"] = it

    aaa = Corpus([(SEED_CLS, "a a a")])
    it = {"corpus": aaa.describe(),
          "settings": {"maxlen": 4},
          "walks": [enum_item(aaa, s, tau, 4) for s in (None, "a") for tau in (Fraction(0), Fraction(1))],
          "seed_row_support": [[l, p] for l, p in aaa.voice.fwd.src[0][()]["a"]],
          "reply_a_a_a_seed_at_2_tau_1": reply_item(aaa, ["a", "a", "a"], 2, Fraction(1), maxlen=4),
          "reply_a_a_a_a_a_seed_at_1_tau_0_cut_fwd": reply_item(aaa, ["a"] * 5, 1, Fraction(0), maxlen=4),
          "source": {"seed_row_support": "R3.ClassTables fwd.src[0][()]['a'] (every voice position of the word, S12.5, S18.8)"}}
    check("C8: seed 'a' in 'a a a' has three voice positions", it["seed_row_support"] == [["E00000000", 1], ["E00000000", 2], ["E00000000", 3]])
    ep40, sp40 = exact_prob_spec(aaa, ["a", "a", "a"], "a", Fraction(1), 40)
    per = [ref_p_seeded(aaa, ["a", "a", "a"], j, Fraction(1)) for j in range(3)]
    o3 = r3_exact_prob(aaa, ["a", "a", "a"], "a", Fraction(1))
    it["splits_of_a_a_a_seed_a_tau_1"] = {"exact_prob_maxlen_40": fs(ep40), "per_seed_position": sp40,
                                          "ref2_p_seeded_per_position": per, "R3_exact_prob": o3}
    it["source"]["splits_of_a_a_a_seed_a_tau_1"] = ("adapt:exact_prob (value and per-position terms [position, probability]); "
                                                    "ref2.p_seeded (one position each); R3.exact_prob (sum over positions)")
    check("C8: 'a a a' seeded by 'a': the three per-position terms equal ref2.p_seeded and their sum equals R3.exact_prob",
          all(abs(float(Fraction(a[1])) - b) <= 1e-15 for a, b in zip(sp40, per)) and abs(float(ep40) - o3) <= 1e-15
          and abs(sum(per) - o3) <= 1e-15)
    CONVENTIONS.append({
        "topic": "probability of a reply when the seed word occurs more than once",
        "oracle": "ref2.p_seeded takes one seed position and returns that one term. R3 core.exact_prob sums over every position "
                  "of the seed word. Neither has a length guard.",
        "build_spec": "S10.15: the sum over every position of the seed word, dropping a position whose half reaches maxlen.",
        "fixture": "c8_degenerate.line_a_a_a.splits_of_a_a_a_seed_a_tau_1 (three terms, their sum, both oracles)."})
    items["line_a_a_a"] = it

    wl = {"corpus": "groups.tiny.items.corpus (four seed lines)",
          "partner_empty": seed_item(tiny4, ""), "partner_dots": seed_item(tiny4, "..."),
          "partner_question_mark_bang": seed_item(tiny4, "?!"),
          "walk": "groups.tiny.items.enumerations, rows with seed null",
          "derivation": "S9.6, S18.4: no word, so no seed; reason wordless_partner; the walk starts at START. Learning the "
                        "line later changes nothing (S5.9 step 1).",
          "source": {"walk": "pointer"}}
    items["wordless_partner"] = wl
    nv = {"corpus": "groups.tiny.items.corpus (four seed lines)",
          "partner_dogs": seed_item(tiny4, "dogs"), "partner_zebra_crossing": seed_item(tiny4, "Zebra crossing!"),
          "walk": "groups.tiny.items.enumerations, rows with seed null", "source": {"walk": "pointer"}}
    check("C8: 'dogs' and 'Zebra crossing!' have no voice word", nv["partner_dogs"]["reason"] == "no_voice_word" and nv["partner_zebra_crossing"]["reason"] == "no_voice_word")
    items["no_voice_word"] = nv
    items["loop_corpus_maxlen_4"] = {"see": "groups.guard_cuts.items.a_b_a_tau_1_maxlen_4 (corpus 'a b a', tau 1, maxlen 4)", "source": {"see": "pointer"}}

    dup = Corpus([(SEED_CLS, "a b"), (SEED_CLS, "a b")])
    it = {"corpus": dup.describe(), "cells": [r for r in canonical_obj(dup)["cells"] if r[1] == "fwd"],
          "reply_a_b": reply_item(dup, ["a", "b"], None, Fraction(1)),
          "source": {"cells": "R3.ClassTables (forward cells; counts add and both line ids are in every source list)"}}
    check("C8: duplicate lines: counts are 2, both ids hold the run, the walk gives 'a b' with probability 1",
          all(r[5] == 2 and [s[0] for s in r[6]] == ["E00000000", "E00000001"] for r in it["cells"])
          and it["reply_a_b"]["X_seed"]["result"]["runs"][0]["holders"] == [["E00000000", 0, SEED_CLS], ["E00000001", 0, SEED_CLS]]
          and it["reply_a_b"]["exact_prob"]["value"] == "1/1")
    items["duplicate_lines"] = it

    long_words = ["w%d" % (i % 7) for i in range(5000)]
    lw = Corpus([(SEED_CLS, " ".join(long_words))])
    ep, _ = exact_prob_spec(lw, ["w0", "w1"], None, Fraction(0), 40)
    it = {"rule": "One seed line: ' '.join('w%d' % (i % 7) for i in range(5000)). 5,000 words, 7 word types.",
          "line_sha256": sha256_hex(" ".join(long_words).encode("utf-8")), "line_chars": len(" ".join(long_words)),
          "expected": {"N": lw.N, "words": len(lw.words["E00000000"]), "V": lw.voice.fwd.q(0, ()), "n0": lw.voice.fwd.n(0, ()),
                       "forward_cells": sum(len(d) for k in range(3) for d in lw.voice.fwd.c[k].values()),
                       "c2_w0_w1": sorted(lw.voice.fwd.c[2][("w0", "w1")].items()),
                       "P_reply_w0_w1_from_START_tau_0": fs(ep),
                       "oracle_float": r3_exact_prob(lw, ["w0", "w1"], None, Fraction(0))},
          "derivation": "Word i is w(i mod 7), so every word is followed by the next in the cycle, except the last word "
                        "(i = 4999, w1), which is followed by END. The pair (w0, w1) occurs at i = 0, 7, ..., 4998: 715 "
                        "times, 714 followed by w2 and once by END. From START at tau 0: w0 (1), w1 (1), END (1/715).",
          "source": {"expected": "R3.ClassTables for the counts; adapt:exact_prob and R3.exact_prob for the probability"}}
    check("C8: the 5,000-word line: P(w0 w1) = 1/715 from START at tau 0", ep == Fraction(1, 715) and it["expected"]["n0"] == 5001 and it["expected"]["V"] == 8)
    items["line_of_5000_words"] = it

    llm_seed = seed_item(tiny4, "do you like dogs")
    it = {"corpus": "groups.tiny.items.corpus (four seed lines, events E00000000 to E00000003)",
          "script": [["do you like dogs", LLM_CLS]], "settings": {"tau": [0, 1], "seed_mode": "input_word", "maxlen": 40},
          "seed": llm_seed,
          "walk_from_seed_like": enum_item(tiny4, "like", Fraction(0), 40),
          "expected_log_after": [["E00000004", LLM_CLS, "never", None, None, "do you like dogs"],
                                 ["E00000005", "self", "never", "E00000004", "ok", "i like green tea"]],
          "log_layout": "[event_id, class, learn, answers, status, text] (the two events added by the step)",
          "expected_tables_after": {"N": 4, "learned": ["E00000000", "E00000001", "E00000002", "E00000003"],
                                    "partner:human_lines": 0, "said": [["E00000005", ["i", "like", "green", "tea"]]]},
          "derivation": "S16.5, S18.12: the line is logged with learn = never and answered. Its only voice word is 'like' "
                        "(df 1 of N 4), so the seed is 'like' and the reply is 'i like green tea' with probability 1. The "
                        "line enters no table: N, df, learned, lines, cells, case and sep are unchanged. The reply is added "
                        "to 'said' (S3.9 step 3a), and 'said' is part of the canonical bytes (S6.2), so the canonical "
                        "bytes do change by that one row.",
          "source": {"seed": "see the item", "expected_log_after": "hand", "expected_tables_after": "hand"}}
    check("C8: the llm line's seed is 'like' and the reply is 'i like green tea'",
          llm_seed["candidates"] and [c[0] for c in llm_seed["candidates"]] == ["like"]
          and [(o["words"], o["p"]) for o in it["walk_from_seed_like"]["outcomes"]] == [("i like green tea".split(), "1/1")])
    items["partner_llm_line"] = it
    yes_plain = Corpus([(SEED_CLS, "yes")])
    yes_after1 = Corpus([(SEED_CLS, "yes"), (HEARD_CLS, "no")])
    s1, s2 = seed_item(yes_plain, "no"), seed_item(yes_after1, "maybe")
    it = {"log": [list(r) for r in yes_plain.log],
          "script": [["no", HEARD_CLS], ["maybe", HEARD_CLS]],
          "settings": {"tau": [1, 2], "seed_mode": "input_word", "maxlen": 40},
          "step_1_seed": s1, "step_2_seed": s2,
          "walk_from_START": enum_item(yes_plain, None, Fraction(1, 2), 40),
          "expected_log_after": [["E00000001", HEARD_CLS, "on_answer", None, None, "no"],
                                 ["E00000002", "self", "never", "E00000001", "ok", "yes"],
                                 ["E00000003", HEARD_CLS, "on_answer", None, None, "maybe"],
                                 ["E00000004", "self", "never", "E00000003", "ok", "yes"]],
          "log_layout": "[event_id, class, learn, answers, status, text] (the four events added by the two steps)",
          "expected_whole_line": {"step_1": {"seed": True, "self": False, "heard": False},
                                  "step_2": {"seed": True, "self": True, "heard": False}},
          "expected_tables_after": {"N": 3, "learned": ["E00000000", "E00000001", "E00000003"],
                                    "said": [["E00000002", ["yes"]], ["E00000004", ["yes"]]]},
          "derivation": "Step 1: 'no' is not a voice word, so the walk starts at START and gives 'yes' (the only seed line) "
                        "with probability 1. The reply equals a seed line and no earlier own line. Logging the reply adds it "
                        "to 'said' and learns the partner line (S3.9): N = 2. Step 2: 'maybe' is not a voice word either; the "
                        "reply is 'yes' again. Now it equals an earlier own line, so whole_line.self is true (S12.8, S18.14).",
          "source": {"step_1_seed": "see the item", "step_2_seed": "see the item (corpus: the seed line and the learned partner line)",
                     "expected_log_after": "hand", "expected_whole_line": "hand", "expected_tables_after": "hand"}}
    check("C8: repeated own reply: no seed in either step; N is 1 then 2; the walk gives 'yes'",
          s1["reason"] == "no_voice_word" and s2["reason"] == "no_voice_word" and (s1["N"], s2["N"]) == (1, 2)
          and [(o["words"], o["p"]) for o in it["walk_from_START"]["outcomes"]] == [(["yes"], "1/1")])
    items["repeated_own_reply"] = it

    wl_corpus = Corpus([(SEED_CLS, ""), (SEED_CLS, "..."), (SEED_CLS, "yes"), (SEED_CLS, "?!")])
    wb = canonical_bytes(canonical_obj(wl_corpus))
    it = {"corpus": wl_corpus.describe(),
          "canonical": {"bytes": len(wb), "sha256": sha256_hex(wb)},
          "canonical_of_the_plain_line_yes_alone": {"bytes": len(canonical_bytes(canonical_obj(yes_plain))),
                                                    "sha256": sha256_hex(canonical_bytes(canonical_obj(yes_plain)))},
          "derivation": "S18.3, S5.9 step 1: a line with no word is logged and changes no table. Only E00000002 ('yes') is "
                        "learned: N = 1, learned = [E00000002]. Every row of the canonical form names that id; the bytes "
                        "differ from those of the line 'yes' logged alone only in the line id.",
          "source": {"corpus": "see the corpus item", "canonical": "adapt:canonical"}}
    check("C8: wordless corpus lines: N 1, learned [E00000002], no other id in the canonical bytes",
          wl_corpus.N == 1 and wl_corpus.learned == ["E00000002"]
          and not any(x in wb for x in (b"E00000000", b"E00000001", b"E00000003"))
          and wb.replace(b"E00000002", b"E00000000") == canonical_bytes(canonical_obj(yes_plain)))
    items["wordless_corpus_lines"] = it

    rp = seed_item(tiny8, "dog dog DOG")
    check("C8: 'dog dog DOG' on TINY8 has exactly one candidate, dog", [c[0] for c in rp["candidates"]] == ["dog"])
    items["repeated_partner_word"] = {"corpus": "groups.seed_rule.items.corpus (TINY8)", "seed": rp,
                                      "source": {"seed": "see the item"}}

    tb = canonical_bytes(canonical_obj(tiny4))
    items["unanswered_partner_line"] = {
        "corpus": "groups.tiny.items.corpus (four seed lines, events E00000000 to E00000003)",
        "appended": ["E00000004", HEARD_CLS, "on_answer", None, None, "hello"],
        "log_layout": "[event_id, class, learn, answers, status, text]",
        "expected_canonical_after_replay": {"bytes": len(tb), "sha256": sha256_hex(tb)},
        "derivation": "S3.9, S18.13: a partner line with learn = on_answer is learned only when its reply is logged. With no "
                      "reply it stays pending and enters no table, so replay of the five events gives the canonical bytes of "
                      "the four seed lines alone (groups.canonical_bytes.items.tiny_four_replies).",
        "source": {"expected_canonical_after_replay": "adapt:canonical on the four seed lines", "appended": "hand: literal input"}}
    # learned order differs from log order (PREREG C8.17; S3.9, S4.9, S5.13, S6.2)
    lo = LogCorpus([(SEED_CLS, "now", None, None, "Hal x"),
                    (HEARD_CLS, "on_answer", None, None, "b HAL"),
                    (HEARD_CLS, "now", None, None, "HAL c"),
                    ("self", "never", "E00000001", "ok", "hal x")])
    lobj = canonical_obj(lo)
    lb = canonical_bytes(lobj)
    cell = [r for r in lobj["cells"] if r[:5] == [HEARD_CLS, "fwd", 0, [], "hal"]]
    case_row = [r for r in lobj["case"] if r[:3] == [HEARD_CLS, "hal", "HAL"]]
    # S4.9 stated directly: the smallest (lid, index) over every occurrence of the form in a learned line of the class
    occ = sorted((lid, j) for lid, cls, text in lo.log if cls == HEARD_CLS and lid in lo.learned
                 for j, f in enumerate(intake_spec(text)[2], 1) if f == "HAL")
    check("C8.17: replay by S3.9 learns E00000000, E00000002, E00000001 in that order; N 3; df[hal] 3; nothing stays pending",
          lobj["learned"] == [[0, "E00000000"], [1, "E00000002"], [2, "E00000001"]] and lo.N == 3 and lo.df["hal"] == 3
          and lo.pending == [] and lobj["said"] == [["E00000003", ["hal", "x"]]])
    check("C8.17: the heard forward cell c_0[(), hal] has count 2 and the source list [[E00000002, 1], [E00000001, 2]]",
          cell == [[HEARD_CLS, "fwd", 0, [], "hal", 2, [["E00000002", 1], ["E00000001", 2]]]])
    check("C8.17: the heard case row for hal is [partner:human, hal, HAL, 2, E00000001, 2], the smallest (lid, index) of S4.9",
          case_row == [[HEARD_CLS, "hal", "HAL", 2, "E00000001", 2]] and occ == [("E00000001", 2), ("E00000002", 1)])
    check("C8.17: the canonical bytes equal the length and sha256 an independent review computed with its own code",
          (len(lb), sha256_hex(lb)) == (4628, "b6740fd8ae022d3d8e7645b6f2393a4d4570eb9691341241d3ac0e811f707084"),
          got=(len(lb), sha256_hex(lb)))
    # what two wrong builds would give: the fixture must tell them from the right one
    wrong_sorted = dict(lobj, cells=[r[:6] + [sorted(r[6])] for r in lobj["cells"]])
    wrong_first = canonical_obj(lo, wrong_first_seen_by_learning_order=True)
    wb_sorted, wb_first = canonical_bytes(wrong_sorted), canonical_bytes(wrong_first)
    w_cell = [r for r in wrong_sorted["cells"] if r[:5] == [HEARD_CLS, "fwd", 0, [], "hal"]]
    w_case = [r for r in wrong_first["case"] if r[:3] == [HEARD_CLS, "hal", "HAL"]]
    check("C8.17: a build that sorts source lists by line id, and one that takes first-seen by learning order, each give other canonical bytes",
          len({lb, wb_sorted, wb_first}) == 3 and w_cell[0][6] == [["E00000001", 2], ["E00000002", 1]]
          and w_case == [[HEARD_CLS, "hal", "HAL", 2, "E00000002", 1]])
    items["learned_order_differs_from_log_order"] = {
        "log": [list(e) for e in lo.events],
        "log_layout": "[event_id, class, learn, answers, status, text]",
        "how_to_build": "The four lines are appended with LineLog, in this order, with no driver. The tables are then taken "
                        "live (Replayer.apply on each event) and by replay of the file (S3.11); both must give the values below.",
        "expected": {
            "learned": lobj["learned"], "N": lo.N, "df": lobj["df"], "said": lobj["said"], "lines": lobj["lines"],
            "pending_after": list(lo.pending),
            "heard_forward_cell_c0_hal": cell[0],
            "heard_case_row_hal": case_row[0],
            "canonical": {"bytes": len(lb), "sha256": sha256_hex(lb)},
        },
        "row_layouts": {"learned": "[index, lid], index from 0 in learning order (S6.2)",
                        "heard_forward_cell_c0_hal": "[class, dir, k, [context], symbol, count, [[lid, position], ...]] (S6.2)",
                        "heard_case_row_hal": "[class, word, form, count, first_lid, first_index] (S6.2)"},
        "canonical_text": lb.decode("utf-8"),
        "wrong_builds": {
            "note": "Values that two wrong builds would give. They are here so that a check can show it tells them apart. "
                    "No check may expect them.",
            "source_lists_sorted_by_line_id": {"heard_forward_cell_c0_hal": w_cell[0],
                                               "canonical": {"bytes": len(wb_sorted), "sha256": sha256_hex(wb_sorted)}},
            "first_seen_taken_in_learning_order": {"heard_case_row_hal": w_case[0],
                                                   "canonical": {"bytes": len(wb_first), "sha256": sha256_hex(wb_first)}},
        },
        "derivation": "S3.9. E00000000 (seed, learn now) is learned at its own place. E00000001 (partner:human, on_answer) goes "
                      "to pending. E00000002 (partner:human, now) is learned at its own place. E00000003 (self, answers "
                      "E00000001) has words, so it is added to 'said'; then E00000001 leaves pending and is learned. So the "
                      "learning order is E00000000, E00000002, E00000001, and N = 3. 'hal' is a word of all three learned "
                      "lines, so df[hal] = 3. S5.13: the heard lines were learned as E00000002 ('HAL c', hal at position 1) "
                      "and then E00000001 ('b HAL', hal at position 2), so the source list of the heard forward cell "
                      "c_0[(), hal] is [[E00000002, 1], [E00000001, 2]]. It is not in line-id order and must not be sorted. "
                      "S4.9: in class partner:human the form 'HAL' occurs at (E00000001, 2) and at (E00000002, 1). The "
                      "smallest pair is (E00000001, 2), although E00000002 was learned first.",
        "source": {"log": "hand: literal input (PREREG C8.17)",
                   "expected": "learned, said, pending_after: hand rule S3.9 (replay_spec in scripts/fixtures_build.py). N, df, "
                               "lines: adapt:N_df. heard_forward_cell_c0_hal: R3.ClassTables fed the heard lines in learning "
                               "order. heard_case_row_hal: hand rule S4.7, S4.9. canonical: adapt:canonical; its length and "
                               "sha256 equal the values an independent review computed with its own code "
                               "(design/REVIEW_0B_PREREG_FIXTURES.md, PF10). The script asserts each literal of the derivation.",
                   "canonical_text": "adapt:canonical",
                   "wrong_builds": "adapt:canonical with one rule changed on purpose (source lists sorted; first-seen by "
                                   "learning order). Not expected values."}}

    items["refused_inputs"] = {
        "see": "PREREG.md C8.16 lists the refused inputs itself (S18.16 and the other clauses its row names). They have no "
               "expected value other than 'the call raises', so this file does not repeat them.",
        "source": {"see": "pointer"}}
    return {"about": "Check C8. Literal inputs for the degenerate cases, with expected values. Values about log events, "
                     "status flags and record fields are hand values with the BUILD_SPEC clause named.", "items": items}


GEN_PARAMS = {
    "c1": {"alphabet_min": 2, "alphabet_max": 8, "lines_min": 1, "lines_max": 8, "words_min": 1, "words_max": 6, "heard_num": 1, "heard_den": 4, "corpora": 300},
    "c1b": {"alphabet_min": 2, "alphabet_max": 8, "lines_min": 1, "lines_max": 8, "words_min": 1, "words_max": 6, "heard_num": 1, "heard_den": 4, "corpora": 300},
    "c2": {"alphabet_min": 2, "alphabet_max": 8, "lines_min": 1, "lines_max": 8, "words_min": 1, "words_max": 6, "heard_num": 1, "heard_den": 4, "corpora": 300},
    "c3b": {"alphabet_min": 2, "alphabet_max": 4, "lines_min": 1, "lines_max": 4, "words_min": 1, "words_max": 4, "heard_num": 0, "heard_den": 1, "corpora": 100},
    "c5": {"alphabet_min": 2, "alphabet_max": 8, "lines_min": 1, "lines_max": 8, "words_min": 1, "words_max": 6, "heard_num": 1, "heard_den": 4, "corpora": 300},
}


def group_generators():
    items = {}
    items["generator_rule"] = {
        "name": "parta-gen-v1",
        "clauses": [
            "G1. The stream is Stream.labelled(run_seed, 'gen|' + name + '|' + str(index)) of BUILD_SPEC S11.1. name is the "
            "check's key below (c1, c1b, c2, c3b, c5); index counts corpora from 0.",
            "G2. A = alphabet_min + below(alphabet_max - alphabet_min + 1). The alphabet is the first A letters of 'abcdefgh'.",
            "G3. L = lines_min + below(lines_max - lines_min + 1) is the number of lines.",
            "G4. For each line j = 0 .. L-1 in order: m = words_min + below(words_max - words_min + 1); then m draws, each "
            "word = alphabet[below(A)]; then, only if heard_num > 0 and j > 0, one draw c = below(heard_den): the line is "
            "class partner:human if c < heard_num, otherwise class seed. Line 0 is always class seed.",
            "G5. A line's text is its words joined by single spaces. Lines are logged in order with learn = now, so line j "
            "has the id 'E%08d' % j.",
            "G6. The draws are made in exactly this order and no other draw is made on this stream.",
        ],
        "parameters": GEN_PARAMS,
        "source": {"clauses": "hand: written for this file (triage T2, T11). Shapes follow DESIGN_PLANNER section 4 "
                              "(C1, C2, C5: alphabet 2-8, 1-8 lines of 1-6 words) and triage T2 (C3b: alphabet <= 4, <= 4 lines, "
                              "line length <= 4).",
                   "parameters": "hand: same sources; the heard share 1/4 is this file's choice so that C1b and C5 see two classes"}}
    items["walk_enumeration_c3b"] = {
        "guard": 3, "taus": [tau_pair(t) for t in TAUS],
        "starts": "for each corpus and tau: the walk from START (seed mode none), and one seeded walk for every voice word. "
                  "PREREG C3 inputs (b2) say how the registered run reaches each seed word. With the partner line made of "
                  "every distinct word of the corpus, the tape visits only the seed choices whose weight is above 0 (S9.4, "
                  "S11.5). A word whose w_int is 0 beside a positive one is reached with that word alone as the partner "
                  "line: one candidate, drawn with weight 1 (S9.5). The walk after the seed does not depend on how the "
                  "seed was drawn.",
        "comparison_rule": "Triage T2: the package's exact_prob takes maxlen = 3. A reply is compared with the checker's "
                           "exact_prob (empty heard table, beta 0) only if no split of it has a half of 3 words or more "
                           "(for a walk from START: fewer than 3 words). The number of replies left out is recorded.",
        "analytic_bound": {"forward_paths_at_most": 85, "leaves_per_seeded_start_at_most": 7225,
                           "derivation": "With at most 4 words in the alphabet a draw has at most 5 outcomes (4 words or the "
                                         "boundary symbol). A direction ends at its boundary after 0, 1 or 2 words (1 + 4 + 16 "
                                         "paths) or is cut after 3 words (64 paths): 85. Forward times backward: 85 * 85 = 7,225."},
        "source": {"all": "hand (triage T2)"}}
    items["c5_extras"] = {
        "unknown_symbol": "zz",
        "walked_replies_per_corpus": 20, "walk_maxlen": 6, "arbitrary_strings_per_corpus": 20, "arbitrary_length": [0, 6],
        "literal_enumeration_cap": 20000,
        "note": "Arbitrary strings are over the corpus alphabet plus the unknown symbol 'zz' (not a letter of 'abcdefgh'). "
                "Triage T3: X is checked against two exact searches that never skip; every assignment is listed only where "
                "the product of holder counts is at most 20,000, as a read-out.",
        "source": {"all": "hand: sizes from DESIGN_PLANNER section 4 (C5) and triage T3; the literal 'zz' is this file's choice"}}
    items["query_and_walk_streams"] = {
        "text": "This file fixes the corpus generator only. PREREG.md names the streams that draw queries (C1, C2) and "
                "arbitrary strings (C5), with labels that start with a letter, and the walk streams, made with Stream.for_walk (S11.1).",
        "source": {"text": "hand"}}

    # anchors: the first corpora under the development seed, so a second implementation of G1-G6 can be checked
    anchors = {}
    for name in ("c1", "c1b", "c2", "c3b", "c5"):
        anchors[name] = [[i, [[cls, text] for cls, text in gen_corpus(DEV_SEED, name, i, GEN_PARAMS[name])]] for i in range(3)]
    items["anchors_dev_seed"] = {
        "run_seed": DEV_SEED, "corpora": anchors, "layout": "name -> [index, [[class, text], ...]] for index 0, 1, 2",
        "source": {"corpora": "hand rule: clauses G1 to G6 on the stream of S11 (Stream and gen_corpus in scripts/fixtures_build.py). "
                              "No oracle. The stream code reproduces the sampler literal of BUILD_SPEC S21.4 (groups.tiny.items.sampler_literal)."}}

    a0 = Corpus(gen_corpus(DEV_SEED, "c3b", 0, GEN_PARAMS["c3b"]))
    items["c3b_anchor_0_enumeration"] = {
        "corpus": a0.describe(),
        "rows": [enum_item(a0, seed, tau, 3) for seed in [None] + sorted(a0.voice.vocab) for tau in TAUS],
        "note": "Every outcome of the walk on C3b corpus 0 of the development seed at the guard of 3: from START and from each "
                "voice word, at the three taus. Rows with reaches_guard true are the ones triage T2 leaves out of the oracle comparison.",
        "source": {"rows": "each row carries its own source", "corpus": "see anchors_dev_seed"}}

    # development-seed measurement for T2 (not a pass rule)
    p = GEN_PARAMS["c3b"]
    leaves = max_leaves = replies = excluded = starts = 0
    zero_corpora = zero_words = all_zero_corpora = 0
    worst = 0.0
    for i in range(p["corpora"]):
        cp = Corpus(gen_corpus(DEV_SEED, "c3b", i, p))
        ints = [math.floor(x * 4294967296.0 + 0.5) for x in WALKS.seed_weights(sorted(cp.voice.vocab), cp.voice, cp.N, cp.df)[1]]
        zeros = sum(1 for x in ints if x == 0)
        if zeros == len(ints):
            all_zero_corpora += 1
        elif zeros:
            zero_corpora += 1
            zero_words += zeros
        for tau in TAUS:
            for seed in [None] + sorted(cp.voice.vocab):
                ws = enum_walks(cp, seed, tau, 3)
                starts += 1
                leaves += len(ws)
                max_leaves = max(max_leaves, len(ws))
                if sum(l[4] for l in ws) != 1:
                    check("generators: every C3b enumeration has total probability 1", False, corpus=i, seed=seed)
                by = {}
                for words, sp, cf, cb, q, _foot in ws:
                    if not cf and not cb:
                        by[words] = by.get(words, Fraction(0)) + q
                for words, q in by.items():
                    replies += 1
                    ep, splits = exact_prob_spec(cp, words, seed, tau, 3)
                    if ep != q:
                        check("generators: C3b complete-walk mass equals adapt:exact_prob", False, corpus=i, seed=seed, words=words)
                    reaches = any(s[1] is None for s in splits) if seed is not None else False
                    if reaches:
                        excluded += 1
                    else:
                        worst = max(worst, abs(float(q) - r3_exact_prob(cp, words, seed, tau)))
    check("generators: every C3b enumeration has total probability 1", True)
    check("generators: C3b complete-walk mass equals adapt:exact_prob", True)
    check("generators: C3b compared replies equal R3.exact_prob within 1e-12", worst <= 1e-12, worst=worst)
    check("generators: C3b largest enumeration is within the analytic bound", max_leaves <= 7225)
    items["c3b_measurement_dev_seed"] = {
        "run_seed": DEV_SEED, "corpora": p["corpora"], "starts": starts, "leaves_total": leaves, "leaves_max_per_start": max_leaves,
        "complete_replies": replies, "replies_left_out_of_the_oracle_comparison": excluded,
        "max_abs_difference_from_R3_exact_prob_on_compared_replies": worst,
        "seed_words_with_weight_0_beside_a_positive_one": {"corpora": zero_corpora, "words": zero_words},
        "corpora_where_every_seed_weight_is_0": all_zero_corpora,
        "seed_weight_note": "With the partner line made of every voice word: a word counted in "
                            "seed_words_with_weight_0_beside_a_positive_one is a candidate that cannot be drawn (S9.4). "
                            "Where every weight is 0 the draw is uniform (S9.5) and every word can be drawn.",
        "note": "A measurement on the development seed only, to show the size of the enumeration and how many replies triage "
                "T2 leaves out. It is not a pass rule. The registered run uses another seed and other corpora. A reply left "
                "out of the oracle comparison is still checked: its enumerated mass must equal exact_prob at maxlen 3.",
        "source": {"all": "adapt:enum and adapt:exact_prob on generated corpora; R3.exact_prob for the difference"}}
    return {"about": "The small-corpus generator for the random checks (C1, C1b, C2, C3b, C5), its parameters, anchors under "
                     "the development seed and a size measurement for triage T2.", "items": items}


def group_misc():
    text = "  Hello,  World!\n\t2nd "
    t = unicodedata.normalize("NFKC", text).lower()
    t = " ".join(t.split())
    norm = "".join(ch if (ch == " " or "a" <= ch <= "z") else "#" for ch in t)
    check("misc: the normalised example is 'hello# world# #nd' with 17 characters", norm == "hello# world# #nd" and len(norm) == 17)
    items = {
        "normalised_characters_example": {
            "text": text, "normalised": norm, "chars": len(norm),
            "derivation": "S17.2. NFKC and lower case: '  hello,  world!\\n\\t2nd '. Each run of whitespace becomes one space "
                          "and the ends are stripped: 'hello, world! 2nd'. Every character that is not a-z or a space "
                          "becomes '#': 'hello# world# #nd'. 5 + 1 + 1 + 5 + 1 + 1 + 3 = 17 characters.",
            "source": {"normalised": "hand; recomputed by five lines written from S17.2 (not the vendored alphabet.normalize, "
                                     "which is copied only at step 0c)"}},
        "intake_of_dont": {"text": "don't", "words": list(intake_spec("don't")[1]), "seps": list(intake_spec("don't")[3]),
                           "source": {"words": "hand rule S4 (see groups.c0_intake.items.added_15_apostrophe)"}},
    }
    return {"about": "Two literals named in BUILD_SPEC S21.10 that belong to no other group.", "items": items}


def group_spec_comparison(G):
    """Numbers printed in BUILD_SPEC.md S21 (copied by hand on 2026-11-19) against the values computed here.
    The copy belongs to the BUILD_SPEC.md whose sha256 is S21_COPIED_FROM; any other file stops the build (PF12)."""
    now = sha256_hex((ROOT / "BUILD_SPEC.md").read_bytes())
    if now != S21_COPIED_FROM:
        raise SystemExit("BUILD_SPEC.md has changed since its S21 numbers were copied (now %s). Read S21 again, "
                         "correct the printed column, then update S21_COPIED_FROM." % now)
    rows = []

    def row(clause, what, printed, computed):
        ok = printed == computed
        rows.append({"clause": clause, "what": what, "printed_in_build_spec": printed, "computed_here": computed, "agrees": ok,
                     "source": {"printed_in_build_spec": "hand: copied from BUILD_SPEC.md " + clause,
                                "computed_here": "pointer: taken from the fixture items of this file"}})

    t = G["tiny"]["items"]
    row("S21.2", "V, n0, q0, floor", [12, 20, 12, "1/13"], [t["counts"]["V"], t["counts"]["n0"], t["counts"]["q0"], t["counts"]["floor"]])
    row("S21.2", "the five probabilities, exact", ["25/416", "491/2496", "1739/4992", "491/4992", "3/416"],
        [r["exact"] for r in t["scoring_probabilities"]["rows"]])
    row("S21.2", "the five probabilities, 6 places", [0.060096, 0.196715, 0.348357, 0.098357, 0.007212],
        [round(r["float"], 6) for r in t["scoring_probabilities"]["rows"]])
    row("S21.2", "sum at 'love my'", "1/1", t["normalisation_at_love_my"]["sum_exact"])
    row("S21.3", "terms of the six rows", [5, 7, 5, 3, 4, 2], [r["terms"] for r in t["bits_per_word"]["rows"]])
    row("S21.3", "bits of the six rows, 6 places", [3.698222, 6.295531, 20.428024, 1.833974, 5.815893, 3.951645],
        [round(r["bits"], 6) for r in t["bits_per_word"]["rows"]])
    row("S21.3", "bits per word of the six rows, 6 places", [0.739644, 0.899362, 4.085605, 0.611325, 1.453973, 1.975822],
        [round(r["bits_per_word"], 6) for r in t["bits_per_word"]["rows"]])
    row("S21.4", "T at tau 0, 1/2, 1", [6, 18, 12], [r["T"] for r in t["dial_table_love_my"]["rows"]])
    row("S21.4", "candidates [symbol, W, W/T] at tau 0, 1/2, 1",
        [[["cat", 3, "1/2"], ["dog", 3, "1/2"]], [["cat", 8, "4/9"], ["dog", 8, "4/9"], ["name", 2, "1/9"]],
         [["cat", 5, "5/12"], ["dog", 5, "5/12"], ["name", 2, "1/6"]]],
        [r["candidates"] for r in t["dial_table_love_my"]["rows"]])
    row("S21.4", "n1, n2, q2", [3, 2, 2], [t["dial_inputs_love_my"][k] for k in ("n1", "n2", "q2")])
    s = t["sampler_literal"]
    row("S21.4", "stream key, block 0, u, below(12), choice",
        ["7ef969b61272a954c751937971dc2f133b43c867599f9253e01e0d52b94e0004",
         "96caeba171251a90063f6de46502ff6bb9fee202de274cf616aa3cf03426211a",
         "200437822490169100859089834050972745579", 7, 1, "dog"],
        [s["key_hex"], s["block0_hex"], s["u"], s["below"], s["choice_index"], s["choice"]])
    sw = t["start_walk_i_love_my_name_is_hal"]["rows"]
    row("S21.5", "from START at tau 1: probability and steps", ["1/12", ["3/4", "2/3", "1/1", "1/6", "1/1", "1/1", "1/1"]],
        [sw[2]["p"], [x[2] for x in sw[2]["steps"]]])
    row("S21.5", "from START at tau 0: probability; fourth step", ["0/1", "0/1"], [sw[0]["p"], sw[0]["steps"][3][2]])
    se = t["seeded_i_love_my_name_is_hal"]["rows"]
    row("S21.5", "seeded 'i love my name is hal' at tau 1", ["1/9", "1/6", "1/9", "1/3", "1/3", "1/3"], [x[1] for x in se[2]["per_seed"]])
    row("S21.5", "seeded 'i love my name is hal' at tau 0", ["0/1"] * 6, [x[1] for x in se[0]["per_seed"]])
    sd = t["seeded_i_love_my_dog"]["rows"]
    row("S21.5", "seeded 'i love my dog' at tau 1", ["5/18", "5/12", "5/18", "5/6"], [x[1] for x in sd[2]["per_seed"]])
    row("S21.5", "seeded 'i love my dog' at tau 0", ["1/3", "1/2", "1/3", "1/1"], [x[1] for x in sd[0]["per_seed"]])
    e1 = [e for e in t["enumerations"]["rows"] if e["seed"] is None and e["tau"] == [1, 1]][0]
    row("S21.5", "from START at tau 1: number of replies, total", [7, "1/1"], [len(e1["outcomes"]), e1["total"]])

    def led(item):
        return [[r["i"], r["sym"], r["dir"], r["depth"], r["ctx"], [[int(l[1:]) + 1, p] for l, p in r["support"]], r["p"], r["draw"], r["first_fwd"]]
                for r in item["rows"]]

    L = t["ledgers"]["replies"]
    row("S21.6", "ledger of the walk from START (i, sym, dir, depth, ctx, support as (line, pos), [W, T], draw, first_fwd)",
        [[1, "i", "fwd", 1, [START], [[1, 1], [2, 1], [4, 1]], [3, 4], 0, True],
         [2, "love", "fwd", 2, [START, "i"], [[1, 2], [2, 2]], [10, 15], 1, False],
         [3, "my", "fwd", 2, ["i", "love"], [[1, 3], [2, 3]], [6, 6], 2, False],
         [4, "name", "fwd", 1, ["love", "my"], [[3, 2]], [2, 12], 3, False],
         [5, "is", "fwd", 2, ["my", "name"], [[3, 3]], [2, 2], 4, False],
         [6, "hal", "fwd", 2, ["name", "is"], [[3, 4]], [2, 2], 5, False],
         [7, END, "fwd", 2, ["is", "hal"], [[3, 5]], [2, 2], 6, False]],
        led(L["start_i_love_my_name_is_hal_tau_1"]))
    row("S21.6", "walk from START: depth1_total, footprint; 'i love my dog': depth1_total, footprint", [2, 1, 1, 0],
        [L["start_i_love_my_name_is_hal_tau_1"]["depth1_total"], L["start_i_love_my_name_is_hal_tau_1"]["footprint"],
         L["start_i_love_my_dog_tau_1"]["depth1_total"], L["start_i_love_my_dog_tau_1"]["footprint"]])
    row("S21.6", "ledger of the seeded walk, seed 'name'",
        [[0, START, "bwd", 2, ["love", "i"], [[1, 0], [2, 0]], [9, 9], 7, False],
         [1, "i", "bwd", 2, ["my", "love"], [[1, 1], [2, 1]], [6, 6], 6, False],
         [2, "love", "bwd", 1, ["name", "my"], [[1, 2], [2, 2]], [2, 6], 5, False],
         [3, "my", "bwd", 2, ["is", "name"], [[3, 1]], [2, 2], 4, False],
         [4, "name", "seed", 0, [], [[3, 2]], None, 0, False],
         [5, "is", "fwd", 1, ["name"], [[3, 3]], [1, 1], 1, True],
         [6, "hal", "fwd", 2, ["name", "is"], [[3, 4]], [2, 2], 2, False],
         [7, END, "fwd", 2, ["is", "hal"], [[3, 5]], [2, 2], 3, False]],
        led(L["seed_name_i_love_my_name_is_hal_tau_1"]))
    row("S21.6", "seed 'name': depth1_total, footprint", [2, 1],
        [L["seed_name_i_love_my_name_is_hal_tau_1"]["depth1_total"], L["seed_name_i_love_my_name_is_hal_tau_1"]["footprint"]])
    m = L["seed_my_i_love_my_name_is_hal_tau_1"]
    mr = {r["sym"]: r for r in m["rows"]}
    row("S21.6", "seed 'my': seed support; love (dir, depth); name (dir, depth, first_fwd); footprint",
        [[[1, 3], [2, 3], [3, 1]], ["bwd", 1], ["fwd", 1, True], 1],
        [[[int(l[1:]) + 1, p] for l, p in mr["my"]["support"]], [mr["love"]["dir"], mr["love"]["depth"]],
         [mr["name"]["dir"], mr["name"]["depth"], mr["name"]["first_fwd"]], m["footprint"]])

    X = t["X"]["cases"]

    def runs(item):
        return [[" ".join(r["symbols"]), [[int(h[0][1:]) + 1, h[1]] for h in r["holders"]]] for r in item["result"]["runs"]]

    row("S21.7", "X values of the eight rows", [1, 0, 0, 1, 0, None, 1, None],
        [X[k]["result"]["value"] for k in ("i_love_my_name_is_hal", "i_love_my_dog", "my_name_is_hal", "i_love_my_closed",
                                           "i_love_my_open_end", "i_love_zebra", "empty_reply_closed", "empty_reply_both_open")])
    row("S21.7", "runs of 'i love my name is hal' with holders (line, start position)",
        [["<START> i love my", [[1, 0], [2, 0]]], ["name is hal <END>", [[3, 2]]]], runs(X["i_love_my_name_is_hal"]))
    row("S21.7", "runs of 'i love my' closed", [["<START> i love my", [[1, 0], [2, 0]]], ["<END>", [[1, 5], [2, 5], [3, 5], [4, 5]]]],
        runs(X["i_love_my_closed"]))
    row("S21.7", "reasons of the two undefined rows; missing", ["missing_symbols", ["zebra"], "empty_sequence"],
        [X["i_love_zebra"]["result"]["reason"], X["i_love_zebra"]["result"]["missing"], X["empty_reply_both_open"]["result"]["reason"]])
    o = G["overlap"]["items"]
    row("S21.7", "overlapping pair: four replies at tau 0",
        [[["a", "b", "c", "d", "e"], "1/4"], [["a", "b", "c", "d", "y"], "1/4"], [["x", "b", "c", "d", "e"], "1/4"], [["x", "b", "c", "d", "y"], "1/4"]],
        [[x["words"], x["p"]] for x in o["start_walks"]["rows"][0]["outcomes"]])
    row("S21.7", "overlapping pair: X(a b c d y), runs, footprint at tau 0",
        [1, [["<START> a b c d", [[1, 0]]], ["y <END>", [[2, 5]]]], 0],
        [o["a_b_c_d_y_tau_0"]["X_seed"]["result"]["value"], runs(o["a_b_c_d_y_tau_0"]["X_seed"]), o["a_b_c_d_y_tau_0"]["footprint"]])
    mx = G["mixed"]["items"]
    row("S21.7", "mixed example: seed-only reason and missing; seed + heard value and runs; seed b support",
        ["missing_symbols", ["c"], 1, [["<START> a b", [[1, 0]]], ["c <END>", [[2, 3]]]], [["E00000000", 2]]],
        [mx["X_over_seed_only"]["result"]["reason"], mx["X_over_seed_only"]["result"]["missing"],
         mx["X_over_seed_and_heard"]["result"]["value"], runs(mx["X_over_seed_and_heard"]), mx["seed_b_voice_positions"]["support"]])
    g = G["guard_cuts"]["items"]
    a = g["start_maxlen_4"]
    row("S21.7", "guard 4 from START: words, p, cut, X open, X closed, H (6 places), terms, text, fallbacks",
        [["a", "b", "c", "d"], "1/1", {"fwd": True, "bwd": False}, 0, 1, 0.479267, 4, "a b c d", [["sep", 4]]],
        [a["words"], a["p_path"], a["cut"], a["X_seed"]["result"]["value"], a["X_seed"]["closed_value"],
         round(a["H"]["bits_per_word"], 6), a["H"]["terms"], a["surface"]["text"], a["surface"]["fallbacks"]])
    b = g["seed_d_maxlen_2"]
    row("S21.7", "seed d at guard 2: words, p, cut, X open, X closed, H (6 places), terms, fallbacks",
        [["b", "c", "d", "e", "f"], "1/1", {"fwd": True, "bwd": True}, 0, 2, 0.999906, 5, [["sep", 0], ["sep", 5]]],
        [b["words"], b["p_path"], b["cut"], b["X_seed"]["result"]["value"], b["X_seed"]["closed_value"],
         round(b["H"]["bits_per_word"], 6), b["H"]["terms"], b["surface"]["fallbacks"]])
    c = g["a_b_a_tau_1_maxlen_4"]
    row("S21.7", "line 'a b a', tau 1, guard 4: [words, cut_fwd, p] of the three outcomes; X open of each; closed X of the cut reply",
        [[["a"], False, "1/4"], [["a", "b", "a"], False, "9/16"], [["a", "b", "a", "b"], True, "3/16"], [1, 0, 1], 2],
        [[x["words"], x["cut_fwd"], x["p"]] for x in c["enumeration"]["outcomes"]] +
        [[c["a"]["X_seed"]["result"]["value"], c["a_b_a"]["X_seed"]["result"]["value"], c["a_b_a_b_cut"]["X_seed"]["result"]["value"]],
         c["a_b_a_b_cut"]["X_seed"]["closed_value"]])
    sr = G["seed_rule"]["items"]
    row("S21.8", "N; candidates of 'do you like birds'; idf to 6 places", [8, [["like", 2524524503, 4]], 0.587787],
        [sr["corpus"]["N"], sr["do_you_like_birds"]["candidates"], round(sr["do_you_like_birds"]["oracle_seed_weights"][0][1], 6)])
    row("S21.8", "'dogs': candidates, reason", [[], "no_voice_word"], [sr["dogs"]["candidates"], sr["dogs"]["reason"]])
    row("S21.8", "'my dog': candidates; idf to 6 places; total; P(seed = dog) to 6 places",
        [[["dog", 6459963230, 1], ["my", 3482918758, 3]], [1.504077, 0.81093], 9942881988, 0.649707],
        [sr["my_dog"]["candidates"], [round(x[1], 6) for x in sr["my_dog"]["oracle_seed_weights"]], sr["my_dog"]["total"],
         round(sr["my_dog"]["P_seed"][0][2], 6)])
    d = sr["seed_dog_empty_forward_half"]["tau_0"]
    dr = {r["sym"]: r for r in d["rows"]}
    row("S21.8", "seed 'dog': END row (dir, depth, first_fwd); 'my' row (dir, ctx, depth)",
        [["fwd", 1, True], ["bwd", [END, "dog"], 2]],
        [[dr[END]["dir"], dr[END]["depth"], dr[END]["first_fwd"]], [dr["my"]["dir"], dr["my"]["ctx"], dr["my"]["depth"]]])
    u = sr["single_line_a_b_uniform"]
    row("S21.8", "single line 'a b': candidates, reason", [[["a", 0, 1], ["b", 0, 1]], "uniform_all_zero"], [u["candidates"], u["reason"]])
    cb = G["canonical_bytes"]["items"]["one_line_Yes"]
    row("S21.9", "canonical bytes of the one-line log 'Yes.': length, sha256",
        [1068, "e1bb762b16051bdec6854ea1862f8417063f45050c47fe62073c678b8856c8ea"], [cb["bytes"], cb["sha256"]])
    sf = G["surface"]["items"]
    row("S21.10", "surface: most frequent form; tie; voice wins over heard", ["HAL", "Hal", "hello there"],
        [sf["most_frequent_form"]["text"], sf["tie_goes_to_first_seen"]["text"], sf["voice_entry_wins_over_more_frequent_heard"]["text"]])
    mi = G["misc"]["items"]
    row("S21.10", "intake of don't: words, seps; normalised example and its length",
        [["don", "t"], ["", "'", ""], "hello# world# #nd", 17],
        [mi["intake_of_dont"]["words"], mi["intake_of_dont"]["seps"], mi["normalised_characters_example"]["normalised"],
         mi["normalised_characters_example"]["chars"]])
    return {"about": "Every number printed in BUILD_SPEC.md S21 that this file can compute, against the value computed here. "
                     "The 'printed' column was copied by hand from BUILD_SPEC.md on 2026-11-19 and belongs to the file "
                     "with the sha256 build_spec_sha256_when_copied. The builder reads BUILD_SPEC.md and stops if its "
                     "sha256 is another one, so the two hashes below are always equal in a file that was written. "
                     "'agrees' false marks an error in one of the two columns.",
            "build_spec_sha256_when_copied": S21_COPIED_FROM,
            "build_spec_sha256_at_build": now,
            "all_agree": all(r["agrees"] for r in rows), "rows_total": len(rows),
            "items": {"%02d_%s" % (i + 1, r["clause"]): r for i, r in enumerate(rows)}}


# --------------------------------------------------------------------------- output
def compact(x):
    return json.dumps(x, sort_keys=True, separators=(", ", ": "), ensure_ascii=True, allow_nan=False)


def dump(obj, ind=0):
    """Deterministic JSON text: dictionary keys sorted and one per line; a short list of
    scalars on one line; any other list one element per line (a short element compact)."""
    pad = " " * ind
    if isinstance(obj, dict):
        if not obj:
            return "{}"
        parts = [pad + " " + json.dumps(k, ensure_ascii=True) + ": " + dump(obj[k], ind + 1) for k in sorted(obj)]
        return "{\n" + ",\n".join(parts) + "\n" + pad + "}"
    if isinstance(obj, list):
        if not any(isinstance(e, (dict, list)) for e in obj) and len(compact(obj)) <= 240:
            return compact(obj)
        parts = []
        for e in obj:
            c = compact(e)
            parts.append(pad + " " + (c if len(c) <= 240 else dump(e, ind + 1)))
        return "[\n" + ",\n".join(parts) + "\n" + pad + "]"
    return json.dumps(obj, ensure_ascii=True, allow_nan=False)


def normalise(obj):
    """Tuples to lists, so the object equals what json.loads gives back."""
    if isinstance(obj, dict):
        for k in obj:
            if not isinstance(k, str):
                raise TypeError("non-string key: %r" % (k,))
        return {k: normalise(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [normalise(v) for v in obj]
    if isinstance(obj, Fraction):
        raise TypeError("a Fraction reached the output; use fs()")
    return obj


SOURCE_TAGS = {
    "ref2.stdout:N": "Line N (from 1) of the output of oracles/ref2.py as executed by this script. The script first checks "
                     "that the whole output equals oracles/ref2_output.txt.",
    "ref2.<name>": "The function or method <name> of oracles/ref2.py, executed (Tab.learn, Tab.P, Tab.G, bits_per_word, "
                   "p_fwd_from_start, p_seeded, ledger_fwd, ledger_seeded, occ_index, min_switches, min_switches_dp). ref2 uses "
                   "the sentinels <s> and </s>; this script maps them to <START> and <END>.",
    "ref2.Tab.G/exact": "ref2's Tab.G executed on a ref2 table whose counts are wrapped as fractions.Fraction, with tau a Fraction.",
    "R3.<name>": "The function or class <name> of oracles/v3check_rederive3/core.py, executed (ClassTables, G, walk, exact_prob, "
                 "SrcIndex, X_greedy, X_brute_assign, X_brute_cuts).",
    "R3.G/exact": "core.G executed on a second copy of the oracle's ClassTables whose counts are wrapped as fractions.Fraction, "
                  "with tau a Fraction. The result is exact.",
    "walks.seed_weights": "seed_weights of oracles/v3check_rederive3/walks.py, executed.",
    "adapt:<name>": "A value computed in scripts/fixtures_build.py from oracle outputs by the rule meta.adaptations[<name>].",
    "hand": "No oracle produces the value. The item carries a 'derivation'.",
    "hand rule <clause>": "No oracle produces the value. It follows from the named BUILD_SPEC clause and is recomputed by a few "
                          "lines in scripts/fixtures_build.py written from that clause.",
    "pointer": "The item points to another item of this file.",
}
ADAPTATIONS = {
    "intake": "S4: word tuples from text by maximal str.isalnum() runs and str.lower(). Used to make the word tuples the oracles "
              "are fed; the oracles never see raw text (triage T18).",
    "N_df": "S5.7: N = number of learned seed and partner:human lines with a word; df[v] = how many contain v. "
            "walks.py run() lines 39-44 compute the same two things inline; they are recomputed here because run() cannot be "
            "called for them alone. S5.8: learned = the ids of those lines in the order they were learned. For a corpus "
            "logged with learn = now that is log order; for c8_degenerate.learned_order_differs_from_log_order it comes "
            "from the schedule of S3.9.",
    "P_exact": "S7.1 in fractions.Fraction over the oracle's counts (R3 Tab.n, Tab.q, Tab.cnt). ref2.Tab.P starts from the float "
               "1.0 / (V + 1) and cannot return a fraction. Every exact value is compared with ref2.Tab.P (difference at most 1e-15).",
    "H": "S7.6, S7.7: the sum of -log2 of ref2.Tab.P over the predicted symbols of z, added left to right, divided by their number. "
         "ref2.bits_per_word always scores START words END; on uncut lines the two are equal bit for bit.",
    "G_int": "S8.3: W(w) = b*n1*c_2(ctx, w) + a*q2*c_1((x1), w), T = n1*(b*n2 + a*q2) when the two-symbol context is seen; "
             "otherwise W(w) = c_1((x1), w), T = n1. Counts from R3 ClassTables. W/T is compared with R3.G/exact.",
    "enum": "S10.3 to S10.7 at beta = 0: every outcome of the walk, with step distributions from R3.G/exact. The forward half is "
            "enumerated first; the backward half starts from (f_1, seed) with f_1 = END when the forward half is empty; a "
            "direction that has drawn maxlen words is cut before the next draw.",
    "exact_prob": "S10.15: products of R3.G/exact steps, summed over the positions of the seed word; a split in which a half has "
                  "maxlen words or more is dropped. R3.exact_prob has no maxlen.",
    "rows": "S12: the oracle's ledger rows (R3 core.walk, made to follow a chosen path) put in the order of z, with i, draw, "
            "first_fwd, p = [W, T] and separate cut flags added. The rule is in the docstring of adapt_rows().",
    "X": "S13.4, S13.5, S13.7: the domain check, the left-to-right pass with open ends, and the runs with their holders. The "
         "oracles always score START words END and return a count even when a word is in no source line.",
    "X_exact": "Two exact searches over the same sequence z: every set of cut points, and a best path over (line, position) "
               "assignments. Neither uses the pass.",
    "whole_line": "S12.8: the word sequence equals the word sequence of a learned seed line / an earlier own line / a learned "
                  "partner:human line; an empty sequence matches no line.",
    "seed": "S9.1 to S9.6: candidates sorted by word; w_int = floor(idf * 2**32 + 0.5) on the float idf that walks.seed_weights "
            "returns; reason by S9.4 to S9.6.",
    "canonical": "S6.1, S6.2: the ten-key object and its bytes. cells and totals from R3 ClassTables, which is fed the "
                 "lines in learning order so that source lists are in that order (S5.13).",
}


def enumerations_in(obj):
    """Every enumeration (a result of enum_item) anywhere inside obj."""
    if isinstance(obj, dict):
        if "outcomes" in obj and "paths" in obj and "leaves" in obj:
            yield obj
        for v in obj.values():
            yield from enumerations_in(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from enumerations_in(v)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Build FIXTURES.json from the executed oracles.")
    ap.add_argument("--out", default=None, help="write a new file here instead of FIXTURES.json in the folder root; "
                                                "an existing file is not overwritten")
    args = ap.parse_args(argv)
    target = (ROOT / "FIXTURES.json").resolve()
    out_path = Path(args.out).resolve() if args.out else target
    if out_path == target and (ROOT / "FROZEN_SPEC.json").exists():
        raise SystemExit("FROZEN_SPEC.json exists: FIXTURES.json is frozen and is not rebuilt in place")
    if out_path != target and out_path.exists():
        raise SystemExit("refusing to overwrite " + str(out_path))

    oracle_record = verify_and_load()
    tiny4 = Corpus([(SEED_CLS, r) for r in TINY_REPLIES])
    tiny8 = Corpus([x for c, r in zip(TINY_CUES, TINY_REPLIES) for x in ((HEARD_CLS, c), (SEED_CLS, r))])
    check("ref2's example pairs are the worked example", [list(p) for p in REF["EX"]] == [[c, r] for c, r in zip(TINY_CUES, TINY_REPLIES)])

    G = {}
    G["c0_intake"] = group_c0()
    G["tiny"] = group_tiny(tiny4)
    G["overlap"] = group_overlap()
    G["mixed"] = group_mixed()
    G["guard_cuts"] = group_guard()
    G["edge_cases"] = group_edge(tiny4)
    G["seed_rule"] = group_seed(tiny8)
    G["surface"] = group_surface()
    G["canonical_bytes"] = group_canonical(tiny4, tiny8)
    G["c6_session"] = group_c6()
    G["c8_degenerate"] = group_c8(tiny4, tiny8)
    G["generators"] = group_generators()
    G["misc"] = group_misc()
    G["build_spec_s21_comparison"] = group_spec_comparison(G)

    for gname, g in G.items():
        for iname, item in g["items"].items():
            if "source" not in item:
                raise SystemExit("fixture item without a source: %s.%s" % (gname, iname))
    enums = list(enumerations_in(G))
    by_maxlen = {}
    for e in enums:
        ok = type(e.get("maxlen")) is int and e["maxlen"] >= 1
        check("enumerations: every enumeration states the maxlen it was made at [true by construction]", ok)
        if ok:
            by_maxlen[str(e["maxlen"])] = by_maxlen.get(str(e["maxlen"]), 0) + 1
    occ = REF["occ_index"]({1: ["i", "love", "my", "dog"]})
    before = len(occ)
    REF["min_switches"](["i", "love", "zebra"], occ)
    grew = len(occ) - before
    check("ref2's index gains an entry when it is read with an unknown word", grew == 1, grew=grew)
    CONVENTIONS.append({
        "topic": "reading a table",
        "oracle": "ref2.py keeps its tables in defaultdicts. Reading with an unknown key adds an entry: ref2.min_switches on a "
                  "reply with one unknown word left its index one key larger (measured in this build). Tab.depth_src does the "
                  "same on Tab.src. R3 core.py uses plain dicts and .get and does not.",
        "build_spec": "S5.12: reading a table never changes it; S5.11: no defaultdict.",
        "fixture": "none needed; the fixtures build a fresh ref2 index for every call."})
    CONVENTIONS.append({
        "topic": "the dial and the sampler",
        "oracle": "ref2.Tab.G and R3 core.G take tau as a real number and return float probabilities. R3 core.sample draws with "
                  "rng.random() over the sorted symbols and returns the last positive symbol if rounding leaves the draw above "
                  "every running sum. ref2 draws with rng.choices in dictionary order.",
        "build_spec": "S8.2, S8.3, S11.5: tau = a/b in lowest terms; integer weights W and total T, not reduced; an exact "
                      "integer draw below T over candidates sorted by symbol.",
        "fixture": "tiny.dial_table_love_my, tiny.dial_table_backward_name_my and the p = [W, T] of every ledger row "
                   "(adapt:G_int), each checked equal to the oracle's exact fraction."})
    CONVENTIONS.append({
        "topic": "line ids and classes",
        "oracle": "ref2 numbers the four voice lines 1 to 4 (and uses 'v1', 'h1' in the mixed example). R3 make_sources names a "
                  "source line (class, line id). Neither has a log.",
        "build_spec": "S3.5: the line id is the event id 'E%08d' of the line's place in the log; S13.7: a holder is "
                      "[lid, start position, class].",
        "fixture": "fixtures pass 'E%08d' ids to the oracles as their line ids, so supports and holders come out in the "
                   "build-spec form. Printed ref2 lines keep ref2's own numbers."})
    checks = [{"check": name, "passed": v[0], "failed": v[1]} for name, v in sorted(CHECKS.items())]
    doc = {
        "_readme": [
            "Literal expected values for the checks C0 to C10 of the Part A core. A stage-1 file: a draft until "
            "FROZEN_SPEC.json exists and frozen after that.",
            "Built by scripts/fixtures_build.py from the executed oracles. Do not edit by hand; change the script and rebuild.",
            "groups.<group>.items.<item> holds the fixtures. Every item has a 'source' entry; meta.source_tags explains the tags.",
            "A probability is the string 'a/b' in lowest terms. tau is [a, b]. Line ids are 'E%08d' of the line's place in the item's log.",
            "convention_differences lists where an oracle and BUILD_SPEC.md use different conventions; both values are recorded.",
            "oracle_disagreements lists where the oracles disagree with each other.",
            "groups.build_spec_s21_comparison compares the numbers printed in BUILD_SPEC.md S21 with the values computed here.",
            "Keys are sorted and the file is ASCII (other characters are written as \\uXXXX escapes), so the bytes are reproducible.",
        ],
        "format": "parta-fixtures-v1",
        "status": "Stage-1 file. It is a draft until FROZEN_SPEC.json exists and frozen after that. "
                  "Built by scripts/fixtures_build.py; do not edit by hand.",
        "meta": {
            "interpreter": {"sys_version": sys.version, "unidata_version": unicodedata.unidata_version},
            "oracles_executed": oracle_record,
            "ref2_output_equals_saved_file": True,
            "fraction_form": "A probability is the string 'a/b' in lowest terms ('0/1' and '1/1' included). tau is [a, b].",
            "line_ids": "Every fixture corpus is logged in the order given with learn = now, so line j has the id 'E%08d' % j. "
                        "A support entry is [line id, position]; a holder is [line id, start position, class].",
            "sentinels": [START, END],
            "floats": "Floats (bits, bits per word, idf weights, oracle probabilities) were computed on the interpreter named "
                      "above. math.log and math.log2 come from the platform's maths library, so a check on another machine "
                      "should compare them with a tolerance. Fractions and integers are exact everywhere.",
            "source_tags": SOURCE_TAGS,
            "adaptations": ADAPTATIONS,
            "counts": {name: len(g["items"]) for name, g in G.items()},
            "enumerations": {"count": len(enums), "by_maxlen": by_maxlen,
                             "note": "Every walk enumeration in this file has a 'maxlen' key: the guard it was made at. "
                                     "A check that compares against an enumeration must run at that maxlen (PREREG C3)."},
        },
        "groups": G,
        "convention_differences": CONVENTIONS,
        "oracle_disagreements": DISAGREE,
        "cross_checks": {"note": "Assertions made while building. A failed one stops the build before anything is written. "
                                 "Rows marked [true by construction] cannot fail and are not evidence (T14); "
                                 "true_by_construction_total is their part of passed_total.",
                         "rows": checks, "passed_total": sum(c["passed"] for c in checks),
                         "failed_total": sum(c["failed"] for c in checks),
                         "true_by_construction_total": sum(c["passed"] for c in checks
                                                           if c["check"].endswith("[true by construction]"))},
    }
    doc = normalise(doc)
    if FAILED:
        for f in FAILED[:40]:
            print("FAILED:", f["check"], f["detail"])
        raise SystemExit("%d cross-check(s) failed; nothing written" % len(FAILED))
    text = dump(doc) + "\n"
    back = json.loads(text)
    if back != doc or dump(back) + "\n" != text:
        raise SystemExit("the output does not round-trip through json.loads")
    with open(out_path, "w" if out_path == target else "x", encoding="ascii", newline="\n") as f:  # "x": never overwrites
        f.write(text)
    print("wrote", out_path)
    print("sha256", sha256_hex(text.encode("ascii")), "bytes", len(text))
    for name, n in doc["meta"]["counts"].items():
        print("  group %-28s items %d" % (name, n))
    print("cross-checks passed:", doc["cross_checks"]["passed_total"], "failed:", doc["cross_checks"]["failed_total"],
          "true by construction (not evidence):", doc["cross_checks"]["true_by_construction_total"],
          "check names:", len(doc["cross_checks"]["rows"]))
    print("BUILD_SPEC S21 comparison: all agree =", doc["groups"]["build_spec_s21_comparison"]["all_agree"])
    return 0


if __name__ == "__main__":
    sys.exit(main())

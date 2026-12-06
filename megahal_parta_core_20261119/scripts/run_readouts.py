"""The read-outs of PREREG P6 (no pass rule), from one result of scripts/run_checks.py.

    <pinned python> -I -B -X utf8 scripts/run_readouts.py results/[dev/]CHECKS_<stamp>.json

It reads that result, takes its BASE, and writes READOUTS_<stamp>.json beside it, opened for
exclusive creation (an existing name raises). No read-out can change a verdict (P6). Read-outs
are reported from the registered run only; the copies a development run makes are not
reported (P6, P6.14 part 4).

Where each read-out comes from:
  P6.1, P6.3, P6.4  the walk sets W and WC, walked again here with the streams of P4.6.1 and
                    P4.6.2 under the result's BASE, on tables rebuilt from fresh logs of S and Q
                    in a new run folder under the local folder (the same walks C3, C4, C5 and
                    C7 made in that run);
  P6.2              the seed lines of S and Q, counted here;
  P6.5, P6.6        the evidence of C3 and C5 in the result (C5 "Recorded");
  P6.7, P6.11 to P6.13  the calibration read-outs computed inside C9, copied from the
                    result with their values, ranges and words (P6.14);
  P6.8              the evidence of C9 in the result;
  P6.9              seed text against pool text, computed here: D only, no p-value (S17.11);
  P6.10             the result's module records, check durations and log build times, and the
                    sizes of S and Q counted here.

Standard-library imports come first, then the insert of the folder root, then the imports
from the folder (S20.8, C10.7). It reads no standard input (C10.5).
"""
import hashlib
import json
import pathlib
import statistics
import sys
import time

ROOT = str(pathlib.Path(__file__).resolve().parents[1])
if ROOT not in sys.path:  # -I leaves the folder off sys.path (S20.8)
    sys.path.insert(0, ROOT)

from parta import checks  # noqa: E402
from parta import corpus  # noqa: E402
from parta import estimator  # noqa: E402
from parta import intake  # noqa: E402
from parta import ledger  # noqa: E402
from parta import paths  # noqa: E402
from parta import rng  # noqa: E402
from parta import surface  # noqa: E402
from parta import switches  # noqa: E402
from parta import tables  # noqa: E402
from parta import voice  # noqa: E402
from parta import walk  # noqa: E402

LOCAL = paths.LOCAL_ROOT
SETS = checks.C3_SETS                         # (("W", 1000, 40), ("WC", 200, 3)): P4.6.1, P4.6.2
P6_2_MAXLEN = (40, 3)
P6_9_SEEDS = tuple(range(10))                 # s = 0 to 9
P6_9_LABEL = "voice|seedpool|"                # + str(s)
P6_9_HEARD, P6_9_POOL = (480, 600), (600, 720)  # ORD ranges of the heard and held-out pool blocks
P6_9_NOTE = "D only. No p-value (S17.11; reason under PREREG C9)"
P6_14_RANGES = {
    "P6.7": "no expected range (NO_RANGE)",
    "P6.11": ["f = 1/2: T_obs > 0 and p <= 0.01", "f = 1/4: T_obs > 0 and p <= 0.01",
              "the ordering T_obs(1/1) > T_obs(1/2) > T_obs(1/4) holds"],
    "P6.12": ["p > 0.01"],
    "P6.13": ["at most 12 of the 60 p-values at or below 0.10",
              "at least 18 and at most 42 of them at or below 0.50"],
}


def _hist(values):
    out = {}
    for v in values:
        key = "undefined" if v is None else str(v)
        out[key] = out.get(key, 0) + 1
    return dict(sorted(out.items(), key=lambda kv: (kv[0] == "undefined", kv[0].zfill(8))))


class Cell:
    """What P6.1 counts in one cell (corpus, tau, seed mode) of a walk set; P6.3 too."""

    def __init__(self):
        self.n = 0
        self.whole = 0
        self.x, self.footprint, self.length = [], [], []
        self.cut = {"forward": 0, "backward": 0, "both": 0}
        self.h = {}
        self.reasons = {}
        self.exact = [0, 0]   # P6.3: [whole and uncut, of those whose text is a line's own]

    def add(self, tabs, res, index, originals):
        words = tuple(res.words)
        self.n += 1
        flags = ledger.whole_line_flags(tabs, words)
        self.whole += bool(flags["seed"])
        got = switches.min_switches(words, index, open_start=res.cut_bwd, open_end=res.cut_fwd)
        self.x.append(got["value"] if got["defined"] else None)
        self.footprint.append(ledger.footprint(res.rows))
        self.length.append(len(words))
        self.cut["forward"] += bool(res.cut_fwd)
        self.cut["backward"] += bool(res.cut_bwd)
        self.cut["both"] += bool(res.cut_fwd and res.cut_bwd)
        if res.status != "no_voice":
            h = estimator.H(tabs.by_class["seed"].fwd, words, res.cut_fwd, res.cut_bwd)
            self.h.setdefault(h["scope"], []).append(h["bits_per_word"])
        self.reasons[res.seed_reason] = self.reasons.get(res.seed_reason, 0) + 1
        if flags["seed"] and not (res.cut_fwd or res.cut_bwd):
            self.exact[0] += 1
            text = surface.restore(tabs, words, res.cut_fwd, res.cut_bwd)[0]
            self.exact[1] += text in originals.get(words, ())

    def out(self):
        n = self.n
        return {
            "replies": n,
            "share whole_line.seed": self.whole / n if n else None,
            "X distribution": _hist(self.x),
            "footprint distribution": _hist(self.footprint),
            "share cut": {k: v / n if n else None for k, v in self.cut.items()},
            "reply length in words": {"min": min(self.length), "median": statistics.median(
                self.length), "max": max(self.length)} if n else None,
            "H bits_per_word by scope (never pooled)": {
                scope: {"replies": len(v), "mean": sum(v) / len(v), "min": min(v), "max": max(v)}
                for scope, v in sorted(self.h.items())},
            "share by seed reason": {k: v / n for k, v in sorted(self.reasons.items())},
            "P6.3": {"whole_line.seed and no cut": self.exact[0],
                     "restored text equals a seed line's own text": self.exact[1],
                     "share": self.exact[1] / self.exact[0] if self.exact[0] else None},
        }


def walk_sets(run, sets=SETS):
    """P6.1 and P6.4 (and P6.3 inside them): every reply of W and WC, by cell."""
    cues = corpus.load_cues().texts()
    out = {}
    for name in ("S", "Q"):
        built = run.corpus(name)
        tabs = checks._replay(built["path"])
        voice_lines = dict(tabs.by_class["seed"].lines)
        index = switches.SourceIndex(voice_lines, {lid: "seed" for lid in voice_lines})
        originals = {}
        for text, cls, *_rest in built["items"]:
            if cls == "seed":
                originals.setdefault(intake.intake(text).words, set()).add(text)
        for set_name, count, maxlen in sets:
            for tau in checks.TAU_GRID:
                for mode in checks.SEED_MODES:
                    run_seed = "|".join((run.base, set_name, name, checks._tau_text(tau), mode))
                    cell = Cell()
                    for i in range(count):
                        chooser = rng.StreamChooser(rng.Stream.for_walk(run_seed, i, 0))
                        res = walk.walk(tabs, intake.intake(cues[i]).words, tau=tau,
                                        seed_mode=mode, maxlen=maxlen, chooser=chooser)
                        cell.add(tabs, res, index, originals)
                    key = "%s %s %s %s" % (set_name, name, checks._tau_text(tau), mode)
                    out[key] = cell.out()
    return out


def long_lines(run):
    """P6.2: the voice lines of S and Q with maxlen words or more, at maxlen 40 and 3."""
    out = {}
    for name in ("S", "Q"):
        lines = checks._replay(run.corpus(name)["path"]).by_class["seed"].lines
        for maxlen in P6_2_MAXLEN:
            out["%s maxlen %d" % (name, maxlen)] = sum(1 for w in lines.values() if len(w) >= maxlen)
        out["%s voice lines" % name] = len(lines)
    return out


def seed_against_pool(base, seeds=P6_9_SEEDS):
    """P6.9: voice training items the lines of S with even index, held-out seed items those
    with odd index; heard training items the lines of the blocks ORD[480:600], held-out pool
    items those of ORD[600:720]. D of each held-out set taken as one block, per subsample
    seed, and the mean over the seeds. D only, no p-value."""
    texts = corpus.load_seed().texts()
    seed_items = [("S:%d" % i, text) for i, text in enumerate(texts)]
    blocks, file_order = checks._c9_blocks()
    ordered = rng.shuffle(file_order, rng.Stream.labelled(base, checks.C9_ORDER_LABEL))

    def lines_of(first, last):
        return [item for block_id in ordered[first:last] for item in blocks[block_id]]
    got = voice._d_over_subsamples(
        seed_items[0::2], lines_of(*P6_9_HEARD),
        {"held-out seed": seed_items[1::2], "held-out pool": lines_of(*P6_9_POOL)},
        base, [P6_9_LABEL + str(s) for s in seeds])
    return {"label": P6_9_NOTE, "labels": [P6_9_LABEL + str(s) for s in seeds],
            "mean D": got["mean"], "D per subsample seed": got["values"],
            "sizes": {"voice training": len(seed_items[0::2]), "held-out seed": len(seed_items[1::2]),
                      "heard training": len(lines_of(*P6_9_HEARD)),
                      "held-out pool": len(lines_of(*P6_9_POOL))}}


def sizes(run):
    """P6.10: the sizes of S and Q: lines, lines per class, word types of the voice."""
    out = {}
    for name in ("S", "Q"):
        built = run.corpus(name)
        per = {}
        for _text, cls, *_rest in built["items"]:
            per[cls] = per.get(cls, 0) + 1
        tabs = checks._replay(built["path"])
        out[name] = {"lines": len(built["items"]), "lines per class": per,
                     "word types of the voice": len(tables.voice_vocab(tabs))}
    return out


def from_result(result):
    """The read-outs that the result already holds (P6.5 to P6.8, P6.10, P6.11 to P6.13)."""
    rows = result.get("checks") or {}

    def ev(cid):
        return (rows.get(cid) or {}).get("evidence") or {}
    c3 = ev("C3").get("evidence") or {}
    b1, b2 = c3.get("b1") or {}, c3.get("b2") or {}
    b1_rows = b1.get("leaves") or []
    c9 = ev("C9")
    readouts = result.get("calibration read-outs (P6.7, P6.11 to P6.13; P6.14)") or {}
    return {
        "P6.5": {
            "b1 leaves per enumeration (total, largest)": [
                sum(r[-1] for r in b1_rows), max((r[-1] for r in b1_rows), default=None)],
            "b2 leaves (total, largest)": [b2.get("leaves"),
                                           b2.get("largest enumeration (leaves; read-out P6.5)")],
            "replies C3.6 left out": b2.get("left out of the CHK comparison (C3.6)"),
            "b2 candidates with w_int 0 beside a positive one, input (i); each such word is "
            "also an input (ii) start of its own": b2.get(
                "candidates with w_int 0 beside a positive one (i)")},
        "P6.6": (ev("C5").get("recorded") or {}),
        "P6.7 and P6.11 to P6.13": {
            key: {"values and words": readouts.get(key), "expected range": P6_14_RANGES[key]}
            for key in ("P6.7", "P6.11", "P6.12", "P6.13")},
        "OUTSIDE_RANGE (P6.14 part 3)": result.get("outside_range (P6.14 part 3)"),
        "P6.8": c9.get("readout_P6_8"),
        "P6.10": {"first-statement modules": result.get("first-statement modules"),
                  "modules loaded after it": result.get("modules loaded after it"),
                  "check durations (s)": {cid: (row or {}).get("seconds")
                                          for cid, row in rows.items()},
                  "corpus log build seconds": result.get("corpus log build seconds (P4.1.1)")},
    }


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    if len(argv) != 1:
        print("usage: run_readouts.py results/[dev/]CHECKS_<stamp>.json")
        return 2
    source = pathlib.Path(argv[0])
    data = source.read_bytes()
    result = json.loads(data.decode("utf-8"))
    base, stamp = result["BASE"], result["stamp"]
    out_path = source.parent / ("READOUTS_%s.json" % stamp)
    if out_path.exists():
        raise FileExistsError(str(out_path))
    begin = time.perf_counter()
    folder = paths.new_run_dir("readouts_%s_%s" % (stamp, time.strftime(
        "%Y%m%dT%H%M%SZ", time.gmtime())), root=LOCAL)
    run = checks.Run(folder, base=base)
    for name in ("S", "Q"):
        run.build(name)
    out = {"result file": source.name, "result sha256": hashlib.sha256(data).hexdigest(),
           "mode": result.get("mode"), "BASE": base, "run folder": folder.name,
           "reported": result.get("mode") == "registered",
           "note": "No read-out has a pass rule or changes a verdict (P6). A development "
                   "run's copies are not reported (P6, P6.14 part 4)."}
    out.update(from_result(result))
    sets = walk_sets(run)
    out["P6.1"] = {k: {key: v for key, v in cell.items() if key != "P6.3"}
                   for k, cell in sets.items() if k.startswith("W ")}
    out["P6.2"] = long_lines(run)
    out["P6.3"] = {k: cell["P6.3"] for k, cell in sets.items() if k.startswith("W ")}
    out["P6.4"] = {k: {key: v for key, v in cell.items() if key != "P6.3"}
                   for k, cell in sets.items() if k.startswith("WC ")}
    out["P6.9"] = seed_against_pool(base)
    out["P6.10"]["sizes"] = sizes(run)
    out["seconds"] = round(time.perf_counter() - begin, 3)
    with open(out_path, "xb") as handle:          # exclusive creation
        handle.write(json.dumps(out, sort_keys=True, ensure_ascii=False, indent=1).encode("utf-8"))
    print("read-outs: %s" % out_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())

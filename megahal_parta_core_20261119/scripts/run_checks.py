# scripts/run_checks.py: the one run of the checks C0 to C10 (PREREG P2.3 to P2.5, P4.3,
# P4.9, P5, P8, P9; BUILD_SPEC S20.8 to S20.10).
#
#     <pinned python> -I -B -X utf8 scripts/run_checks.py --dev          development run
#     <pinned python> -I -B -X utf8 scripts/run_checks.py --registered   the registered run
#
# No other option exists. In order:
#  1. freeze.verify(require=("spec", "code")) in this process (never freeze.py as a command,
#     P2.4). --registered refuses to start unless it passes (P2.5), refuses while
#     results/RUN_HASHES.jsonl holds a registered start line whose stamp no AMENDMENT_<tag>.md
#     and no VOID_<tag>.md quotes (P8.9), and takes its seed "parta-core|" + h from
#     freeze.registered_base_hash() (P4.3.2). --dev takes the development seed (P4.3.1); in a
#     development run made before the stage-2 freeze the error "required stage is not
#     frozen: code" is recorded and is not a mismatch (P2.4, P8.4).
#  2. P8.11: the seed and the sha256 of every freeze file are compared with every earlier
#     result named in results/RUN_HASHES.jsonl and under results/dev/.
#  3. A new run folder under the local folder; the start line in results/RUN_HASHES.jsonl
#     (mode, UTC stamp, BASE, run folder) before the first check (P4.9.1).
#  4. The logs of S and Q are built once and timed (P4.1.1).
#  5. The twelve checks, in the order of P9.1, each timed. Every check runs, whatever an
#     earlier one gave. An exception inside a check is that check's FAIL with the traceback
#     kept, except an input-hash mismatch (errors.InputHashError), which is VOID (P5, P8.5,
#     P8.14). c10 runs last, on the whole run.
#  6. The fixture items compared per group against meta.counts (P4.8.3).
#  7. The freeze check again (P2.4); the audit counts at the end; the VOID conditions of P8;
#     the verdict words of P9 (DEV_ prefix in a development run, P9.4).
#  8. The result results/[dev/]CHECKS_<stamp>.json, opened for exclusive creation, with the
#     fields of P4.9.2; then the result line (file, sha256, mode, the same stamp).
# platform.platform() and platform.uname() are never called (P4.9.3, S20.10).
#
# Statement order (PREREG C10 "Mechanisms"): 1. the first statement imports sys and the
# next records sys.modules as (name, file, path entries) before anything else is imported;
# 2. the audit hook, between the BEGIN and END marker lines, byte-equal to the blocks of
# tests/conftest.py and scripts/child_determinism.py (lead's ruling B9); it needs only sys
# and os, both loaded at start-up; 3. the other standard-library imports; 4. the sys.path
# insert of the folder root; 5. the imports from the folder.
import sys
FIRST_MODULES = sorted([name, getattr(module, "__file__", None),
                        [str(p) for p in (getattr(module, "__path__", None) or [])]]
                       for name, module in list(sys.modules.items()))
import os

# ---- PARTA AUDIT HOOK: BEGIN (PREREG C10) ----
_AUDIT_ROOTS = (
    # the folder, then the local folder; absolute and case-normalised
    os.path.normcase(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    os.path.normcase(os.path.abspath(
        "C:/Users/roypo/Desktop/IdenityExperiments_local/megahal_parta_core_20261119")),
)
_AUDIT_KEEP = 20  # the first 20 events of each kind are kept
_AUDIT_WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_TRUNC
_AUDIT_PATH_ARGS = {  # event -> which arguments are paths
    "os.mkdir": (0,), "os.rmdir": (0,), "os.remove": (0,), "os.rename": (0, 1),
    "shutil.copyfile": (0, 1), "shutil.copymode": (0, 1), "shutil.copystat": (0, 1),
    "shutil.copytree": (0, 1), "shutil.move": (0, 1), "shutil.rmtree": (0,),
    "shutil.chown": (0,), "shutil.make_archive": (0, 2, 3), "shutil.unpack_archive": (0, 1),
}
_AUDIT_PROCESS = ("subprocess.Popen", "os.system", "os.exec", "os.spawn", "os.posix_spawn")
AUDIT = {
    "write_open_outside": {"count": 0, "first": []},
    "file_change_outside": {"count": 0, "first": []},
    "socket": {"count": 0, "first": []},
    "process": {"count": 0, "first": []},
    "hook_errors": {"count": 0, "first": []},
    "events_seen": 0,
}


def _audit_outside(path):
    """True when `path` (str, bytes or os.PathLike) lies under neither root."""
    p = os.fsdecode(path).replace("/", "\\")
    if p.startswith("\\\\?\\"):  # the extended-length prefix is not part of the path
        p = p[4:]
    p = os.path.normcase(os.path.abspath(p))
    for root in _AUDIT_ROOTS:
        if p == root or p.startswith(root + "\\"):
            return False
    return True


def _audit_kind(event, args):
    """(kind, detail) when the rules of C10 count this event, else None. Changes nothing."""
    if event == "open":
        path, mode, flags = args[0], args[1], args[2]
        if isinstance(path, int):  # a file descriptor that is already open
            return None
        writes = (isinstance(mode, str) and any(c in mode for c in "wax+")) or (
            isinstance(flags, int) and flags & _AUDIT_WRITE_FLAGS != 0)
        if writes and _audit_outside(path):
            return "write_open_outside", [event, os.fsdecode(path), mode, flags]
        return None
    if event.startswith("socket."):
        plain = [a for a in args if type(a).__module__ not in ("socket", "_socket")]
        return "socket", [event, repr(plain)[:300]]  # the socket object itself is left out
    if event in _AUDIT_PATH_ARGS or event.startswith("shutil."):
        where = _AUDIT_PATH_ARGS.get(event, range(len(args)))
        paths = [args[i] for i in where
                 if i < len(args) and isinstance(args[i], (str, bytes, os.PathLike))]
        bad = [os.fsdecode(p) for p in paths if _audit_outside(p)]
        if bad:
            return "file_change_outside", [event] + bad
        return None
    if event in _AUDIT_PROCESS or event.startswith("os.startfile"):
        if event == "subprocess.Popen":  # (executable, args, cwd, env); on Windows `args`
            argv = args[1]               # is one command-line string and executable is None
            argv = [str(a) for a in argv] if isinstance(argv, (list, tuple)) else str(argv)
            return "process", [event, None if args[0] is None else str(args[0]), argv]
        return "process", [event, repr(args)[:300]]
    return None


def _audit_record(state, event, args):
    """Count one event in `state` (a dict shaped like AUDIT). Never raises."""
    try:
        state["events_seen"] += 1
        hit = _audit_kind(event, args)
        if hit is not None:
            bucket = state[hit[0]]
            bucket["count"] += 1
            if len(bucket["first"]) < _AUDIT_KEEP:
                bucket["first"].append(hit[1])
    except Exception as exc:  # the hook must never stop the operation it watches
        try:
            state["hook_errors"]["count"] += 1
            if len(state["hook_errors"]["first"]) < _AUDIT_KEEP:
                state["hook_errors"]["first"].append([str(event), repr(exc)[:300]])
        except Exception:
            pass


def _audit_hook(event, args):
    _audit_record(AUDIT, event, args)


sys.addaudithook(_audit_hook)
# ---- PARTA AUDIT HOOK: END ----
import hashlib  # noqa: E402
import json  # noqa: E402
import pathlib  # noqa: E402
import time  # noqa: E402
import traceback  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:  # -I leaves the folder off sys.path (S20.8)
    sys.path.insert(0, ROOT)

import freeze  # noqa: E402
from parta import checks  # noqa: E402
from parta import errors  # noqa: E402
from parta import paths  # noqa: E402
from tests import isolation  # noqa: E402

FOLDER = pathlib.Path(ROOT)          # the folder; results/ lives here (P4.9.1)
LOCAL = paths.LOCAL_ROOT             # run folders are made under the local folder
MODES = {"--dev": "dev", "--registered": "registered"}          # P2.3: no other option
CORPORA = ("S", "Q")                 # built once per run and timed (P4.1.1)
# PREREG P9.1: the twelve checks in order: (id, function name, what it takes)
CHECKS = (("C0", "c0", "base"), ("C1", "c1", "run"), ("C1b", "c1b", "run"),
          ("C2", "c2", "run"), ("C3", "c3", "run"), ("C4", "c4", "run"), ("C5", "c5", "run"),
          ("C6", "c6", "run"), ("C7", "c7", "run"), ("C8", "c8", "run"), ("C9", "c9", "base"),
          ("C10", "c10", "audit"))
# PREREG P4.8.4: the checks each group of FIXTURES.json serves
SERVES = {"tiny": ("C1", "C1b", "C2", "C3", "C4", "C5"), "overlap": ("C3", "C4", "C5"),
          "mixed": ("C4", "C5"), "guard_cuts": ("C3", "C4", "C5", "C7", "C8"),
          "edge_cases": ("C3", "C4", "C5"), "seed_rule": ("C3", "C8"),
          "canonical_bytes": ("C6", "C8"), "surface": ("C7",), "c8_degenerate": ("C8",),
          "misc": ("C0", "C9"), "c0_intake": ("C0",), "c6_session": ("C6",),
          "generators": ("C1", "C1b", "C2", "C3", "C5")}
NOT_FROZEN_CODE = "required stage is not frozen: code"   # P2.4, P8.4
NOT_COMPARED = "fixture items not compared"              # P4.8.3
C9_3_WORDS = "FAIL (statistical part; no a-priori rate was computed)"   # P9.2
WORDS = ("VOID", "INSTRUMENT_CHECKS_PASS", "INSTRUMENT_CHECKS_FAIL")    # P9.3
DEV_PREFIX = "DEV_"                                                     # P9.4
FREEZE_FILE_PREFIXES = ("FROZEN_SPEC", "FROZEN_CODE")


class Refused(Exception):
    """The run does not start (P2.5, P8.9, P4.3.2). Nothing is written."""


def utc_stamp():
    return time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def run_hashes():
    return FOLDER / "results" / "RUN_HASHES.jsonl"


def read_run_hashes():
    """The lines of results/RUN_HASHES.jsonl as objects ([] when it does not exist)."""
    path = run_hashes()
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_bytes().decode("utf-8").split("\n") if line]


def append_line(obj):
    """Append one line to results/RUN_HASHES.jsonl (P4.9.1)."""
    path = run_hashes()
    path.parent.mkdir(exist_ok=True)
    with open(path, "ab") as handle:
        handle.write(json.dumps(obj, sort_keys=True, ensure_ascii=False).encode("utf-8") + b"\n")


# ---------------------------------------------------------------------------- the freeze
def freeze_outcome(mode):
    """freeze.verify(require=("spec", "code")) in this process (P2.4). Returns (passes,
    mismatch, the outcome). In a development run the error NOT_FROZEN_CODE is recorded and
    is not a mismatch (P8.4)."""
    try:
        found = freeze.verify(require=("spec", "code"))
    except Exception:
        found = {"ok": False, "changed": [], "missing": [], "extra": [],
                 "errors": ["freeze.verify raised: " + traceback.format_exc()]}
    errs = list(found.get("errors", []))
    if mode == "dev":
        errs = [e for e in errs if e != NOT_FROZEN_CODE]
    mismatch = bool(found.get("changed") or found.get("missing") or found.get("extra") or errs)
    return bool(found.get("ok")), mismatch, found


def freeze_files():
    """The sha256 of FROZEN_SPEC.json, of every code freeze file and of every amendment
    file that exists in the folder (P4.9.2)."""
    out = {}
    for path in sorted(FOLDER.iterdir()):
        if path.is_file() and (any(path.name.startswith(p) for p in FREEZE_FILE_PREFIXES)
                               or freeze.AMENDMENT_FILE_RE.match(path.name)):
            if path.suffix in (".json", ".md"):
                out[path.name] = sha256_file(path)
    return out


def unquoted_registered_starts():
    """P8.9: the stamps of registered start lines that no AMENDMENT_<tag>.md and no
    VOID_<tag>.md in the folder quotes."""
    notes = ""
    for path in sorted(FOLDER.iterdir()):
        if path.is_file() and path.suffix == ".md" and (
                freeze.AMENDMENT_RE.match(path.name) or path.name.startswith("VOID_")):
            notes += path.read_bytes().decode("utf-8", "replace")
    return [line["stamp"] for line in read_run_hashes()
            if line.get("line") == "start" and line.get("mode") == "registered"
            and line.get("stamp") not in notes]


def earlier_results():
    """{relative name: the parsed result} of every earlier result: those named by result
    lines of results/RUN_HASHES.jsonl and every CHECKS_*.json under results/dev/ (P8.11).
    Also returns what P8.10 and P8.13 look at, for the record."""
    named, on_disk, unfinished = {}, {}, []
    lines = read_run_hashes()
    results = {line.get("stamp") for line in lines if line.get("line") == "result"}
    for line in lines:
        if line.get("line") == "start" and line.get("stamp") not in results:
            unfinished.append(line.get("stamp"))
        if line.get("line") == "result" and isinstance(line.get("file"), str):
            path = FOLDER / line["file"]
            on_disk[line["file"]] = path.is_file() and sha256_file(path) == line.get("sha256")
            named[line["file"]] = path
    dev = FOLDER / "results" / "dev"
    if dev.is_dir():
        for path in sorted(dev.glob("CHECKS_*.json")):
            named.setdefault(path.relative_to(FOLDER).as_posix(), path)
    parsed = {}
    for name, path in sorted(named.items()):
        try:
            parsed[name] = json.loads(path.read_bytes().decode("utf-8"))
        except (OSError, ValueError):
            parsed[name] = None
    return parsed, {"result lines whose file matches by sha256 (P8.10)": on_disk,
                    "start lines with no result line (P8.13)": unfinished}


def compare_earlier(parsed, files, registered_seed):
    """P8.11: the freeze files whose sha256 differs between this run and an earlier result
    that records it, and the registered results whose seed is not the one P4.3.2 gives."""
    differ, seeds = [], []
    for name, res in parsed.items():
        if not isinstance(res, dict):
            continue
        for file, sha in (res.get("freeze_files") or {}).items():
            if file in files and files[file] != sha:
                differ.append([name, file])
        if (res.get("mode") == "registered" and registered_seed is not None
                and res.get("BASE") != registered_seed):
            seeds.append(name)
    return differ, seeds


# ---------------------------------------------------------------------------- checks
def is_hash_error(exc):
    """An input-hash mismatch anywhere in the exception's chain (P8.5)."""
    seen = set()
    while exc is not None and id(exc) not in seen:
        if isinstance(exc, errors.InputHashError):
            return True
        seen.add(id(exc))
        exc = exc.__cause__ or exc.__context__
    return False


def plain(obj):
    """`obj` with every dict key a string, tuples and sets as lists, and any value JSON
    cannot write as its repr. Changes no value JSON can write."""
    if isinstance(obj, dict):
        return {(k if isinstance(k, str) else (json.dumps(k) if isinstance(k, (int, float, bool))
                                               or k is None else repr(k))): plain(v)
                for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [plain(x) for x in obj]
    if isinstance(obj, (set, frozenset)):
        return sorted((plain(x) for x in obj), key=repr)
    if obj is None or isinstance(obj, (str, int, float, bool)):
        return obj
    return repr(obj)


def jsonable(obj):
    """The evidence as JSON (see plain)."""
    return json.loads(json.dumps(plain(obj), sort_keys=True, ensure_ascii=False))


def call_check(cid, fname, takes, run):
    """One check, timed. Returns its row: result, exception (traceback) and hash error."""
    start = time.perf_counter()
    row = {"result": None, "exception": None, "input_hash_error": False}
    try:
        function = getattr(checks, fname)
        if takes == "base":
            got = function(run.base)
        elif takes == "audit":
            got = function(run, AUDIT, FIRST_MODULES)
        else:
            got = function(run)
        if not isinstance(got, dict) or not isinstance(got.get("pass"), bool):
            raise TypeError("%s returned no {'pass': bool, ...}" % fname)
        row["result"] = jsonable(got)
    except Exception as exc:          # P5: the check FAILs, with the traceback kept
        row["exception"] = traceback.format_exc()
        row["input_hash_error"] = is_hash_error(exc)
    row["seconds"] = round(time.perf_counter() - start, 3)
    return row


def fixture_counts(rows, fixtures):
    """P4.8.3: the distinct items compared per group, against meta.counts. Returns
    ({group: {...}}, {check: [reasons]})."""
    groups, counts = fixtures["groups"], fixtures["meta"]["counts"]
    compared = {group: set() for group in SERVES}
    for row in rows.values():
        got = (row["result"] or {}).get("fixture_items") or {}
        for group, names in got.items():
            if group in compared:
                compared[group].update(names)
    out, failed = {}, {}
    for group, serves in SERVES.items():
        items = set(groups[group]["items"])
        seen = compared[group] & items
        left = sorted(items - seen)
        out[group] = {"compared": len(seen), "meta.counts": counts[group], "left out": left,
                      "names that are not items": sorted(compared[group] - items),
                      "equal": len(seen) == counts[group]}
        if len(seen) != counts[group]:
            for cid in serves:
                failed.setdefault(cid, []).append("%s: %s (%s)" % (NOT_COMPARED, group, left))
    return out, failed


def verdicts(rows, fixture_failed):
    """P9.1, P9.2: PASS or FAIL per check, with the failing parts."""
    out = {}
    for cid, _fname, _takes in CHECKS:
        row = rows[cid]
        res = row["result"]
        failing = []
        if row["exception"] is not None:
            failing.append("exception inside the check (traceback kept)")
        elif not res["pass"]:
            parts = res.get("parts") or {}
            for part, ok in parts.items():
                if ok is False:
                    failing.append(part + " " + C9_3_WORDS if part == "C9.3" else part)
            if not failing:
                failing.append("pass is false (no numbered part named)")
        failing += fixture_failed.get(cid, [])
        out[cid] = {"verdict": "FAIL" if failing else "PASS", "failing": failing}
    return out


def child_reports(run):
    """{name: report or None} of the children of C6.7 (run.children, kept by c6)."""
    if run is None or run.children is None:
        return {}
    return {name: child.get("report") for name, child in run.children.items()}


def void_reasons(state):
    """Every condition of P8 that holds, as text."""
    reasons = []
    audit, kids, c10 = state["audit"], state["children"], state["c10_parts"]
    outside = ("write_open_outside", "file_change_outside", "socket")
    if audit["socket"]["count"] or any(
            isinstance(k, dict) and k.get("audit", {}).get("socket", {}).get("count")
            for k in kids.values()):
        reasons.append("P8.1: a socket event (C10.1)")
    if any(audit[kind]["count"] for kind in outside[:2]) or any(
            isinstance(k, dict) and any(k.get("audit", {}).get(kind, {}).get("count")
                                        for kind in outside[:2]) for k in kids.values()):
        reasons.append("P8.2: a write or file change outside the two folders (C10.1)")
    launches = [checks._c10_launch_ok(d) for d in audit["process"]["first"]]
    if (audit["process"]["count"] != 3 or not all(launches) or any(
            isinstance(k, dict) and k.get("audit", {}).get("process", {}).get("count")
            for k in kids.values())):
        reasons.append("P8.3: a process other than the three children of C6.7 (C10.2)")
    for part, clause in (("C10.1", "P8.1/P8.2"), ("C10.2", "P8.3"), ("C10.3", "P8.7"),
                         ("C10.4", "P8.8")):
        if c10 is None:
            if part in ("C10.3", "C10.4"):
                reasons.append("%s: %s was not judged (C10 gave no result)" % (clause, part))
        elif c10.get(part) is not True:
            reasons.append("%s: %s failed" % (clause, part))
    if state["freeze_start_mismatch"]:
        reasons.append("P8.4: the freeze check at the start reports a mismatch")
    if state["freeze_end_mismatch"]:
        reasons.append("P8.4: the freeze check at the end reports a mismatch")
    if state["hash_errors"]:
        reasons.append("P8.5: an input file failed its hash on load: %s" % state["hash_errors"])
    if state["interpreter_differs"]:
        reasons.append("P8.6: another interpreter or other flags: %s"
                       % state["interpreter_differs"])
    if state["p8_11"]:
        reasons.append("P8.11: %s" % state["p8_11"])
    if state["p8_12"]:
        reasons.append("P8.12: %s" % state["p8_12"])
    return reasons


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    if len(argv) != 1 or argv[0] not in MODES:
        print("usage: run_checks.py --dev | --registered (PREREG P2.3)")
        return 2
    mode = MODES[argv[0]]
    stamp = utc_stamp()
    started = time.perf_counter()
    try:
        state = start(mode, stamp)
    except Refused as exc:
        print("REFUSED: %s" % exc)
        return 3
    return finish(state, started)


def start(mode, stamp):
    """Everything before the first check: freeze check, refusals, seed, P8.11, run folder
    and start line. Raises Refused before anything is written."""
    passes, mismatch, found = freeze_outcome(mode)
    h = None
    if mode == "registered":
        if not passes:
            raise Refused("the freeze check of P2.4 does not pass (P2.5): %s"
                          % {k: found.get(k) for k in ("changed", "missing", "extra", "errors")})
        open_starts = unquoted_registered_starts()
        if open_starts:
            raise Refused("a registered start line that no amendment and no VOID note quotes "
                          "(P8.9): %s" % open_starts)
        try:
            h = freeze.registered_base_hash()
        except Exception as exc:
            raise Refused("the registered seed cannot be derived (P4.3.2): %s" % exc)
        base = "parta-core|" + h
    else:
        base = checks.DEV_SEED
    files = freeze_files()
    code = (found.get("stages") or {}).get("code") or {}
    registered_seed = (None if code.get("registered_base_hash") is None
                       else "parta-core|" + code["registered_base_hash"])
    parsed, record = earlier_results()
    differ, seeds = compare_earlier(parsed, files, registered_seed)
    if mode == "registered" and base != registered_seed:
        seeds.append("this run")
    p8_11 = []
    if differ:
        p8_11.append("freeze files whose sha256 differs from an earlier result: %s" % differ)
    if seeds:
        p8_11.append("registered results whose seed is not the one P4.3.2 gives: %s" % seeds)
    folder = paths.new_run_dir("run_%s_%s" % (mode, stamp), root=LOCAL)
    append_line({"line": "start", "mode": mode, "stamp": stamp, "BASE": base,
                 "run_folder": folder.name})
    return {"mode": mode, "stamp": stamp, "base": base, "h": h, "folder": folder,
            "freeze_start": found, "freeze_start_mismatch": mismatch, "freeze_files": files,
            "earlier results compared (P8.11)": sorted(parsed), "earlier": record,
            "p8_11": p8_11}


def finish(state, started):
    """The run after its start line: logs, checks, VOID conditions, verdicts, the result."""
    mode, stamp = state["mode"], state["stamp"]
    run = checks.Run(state["folder"], base=state["base"])
    build_seconds, build_errors, hash_errors = {}, {}, []
    for name in CORPORA:
        begin = time.perf_counter()
        try:
            run.build(name)
        except Exception as exc:
            build_errors[name] = traceback.format_exc()
            if is_hash_error(exc):
                hash_errors.append("corpus log " + name)
        build_seconds[name] = round(time.perf_counter() - begin, 3)
    main_interp = isolation.interpreter()
    rows = {}
    for cid, fname, takes in CHECKS:
        print("%s: %s ..." % (time.strftime("%H:%M:%S"), cid), flush=True)
        rows[cid] = call_check(cid, fname, takes, run)
        if rows[cid]["input_hash_error"]:
            hash_errors.append(cid)
        res = rows[cid]["result"]
        print("    %s in %.1f s" % ("exception" if res is None else
                                    ("pass" if res["pass"] else "fail"),
                                    rows[cid]["seconds"]), flush=True)
    fixtures = checks.fixtures()
    counted, fixture_failed = fixture_counts(rows, fixtures)
    board = verdicts(rows, fixture_failed)
    kids = child_reports(run)
    p8_12 = []
    for name, _suffix in checks.C6_7_CHILDREN:
        child = (run.children or {}).get(name)
        if child is None or not child.get("complete"):
            p8_12.append("child %s did not report in full" % name)
        rep = kids.get(name)
        differs = isolation.interpreter_differs(rep.get("interpreter") if isinstance(rep, dict)
                                                else None)
        if differs:
            p8_12.append("child %s reported another interpreter: %s" % (name, differs))
    passes_end, mismatch_end, found_end = freeze_outcome(mode)
    c10 = rows["C10"]["result"]
    void = void_reasons({
        "audit": AUDIT, "children": kids,
        "c10_parts": None if c10 is None else c10.get("parts"),
        "freeze_start_mismatch": state["freeze_start_mismatch"],
        "freeze_end_mismatch": mismatch_end, "hash_errors": hash_errors,
        "interpreter_differs": isolation.interpreter_differs(main_interp),
        "p8_11": state["p8_11"], "p8_12": p8_12})
    if void:
        word = WORDS[0]
    elif all(board[cid]["verdict"] == "PASS" for cid, _f, _t in CHECKS):
        word = WORDS[1]
    else:
        word = WORDS[2]
    overall = (DEV_PREFIX + word) if mode == "dev" else word
    c9 = rows["C9"]["result"] or {}
    files_written = {}
    for path in sorted(state["folder"].rglob("*")):
        if path.is_file():
            files_written[path.relative_to(state["folder"]).as_posix()] = sha256_file(path)
    result = {
        "mode": mode, "stamp": stamp, "run_folder": state["folder"].name,
        "BASE": state["base"], "h": state["h"],
        "overall": overall, "void_conditions": void,
        "outside_range (P6.14 part 3)": c9.get("outside_range"),
        "checks": {cid: dict(board[cid], seconds=rows[cid]["seconds"],
                             evidence=rows[cid]["result"], traceback=rows[cid]["exception"],
                             input_hash_error=rows[cid]["input_hash_error"])
                   for cid, _f, _t in CHECKS},
        "fixture items compared per group (P4.8.3)": counted,
        "calibration read-outs (P6.7, P6.11 to P6.13; P6.14)": c9.get("calibration_readouts"),
        "interpreter": main_interp,
        "python.exe sha256": sha256_file(sys.executable),
        "first-statement modules": FIRST_MODULES,
        "modules loaded after it": isolation.module_records(skip=[r[0] for r in FIRST_MODULES]),
        "audit": {"main": jsonable(AUDIT),
                  "children": {name: (rep or {}).get("audit") for name, rep in kids.items()}},
        "children": {name: {k: v for k, v in child.items() if k != "report"}
                     for name, child in (run.children or {}).items()},
        "freeze check at the start": state["freeze_start"],
        "freeze check at the end": found_end,
        "freeze_files": state["freeze_files"],
        "earlier results compared (P8.11)": state["earlier results compared (P8.11)"],
        "earlier results (P8.10, P8.13; recorded)": state["earlier"],
        "corpus log build seconds (P4.1.1)": build_seconds,
        "corpus log build errors": build_errors,
        "log and ledger files written under the local folder (sha256)": files_written,
        "seconds": round(time.perf_counter() - started, 3),
        "development run: read-outs here are not reported (P6, P6.14 part 4)": mode == "dev",
    }
    folder = FOLDER / "results" / ("dev" if mode == "dev" else "")
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / ("CHECKS_%s.json" % stamp)
    body = json.dumps(jsonable(result), sort_keys=True, ensure_ascii=False, indent=1).encode("utf-8")
    with open(out, "xb") as handle:         # exclusive creation: an existing name raises
        handle.write(body)
    append_line({"line": "result", "mode": mode, "stamp": stamp,
                 "file": out.relative_to(FOLDER).as_posix(),
                 "sha256": hashlib.sha256(body).hexdigest()})
    print("result: %s" % out.relative_to(FOLDER).as_posix())
    for cid, _f, _t in CHECKS:
        print("  %-4s %s %s" % (cid, board[cid]["verdict"], "; ".join(board[cid]["failing"])))
    for reason in void:
        print("  VOID: %s" % reason)
    if result["outside_range (P6.14 part 3)"]:
        print("  OUTSIDE_RANGE: %s" % result["outside_range (P6.14 part 3)"])
    print("overall: %s" % overall)
    return 0 if word == WORDS[1] else 1


if __name__ == "__main__":
    sys.exit(main())

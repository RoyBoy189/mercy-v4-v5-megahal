# scripts/child_determinism.py: one child process of PREREG C6.7 (BUILD_SPEC S20.9).
#
# Started three times by parta/checks.py (C6.7), always as
#     <pinned python> -I -B -X utf8 scripts/child_determinism.py <run_seed> <run folder>
# with pipes for its output. It builds its own log of corpus S in <run folder> and, for each
# tau of the grid (0/1, 1/2, 1/1, in that order), runs the 500 scripted steps of FX16's
# child script on a fresh copy of that log: CUE[0] to CUE[499], class partner:human,
# session c6c, turn = the step index, mode input_word, maxlen 40, run seed <run_seed>.
# It prints one JSON object to standard output and nothing else: hash("a"); per tau the
# sha256 of its log file, of its canonical table bytes, of its ledger.jsonl and of its
# reply texts joined by "\n" (with the paths of the two files); the counts of its audit
# hook; its first-statement module record and the modules loaded after it; and the
# values of P3.6 that P8.6 compares. The main process judges all of it (C6.7, C10, P8.6,
# P8.12); this script judges nothing.
#
# Statement order (PREREG C10 "Mechanisms"): 1. the first statement imports sys and the
# next records sys.modules as (name, file, path entries) before anything else is imported;
# 2. the audit hook, between the BEGIN and END marker lines, byte-equal to the blocks of
# tests/conftest.py and scripts/run_checks.py (lead's ruling B9); it needs only sys and os,
# both loaded at start-up; 3. the other standard-library imports; 4. the sys.path insert of
# the folder root; 5. the imports from the folder. It reads no standard input (C10.5).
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
import traceback  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:  # -I leaves the folder off sys.path (S20.8)
    sys.path.insert(0, ROOT)

from parta import corpus  # noqa: E402
from parta import driver  # noqa: E402
from parta import paths  # noqa: E402
from parta import tables  # noqa: E402
from parta.log import LineLog  # noqa: E402
from tests import isolation  # noqa: E402

TAUS = ((0, 1), (1, 2), (1, 1))          # PREREG P4.2.1, in this order (FX16 child_c)
STEPS = 500                              # CUE[0] to CUE[499] (C6.7, FX16 child_c)
SESSION, CLASS, MODE, MAXLEN = "c6c", "partner:human", "input_word", 40


def sha(data):
    return hashlib.sha256(data).hexdigest()


def tau_text(tau):
    return "%d/%d" % tau


def build_s(folder):
    """The child's own log of corpus S, by corpus intake (S16.6). Returns its path."""
    path = paths.new_run_dir("corpus_S", root=folder) / "log.jsonl"
    driver.intake_corpus(LineLog(path), tables.Replayer(), corpus.load_seed().items())
    return path


def run_tau(folder, s_log, run_seed, tau, cues, steps=STEPS):
    """The scripted steps at one tau on a fresh copy of the log of S. Returns the four
    sha256 values and the paths of the log and ledger files."""
    here = paths.new_run_dir("tau_%d_%d" % tau, root=folder)
    log_path, ledger_path = here / "log.jsonl", here / "ledger.jsonl"
    log_path.write_bytes(s_log.read_bytes())                 # a fresh copy (S16.7)
    log, replayer = LineLog(log_path), tables.Replayer()
    for event in log.events():
        replayer.apply(event)
    cfg = driver.RunConfig(run_seed, tau, MODE, MAXLEN)
    texts = []
    for k in range(steps):
        record = driver.scripted_step(log, replayer, (cues[k], CLASS, SESSION, k), cfg,
                                      ledger_path)
        texts.append(record["text"])
    return {"log": sha(log_path.read_bytes()),
            "tables": sha(tables.canonical_bytes(replayer.tables)),
            "ledger": sha(ledger_path.read_bytes()),
            "replies": sha("\n".join(texts).encode("utf-8")),
            "steps": steps, "log_path": str(log_path), "ledger_path": str(ledger_path)}


def main(argv):
    report = {"hash_a": hash("a"), "argv": list(argv[1:]), "taus": {}, "error": None}
    try:
        if len(argv) != 3:
            raise ValueError("usage: child_determinism.py <run_seed> <run folder>")
        run_seed, folder = argv[1], argv[2]
        report["run_seed"] = run_seed
        cues = corpus.load_cues().texts()
        s_log = build_s(folder)
        for tau in TAUS:
            report["taus"][tau_text(tau)] = run_tau(folder, s_log, run_seed, tau, cues)
    except Exception:  # reported to the main process, which finds no complete report
        report["error"] = traceback.format_exc()
    report["interpreter"] = isolation.interpreter()
    report["first_modules"] = FIRST_MODULES
    report["later_modules"] = isolation.module_records(skip=[row[0] for row in FIRST_MODULES])
    report["audit"] = AUDIT
    sys.stdout.write(json.dumps(report, sort_keys=True, ensure_ascii=True))
    sys.stdout.flush()
    return 0 if report["error"] is None else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))

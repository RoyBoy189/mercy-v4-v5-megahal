"""Pytest set-up for the Part A core. Development only (PREREG P2.6).

What this file does, in this order:

1. Its first statements install the audit hook of PREREG C10, with the counting rules of
   C10 "Mechanisms" (paragraph "Under pytest"). The hook only counts; it never raises. It
   is installed before pytest, parta or any test module is imported by this file, so it
   sees their imports and everything the tests do. It needs `sys` and `os` only, and both
   are loaded at interpreter start-up.
2. It blocks the network for every test (PREREG P1.3): the entry points of the `socket`
   module raise NetworkBlocked before any socket is made, so a blocked attempt is not a
   socket event either.

The folder root is on sys.path through `pythonpath = .` of pytest.ini (BUILD_SPEC S20.8),
so this file makes no sys.path insert. The module audit of C10.3 and C10.4 is not made
under pytest.

The block between the two marker lines is the whole hook. scripts/run_checks.py and
scripts/child_determinism.py must count by the same rules.
"""
import sys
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

import json  # noqa: E402
import socket  # noqa: E402
import time  # noqa: E402

import pytest  # noqa: E402

_SOCKET_FUNCTIONS = (
    "socketpair", "fromfd", "create_connection", "create_server",
    "getaddrinfo", "getnameinfo", "gethostname", "gethostbyname", "gethostbyname_ex",
    "gethostbyaddr", "getfqdn",
)


class NetworkBlocked(RuntimeError):
    """A test tried to use the network. No network is used anywhere (PREREG P1.3)."""


def _refuse_network(*args, **kwargs):
    raise NetworkBlocked("the network is blocked in tests (PREREG P1.3)")


class _BlockedSocket(socket.socket):
    """Stands in for socket.socket during a test. It is a class, not a function, so that a
    module first imported inside a test can still subclass it (ssl does). Making one
    raises before the real constructor runs, so no socket and no socket event is made."""

    def __init__(self, *args, **kwargs):
        _refuse_network()


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """Every test runs with the entry points of `socket` replaced by a refusal."""
    monkeypatch.setattr(socket, "socket", _BlockedSocket)
    for name in _SOCKET_FUNCTIONS:
        if hasattr(socket, name):
            monkeypatch.setattr(socket, name, _refuse_network)


@pytest.fixture(scope="session")
def audit_state():
    """The live counts of the audit hook (the dict AUDIT above)."""
    return AUDIT


def pytest_terminal_summary(terminalreporter):
    """Print the audit counts of this run. Output is not captured (pytest.ini), so the
    line is part of every saved pytest output."""
    counts = " ".join("%s=%d" % (name, AUDIT[name]["count"]) for name in (
        "write_open_outside", "file_change_outside", "socket", "process", "hook_errors"))
    terminalreporter.write_line(
        "parta audit hook (PREREG C10, module audit skipped under pytest): " + counts)
    for name in ("write_open_outside", "file_change_outside", "socket", "hook_errors"):
        for detail in AUDIT[name]["first"]:
            terminalreporter.write_line("  %s: %r" % (name, detail))
    for name, seconds in sorted(BUILD_SECONDS.items()):
        terminalreporter.write_line(
            "parta corpus log %s: built once in this session in %.2f s (PREREG P4.1.1)"
            % (name, seconds))


@pytest.fixture(scope="session")
def fixtures():
    """FIXTURES.json, the record of every literal expected value (PREREG P4.8.1)."""
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "FIXTURES.json")
    with open(path, "rb") as handle:
        return json.loads(handle.read().decode("utf-8"))


# ---- the run of a test session: its folder and the corpus logs (PREREG P4.1.1) ----
BUILD_SECONDS = {}  # corpus name -> seconds its log took to build; measured here, not in parta


def _timed_build(run, name):
    """Build the log of corpus S or Q in `run` unless it is built, and time the build.
    The package reads no clock (PREREG C10.5), so the time is taken here."""
    if name not in run.built:
        start = time.perf_counter()
        run.build(name)
        BUILD_SECONDS[name] = time.perf_counter() - start
    return run


@pytest.fixture(scope="session")
def run(tmp_path_factory):
    """The run of this test session: a parta.checks.Run on one new run folder under the
    local data folder (BUILD_SPEC S3.14, S16.7). The folder is never reused: pytest
    removes its basetemp at every start, and new_run_dir refuses a folder that exists.
    BASE is the development seed (PREREG P4.3.1). Its corpus logs are not built here:
    Run.corpus() raises until the caller has built a log (lead's ruling B3), so a test that
    needs S or Q asks for run_s or run_sq, which build and time each log once."""
    from parta import checks
    from parta import paths
    return checks.Run(paths.new_run_dir("parta_run", root=tmp_path_factory.getbasetemp()))


@pytest.fixture(scope="session")
def run_s(run):
    """The session's run with the log of corpus S built (once per session)."""
    return _timed_build(run, "S")


@pytest.fixture(scope="session")
def run_sq(run_s):
    """The session's run with the logs of S and Q built (each once per session)."""
    return _timed_build(run_s, "Q")

"""The test configuration: the documented command, the audit hook, the network block
(PREREG P2.6, P1.3, C10 "Mechanisms" and "Under pytest"; BUILD_SPEC S20.9).

The counting rules are tested on the hook's own classifier with made-up events, so that no
real event outside the two folders is produced by these tests.
"""

import http.client
import os
import socket
import sys
from pathlib import Path

import pytest

from parta import paths
from tests import conftest

INSIDE = [str(paths.HERE / "results" / "dev" / "x.txt"), str(paths.LOCAL_ROOT / "run" / "log.jsonl")]
OUTSIDE = ["C:\\Users\\roypo\\AppData\\Local\\Temp\\x.txt", "\\\\.\\nul",
           str(paths.HERE) + "_other\\x.txt", str(paths.LOCAL_ROOT.parent / "x.txt")]
READ = os.O_RDONLY | os.O_BINARY | os.O_NOINHERIT
WRITE = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_BINARY | os.O_NOINHERIT


def kind(event, *args):
    hit = conftest._audit_kind(event, args)
    return None if hit is None else hit[0]


# ---------------------------------------------------------------- the documented command (P2.6)
def test_pytest_runs_as_p2_6_says(request, tmp_path):
    assert os.path.normcase(sys.executable) == os.path.normcase(
        "C:\\Users\\roypo\\miniconda3\\envs\\mercy311new\\python.exe")
    assert (sys.flags.isolated, sys.flags.dont_write_bytecode, sys.flags.utf8_mode) == (1, 1, 1)
    assert os.environ.get("PYTEST_DISABLE_PLUGIN_AUTOLOAD") == "1"
    manager = request.config.pluginmanager
    for name in ("capture", "logging", "cacheprovider"):
        assert not manager.hasplugin(name)
    basetemp = request.config.getoption("basetemp")
    assert os.path.normcase(os.path.abspath(basetemp)) == os.path.normcase(
        str(paths.LOCAL_ROOT / "pytest_basetemp"))
    assert paths.is_under(tmp_path, paths.LOCAL_ROOT / "pytest_basetemp")
    assert os.path.normcase(str(request.config.rootpath)) == os.path.normcase(str(paths.HERE))
    assert sys.path[0] == str(request.config.rootpath)  # pythonpath = . (S20.8)
    assert conftest.__name__ == "tests.conftest"


# ---------------------------------------------------------------- the hook
def test_hook_is_installed_and_sees_events(audit_state):
    assert audit_state is conftest.AUDIT
    before = audit_state["events_seen"]
    with open(paths.HERE / "pytest.ini", "rb") as handle:
        handle.read(1)
    assert audit_state["events_seen"] > before


def test_hook_roots_are_the_folder_and_the_local_folder():
    assert conftest._AUDIT_ROOTS == (os.path.normcase(str(paths.HERE)),
                                     os.path.normcase(str(paths.LOCAL_ROOT)))


def test_write_open_rule():
    for path in OUTSIDE:
        for mode in ("w", "a", "x", "r+", "rb+", "wb", "ab"):
            assert kind("open", path, mode, READ) == "write_open_outside"
        assert kind("open", path, None, WRITE) == "write_open_outside"  # os.open
        for flag in (os.O_WRONLY, os.O_RDWR, os.O_APPEND, os.O_CREAT, os.O_TRUNC):
            assert kind("open", path, None, flag) == "write_open_outside"
        assert kind("open", path, "r", READ) is None
        assert kind("open", path, "rb", READ) is None
        assert kind("open", path, None, READ) is None
    for path in INSIDE:
        assert kind("open", path, "w", WRITE) is None
        assert kind("open", path.upper(), "w", WRITE) is None  # case-normalised
        assert kind("open", path.replace("\\", "/"), "a", WRITE) is None
        assert kind("open", "\\\\?\\" + path, "w", WRITE) is None  # extended-length prefix
    assert kind("open", str(paths.HERE), "w", WRITE) is None
    assert kind("open", "\\\\?\\" + OUTSIDE[0], "w", WRITE) == "write_open_outside"
    assert kind("open", 5, "w", WRITE) is None  # a file descriptor that is already open
    assert kind("open", Path(OUTSIDE[0]), None, WRITE) == "write_open_outside"  # Path.touch
    assert kind("open", os.fsencode(OUTSIDE[0]), "wb", WRITE) == "write_open_outside"
    assert conftest._audit_kind("open", (OUTSIDE[0], "w", WRITE))[1] == [
        "open", OUTSIDE[0], "w", WRITE]


def test_socket_rule():
    for event in ("socket.__new__", "socket.connect", "socket.bind", "socket.getaddrinfo",
                  "socket.gethostname", "socket.gethostbyname"):
        assert kind(event, object(), "x") == "socket"
    assert kind("socketserver", "x") is None
    assert conftest._audit_kind("socket.getaddrinfo", ("localhost", 80, 0, 0, 0))[1] == [
        "socket.getaddrinfo", "['localhost', 80, 0, 0, 0]"]


def test_other_file_change_rule():
    out, inside = OUTSIDE[0], INSIDE[1]
    for event in ("os.mkdir", "os.rmdir", "os.remove", "shutil.rmtree"):
        assert kind(event, out, -1) == "file_change_outside"
        assert kind(event, "\\\\?\\" + out, -1) == "file_change_outside"
        assert kind(event, inside, -1) is None
        assert kind(event, "\\\\?\\" + inside, -1) is None  # pytest removes basetemp this way
    for event in ("os.rename", "shutil.move", "shutil.copyfile", "shutil.copytree"):
        assert kind(event, inside, inside + "2", -1, -1) is None
        assert kind(event, inside, out, -1, -1) == "file_change_outside"
        assert kind(event, out, inside, -1, -1) == "file_change_outside"
    assert kind("shutil.make_archive", inside, "zip", inside, inside) is None
    assert kind("shutil.make_archive", inside, "zip", out, None) == "file_change_outside"
    assert kind("shutil.some_new_event", out) == "file_change_outside"
    assert conftest._audit_kind("os.rename", (inside, out, -1, -1))[1] == ["os.rename", out]


def test_process_rule():
    hit = conftest._audit_kind("subprocess.Popen", ("py.exe", ["py.exe", "-I", "s.py"], None, None))
    assert hit == ("process", ["subprocess.Popen", "py.exe", ["py.exe", "-I", "s.py"]])
    hit = conftest._audit_kind("subprocess.Popen", (None, "py.exe -I s.py", None, None))
    assert hit == ("process", ["subprocess.Popen", None, "py.exe -I s.py"])  # as Windows sends it
    for event in ("os.system", "os.exec", "os.spawn", "os.posix_spawn", "os.startfile",
                  "os.startfile/2"):
        assert kind(event, "cmd") == "process"


def test_events_that_are_not_counted():
    for event in ("import", "compile", "exec", "os.listdir", "os.scandir", "os.chdir",
                  "sys.addaudithook", "pathlib.Path.glob", "tempfile.mkstemp"):
        assert kind(event, OUTSIDE[0], None, None) is None


def test_hook_records_the_first_twenty_and_never_raises():
    state = {name: {"count": 0, "first": []} for name in (
        "write_open_outside", "file_change_outside", "socket", "process", "hook_errors")}
    state["events_seen"] = 0
    assert sorted(state) == sorted(conftest.AUDIT)
    for i in range(25):  # made-up events, counted in a state of their own
        conftest._audit_record(state, "socket.connect", (None, ("127.0.0.1", i)))
    conftest._audit_record(state, "open", ())  # malformed: a hook error, nothing raised
    conftest._audit_record(state, "open", (OUTSIDE[0], "w", WRITE))
    conftest._audit_record(state, "open", (INSIDE[0], "w", WRITE))
    assert state["socket"]["count"] == 25 and len(state["socket"]["first"]) == 20
    assert state["hook_errors"]["count"] == 1 and state["events_seen"] == 28
    assert state["write_open_outside"] == {"count": 1, "first": [["open", OUTSIDE[0], "w", WRITE]]}
    assert state["file_change_outside"]["count"] == 0 and state["process"]["count"] == 0


def test_nothing_outside_the_two_folders_so_far(audit_state):
    """Every test before this one, pytest's own start-up after conftest loaded, and the
    removal of the old basetemp: no write outside the two folders, no socket event."""
    for name in ("write_open_outside", "file_change_outside", "socket", "hook_errors"):
        assert audit_state[name] == {"count": 0, "first": []}, name


# ---------------------------------------------------------------- the network block (P1.3)
def test_a_socket_connect_attempt_raises(audit_state):
    before = audit_state["socket"]["count"]
    with pytest.raises(conftest.NetworkBlocked):
        socket.create_connection(("127.0.0.1", 9), timeout=1)
    with pytest.raises(conftest.NetworkBlocked):
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.connect(("127.0.0.1", 9))
    for call in (lambda: socket.getaddrinfo("localhost", 80), socket.gethostname,
                 lambda: socket.gethostbyname("localhost"), socket.getfqdn):
        with pytest.raises(conftest.NetworkBlocked):
            call()
    assert audit_state["socket"]["count"] == before  # refused before any socket was made


def test_the_block_is_a_class_that_can_be_subclassed():
    class Child(socket.socket):  # what ssl does when it is first imported
        pass

    assert issubclass(socket.socket, conftest._BlockedSocket)
    with pytest.raises(conftest.NetworkBlocked):
        Child()


def test_a_connect_attempt_through_the_standard_library_raises(audit_state):
    before = audit_state["socket"]["count"]
    connection = http.client.HTTPConnection("127.0.0.1", 9, timeout=1)
    with pytest.raises(conftest.NetworkBlocked):
        connection.connect()
    assert audit_state["socket"]["count"] == before

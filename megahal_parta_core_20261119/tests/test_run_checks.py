"""scripts/run_checks.py and scripts/child_determinism.py (PREREG P2.3 to P2.5, P4.3, P4.9,
P5, P8, P9, C6.7, C10 "Mechanisms"; lead's rulings B9, and the runner rulings of slice 11).

Development only (PREREG P2.6). The runner is imported here as a module (its first
statements install a second audit hook in this process, which only counts). Every run of
its main() here works on a COPY of the folder under the pytest basetemp: its results/,
RUN_HASHES.jsonl and run folders are the copy's, never the folder's. The twelve check
functions are replaced by stand-ins through monkeypatch, so no check runs here, and none
under a registered seed. The registered path is exercised only in a copy in which one
stage-2 file differs from the folder by a byte and in which this test makes the code freeze
itself (freeze.cmd_code with freeze.ROOT set to the copy): its seed cannot be the
registered seed of the folder.
"""

import ast
import hashlib
import importlib.util
import json
import shutil
import types

import pytest

import freeze
from parta import checks
from parta import errors
from parta import paths
from tests import isolation

BEGIN = b"# ---- PARTA AUDIT HOOK: BEGIN"
END = b"# ---- PARTA AUDIT HOOK: END ----"
HOOK_FILES = ("tests/conftest.py", "scripts/run_checks.py", "scripts/child_determinism.py")
P9_1 = ("C0", "C1", "C1b", "C2", "C3", "C4", "C5", "C6", "C7", "C8", "C9", "C10")
P4_8_4 = {"tiny": {"C1", "C1b", "C2", "C3", "C4", "C5"}, "overlap": {"C3", "C4", "C5"},
          "mixed": {"C4", "C5"}, "guard_cuts": {"C3", "C4", "C5", "C7", "C8"},
          "edge_cases": {"C3", "C4", "C5"}, "seed_rule": {"C3", "C8"},
          "canonical_bytes": {"C6", "C8"}, "surface": {"C7"}, "c8_degenerate": {"C8"},
          "misc": {"C0", "C9"}, "c0_intake": {"C0"}, "c6_session": {"C6"},
          "generators": {"C1", "C1b", "C2", "C3", "C5"}}


def hook_block(data):
    """The bytes from the BEGIN marker line to the end of the END marker line."""
    assert data.count(BEGIN) == 1 and data.count(END) == 1
    i, j = data.index(BEGIN), data.index(END) + len(END)
    assert i < j
    return data[i:j]


# ------------------------------------------------------------------ lead's ruling B9
def test_the_three_audit_hook_blocks_are_byte_equal():
    """Ruling B9: the inline copies of the audit hook in tests/conftest.py,
    scripts/run_checks.py and scripts/child_determinism.py are byte-equal."""
    blocks = {rel: hook_block((paths.HERE / rel).read_bytes()) for rel in HOOK_FILES}
    conftest, runner, child = (blocks[rel] for rel in HOOK_FILES)
    assert runner == conftest, "scripts/run_checks.py differs from tests/conftest.py"
    assert child == conftest, "scripts/child_determinism.py differs from tests/conftest.py"
    assert child == runner
    assert b"sys.addaudithook(_audit_hook)" in conftest and len(conftest) > 3000


# ------------------------------------------------------------------ statement order (C10)
def _order(rel):
    """The module-level statements of a script, classified in order."""
    tree = ast.parse((paths.HERE / rel).read_text(encoding="utf-8"))
    kinds = []
    for node in tree.body:
        if isinstance(node, ast.Import):
            kinds.append(("import", [a.name for a in node.names]))
        elif isinstance(node, ast.ImportFrom):
            kinds.append(("import", [node.module]))
        elif isinstance(node, ast.Expr) and isinstance(node.value, ast.Call) and getattr(
                node.value.func, "attr", None) == "addaudithook":
            kinds.append(("hook", []))
        elif isinstance(node, ast.If) and "sys.path.insert(0, ROOT)" in ast.unparse(node):
            kinds.append(("insert", []))
        elif isinstance(node, ast.Assign) and ast.unparse(node.targets[0]) == "FIRST_MODULES":
            kinds.append(("record", []))
        else:
            kinds.append(("other", []))
    return kinds


@pytest.mark.parametrize("rel", ["scripts/run_checks.py", "scripts/child_determinism.py"])
def test_the_statement_order_of_c10(rel):
    """C10 'Mechanisms': 1. the first statement imports sys, and the record of sys.modules
    follows at once; 2. the hook, with only os imported before it; 3. the other standard
    library imports; 4. the insert; 5. the imports from the folder."""
    kinds = _order(rel)
    assert kinds[0] == ("import", ["sys"]) and kinds[1] == ("record", [])
    assert kinds[2] == ("import", ["os"])
    hook = kinds.index(("hook", []))
    assert all(kind != "import" for kind, _n in kinds[3:hook])
    insert = kinds.index(("insert", []))
    stdlib = [i for i, (kind, names) in enumerate(kinds)
              if kind == "import" and names[0].split(".")[0] not in ("parta", "tests", "freeze")]
    folder = [i for i, (kind, names) in enumerate(kinds)
              if kind == "import" and names[0].split(".")[0] in ("parta", "tests", "freeze")]
    assert hook < min(i for i in stdlib if i > 2) and max(stdlib) < insert < min(folder)
    tree = ast.parse((paths.HERE / rel).read_text(encoding="utf-8"))
    for node in ast.walk(tree):     # P4.9.3, S20.10: platform is never imported or called
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            names = [a.name for a in node.names] + [getattr(node, "module", None) or ""]
            assert not any(n.split(".")[0] == "platform" for n in names)
        if isinstance(node, ast.Call):
            assert ast.unparse(node.func) not in ("platform.platform", "platform.uname")
        if isinstance(node, ast.Attribute):       # C6.7, C10.5: no DEVNULL, no stdin
            assert node.attr not in ("DEVNULL", "stdin")


# ------------------------------------------------------------------ the runner as a module
@pytest.fixture(scope="module")
def runner():
    spec = importlib.util.spec_from_file_location(
        "parta_run_checks_under_test", paths.HERE / "scripts" / "run_checks.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_runner_has_two_options_and_the_order_of_p9_1(runner):
    assert runner.MODES == {"--dev": "dev", "--registered": "registered"}       # P2.3
    assert tuple(cid for cid, _f, _t in runner.CHECKS) == P9_1
    assert runner.CHECKS[-1] == ("C10", "c10", "audit")
    assert {g: set(s) for g, s in runner.SERVES.items()} == P4_8_4
    assert runner.WORDS == ("VOID", "INSTRUMENT_CHECKS_PASS", "INSTRUMENT_CHECKS_FAIL")
    assert runner.DEV_PREFIX == "DEV_"
    assert runner.C9_3_WORDS == "FAIL (statistical part; no a-priori rate was computed)"
    assert runner.NOT_FROZEN_CODE == "required stage is not frozen: code"
    assert runner.FIRST_MODULES and runner.AUDIT is not None


@pytest.mark.parametrize("argv", [[], ["--seed", "x"], ["--dev", "--registered"], ["--dev", "x"],
                                  ["dev"], ["--registered", "--force"]])
def test_the_runner_refuses_any_other_command_line(runner, tmp_path, monkeypatch, argv):
    monkeypatch.setattr(runner, "FOLDER", tmp_path)
    assert runner.main(argv) == 2
    assert list(tmp_path.iterdir()) == []


# ------------------------------------------------------------------ a copy of the folder
def copy_folder(tmp_path):
    """A copy of the folder with no results, freeze of stage 2, amendment or VOID note."""
    dst = tmp_path / "folder"
    shutil.copytree(paths.HERE, dst, ignore=shutil.ignore_patterns(
        "results", "__pycache__", ".pytest_cache", "FROZEN_CODE*", "AMENDMENT_*", "VOID_*"))
    return dst


def zero_audit():
    return {name: {"count": 0, "first": []} for name in (
        "write_open_outside", "file_change_outside", "socket", "process", "hook_errors")}


def launches():
    audit = zero_audit()
    audit["events_seen"] = 1
    audit["process"] = {"count": 3, "first": [
        ["subprocess.Popen", None, checks._c6_7_argv("s|" + n, "f" + n)] for n in "ABC"]}
    return audit


class Stand:
    """Stand-ins for the twelve check functions. Each records its call and returns a pass
    with one part, unless a test changes it. c0 lists every fixture item (P4.8.3); c6 keeps
    three complete child reports on the run; c10 passes every part."""

    def __init__(self, fixtures):
        self.calls = []
        self.items = {g: sorted(v["items"]) for g, v in fixtures["groups"].items()
                      if g != "build_spec_s21_comparison"}
        self.over = {}

    def make(self, cid, fname):
        def check(*args):
            self.calls.append(cid)
            if fname in self.over:
                return self.over[fname](*args)
            out = {"pass": True, "check": cid, "parts": {cid + ".1": True}}
            if fname == "c0":
                out["fixture_items"] = self.items
            if fname == "c6":
                args[0].children = children()
            if fname == "c10":
                out["parts"] = {p: True for p in checks.C10_PARTS}
            return out
        return check


def children():
    return {name: {"complete": True, "run_seed": "s", "folder": "f", "argv": [], "returncode": 0,
                   "stderr_tail": "", "report": {"audit": zero_audit(),
                                                 "interpreter": isolation.interpreter()}}
            for name in "ABC"}


@pytest.fixture()
def world(runner, tmp_path, monkeypatch, fixtures):
    """A copy of the folder, the runner and freeze pointed at it, the stand-in checks, and
    an audit state with the three launches of C6.7."""
    root = copy_folder(tmp_path)
    local = tmp_path / "local"
    local.mkdir()
    monkeypatch.setattr(freeze, "ROOT", root)
    monkeypatch.setattr(runner, "FOLDER", root)
    monkeypatch.setattr(runner, "LOCAL", local)
    monkeypatch.setattr(runner, "CORPORA", ("S",))
    monkeypatch.setattr(runner, "AUDIT", launches())
    stand = Stand(fixtures)
    for cid, fname, _takes in runner.CHECKS:
        monkeypatch.setattr(checks, fname, stand.make(cid, fname))
    return types.SimpleNamespace(root=root, local=local, stand=stand, runner=runner)


def lines_of(root):
    path = root / "results" / "RUN_HASHES.jsonl"
    if not path.exists():
        return []
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x]


def result_of(root, line):
    data = (root / line["file"]).read_bytes()
    assert hashlib.sha256(data).hexdigest() == line["sha256"]
    return json.loads(data.decode("utf-8"))


P4_9_2 = ("mode", "stamp", "run_folder", "BASE", "h", "interpreter", "python.exe sha256",
          "first-statement modules", "modules loaded after it", "audit",
          "freeze check at the start", "freeze check at the end", "freeze_files", "checks",
          "fixture items compared per group (P4.8.3)",
          "calibration read-outs (P6.7, P6.11 to P6.13; P6.14)",
          "log and ledger files written under the local folder (sha256)",
          "corpus log build seconds (P4.1.1)")


def test_a_development_run_with_stand_in_checks(world):
    assert world.runner.main(["--dev"]) == 0
    start, end = lines_of(world.root)
    assert start["line"] == "start" and start["mode"] == "dev" and end["line"] == "result"
    assert start["BASE"] == "dev-20261119" == checks.DEV_SEED                  # P4.3.1
    assert start["stamp"] == end["stamp"] and start["run_folder"] == "run_dev_" + start["stamp"]
    assert (world.local / start["run_folder"]).is_dir()
    assert end["file"] == "results/dev/CHECKS_%s.json" % start["stamp"] and end["mode"] == "dev"
    res = result_of(world.root, end)
    assert all(key in res for key in P4_9_2)
    assert res["overall"] == "DEV_INSTRUMENT_CHECKS_PASS" and res["void_conditions"] == []
    assert set(res["checks"]) == set(P9_1)
    assert all(res["checks"][cid]["verdict"] == "PASS" for cid in P9_1)
    assert world.stand.calls == list(P9_1)
    # P2.4: before the stage-2 freeze the outcome names the code stage as not frozen; it is
    # recorded and is not a mismatch
    assert res["freeze check at the start"]["errors"] == ["required stage is not frozen: code"]
    assert res["freeze check at the end"]["errors"] == ["required stage is not frozen: code"]
    assert list(res["freeze_files"]) == ["FROZEN_SPEC.json"] and res["h"] is None
    assert res["corpus log build seconds (P4.1.1)"]["S"] > 0
    assert all(g["equal"] for g in res["fixture items compared per group (P4.8.3)"].values())
    assert res["audit"]["children"] == {n: zero_audit() for n in "ABC"}
    assert not (world.root / "results" / ("CHECKS_%s.json" % start["stamp"])).exists()


def test_every_check_runs_and_an_exception_is_that_checks_fail(world):
    """Slice 10's V08 makes c9 raise ValueError: the runner shows it as C9 FAIL with the
    traceback kept (P5), and every other check still runs (lead's runner ruling b)."""
    def c9(base):
        raise ValueError("a training set has no character after equalising")
    world.stand.over["c9"] = c9
    world.stand.over["c0"] = lambda base: {"pass": False, "parts": {"C0.1": False},
                                           "fixture_items": world.stand.items}
    assert world.runner.main(["--dev"]) == 1
    assert world.stand.calls == list(P9_1)
    res = result_of(world.root, lines_of(world.root)[1])
    assert res["overall"] == "DEV_INSTRUMENT_CHECKS_FAIL" and res["void_conditions"] == []
    nine = res["checks"]["C9"]
    assert nine["verdict"] == "FAIL" and nine["evidence"] is None
    assert "ValueError: a training set has no character" in nine["traceback"]
    assert nine["failing"][0] == "exception inside the check (traceback kept)"
    assert res["checks"]["C0"]["failing"] == ["C0.1"]
    assert res["checks"]["C10"]["verdict"] == "PASS"


def test_an_input_hash_error_inside_a_check_is_void(world):
    """P8.5, P8.14: the loaders' InputHashError makes the run VOID, not a FAIL."""
    def c3(run):
        try:
            raise errors.InputHashError("corpus/x: sha256 is 0, the manifest records 1")
        except errors.InputHashError as exc:
            raise RuntimeError("wrapped") from exc
    world.stand.over["c3"] = c3
    assert world.runner.main(["--dev"]) == 1
    res = result_of(world.root, lines_of(world.root)[1])
    assert res["overall"] == "DEV_VOID" and res["checks"]["C3"]["input_hash_error"] is True
    assert any(r.startswith("P8.5") for r in res["void_conditions"])


def test_a_fail_of_c9_3_is_written_as_p9_2_says(world):
    world.stand.over["c9"] = lambda base: {
        "pass": False, "parts": {"C9.1": True, "C9.2": True, "C9.3": False, "C9.6": True,
                                 "C9.7": True},
        "outside_range": ["P6.12 p > 0.01"], "calibration_readouts": {"P6.7": {"word": "NO_RANGE"}}}
    assert world.runner.main(["--dev"]) == 1
    res = result_of(world.root, lines_of(world.root)[1])
    assert res["checks"]["C9"]["failing"] == [
        "C9.3 FAIL (statistical part; no a-priori rate was computed)"]
    assert res["overall"] == "DEV_INSTRUMENT_CHECKS_FAIL"
    assert res["outside_range (P6.14 part 3)"] == ["P6.12 p > 0.01"]
    assert res["calibration read-outs (P6.7, P6.11 to P6.13; P6.14)"] == {"P6.7": {"word": "NO_RANGE"}}


def test_an_outside_range_alone_changes_no_verdict(world):
    world.stand.over["c9"] = lambda base: {"pass": True, "parts": {"C9.3": True},
                                           "outside_range": ["P6.13 at most 12"]}
    assert world.runner.main(["--dev"]) == 0
    res = result_of(world.root, lines_of(world.root)[1])
    assert res["overall"] == "DEV_INSTRUMENT_CHECKS_PASS"


def test_fixture_items_not_compared_fail_every_check_the_group_serves(world):
    """P4.8.3: a group whose items were not all compared fails every check it serves."""
    items = dict(world.stand.items, c6_session=["prefixes_b"], misc=[])
    world.stand.over["c0"] = lambda base: {"pass": True, "parts": {"C0.1": True},
                                           "fixture_items": items}
    assert world.runner.main(["--dev"]) == 1
    res = result_of(world.root, lines_of(world.root)[1])
    failed = {cid for cid, row in res["checks"].items() if row["verdict"] == "FAIL"}
    assert failed == {"C6", "C0", "C9"}
    assert any("fixture items not compared: c6_session" in f for f in res["checks"]["C6"]["failing"])
    assert res["fixture items compared per group (P4.8.3)"]["misc"]["left out"] == [
        "intake_of_dont", "normalised_characters_example"]


def test_the_freeze_check_runs_in_process_at_the_start_and_at_the_end(world, monkeypatch):
    """P2.4, P8.4: freeze.verify is called twice, in this process; a mismatch at the end
    makes the run VOID."""
    real, calls = freeze.verify, []

    def verify(require=()):
        calls.append(tuple(require))
        found = real(require=require)
        if len(calls) == 2:
            found = dict(found, changed=["parta/walk.py"], ok=False)
        return found
    monkeypatch.setattr(freeze, "verify", verify)
    assert world.runner.main(["--dev"]) == 1
    assert calls == [("spec", "code"), ("spec", "code")]
    res = result_of(world.root, lines_of(world.root)[1])
    assert res["overall"] == "DEV_VOID"
    assert "P8.4: the freeze check at the end reports a mismatch" in res["void_conditions"]


def test_a_changed_stage_1_file_at_the_start_is_void_in_a_development_run(world):
    (world.root / "pytest.ini").write_bytes((world.root / "pytest.ini").read_bytes() + b"\n")
    assert world.runner.main(["--dev"]) == 1
    res = result_of(world.root, lines_of(world.root)[1])
    assert res["overall"] == "DEV_VOID"
    assert "P8.4: the freeze check at the start reports a mismatch" in res["void_conditions"]


@pytest.mark.parametrize("change, clause", [
    (lambda w: w.runner.AUDIT["socket"].update(count=1), "P8.1"),
    (lambda w: w.runner.AUDIT["write_open_outside"].update(count=1), "P8.2"),
    (lambda w: w.runner.AUDIT["file_change_outside"].update(count=1), "P8.2"),
    (lambda w: w.runner.AUDIT["process"].update(count=4), "P8.3"),
    (lambda w: w.stand.over.update(c10=lambda run, a, f: {"pass": False, "parts": dict(
        {p: True for p in checks.C10_PARTS}, **{"C10.3": False})}), "P8.7"),
    (lambda w: w.stand.over.update(c10=lambda run, a, f: {"pass": False, "parts": dict(
        {p: True for p in checks.C10_PARTS}, **{"C10.4": False})}), "P8.8"),
    (lambda w: w.stand.over.update(c6=lambda run: setattr(run, "children", dict(
        children(), C=dict(children()["C"], complete=False))) or {"pass": False}), "P8.12"),
    (lambda w: w.stand.over.update(c6=lambda run: setattr(run, "children", {
        n: dict(c, report=dict(c["report"], interpreter=dict(
            c["report"]["interpreter"], **{"sys.version": "3.12"})))
        for n, c in children().items()}) or {"pass": True}), "P8.12"),
])
def test_each_void_condition_of_p8(world, change, clause):
    change(world)
    assert world.runner.main(["--dev"]) == 1
    res = result_of(world.root, lines_of(world.root)[1])
    assert res["overall"] == "DEV_VOID"
    assert any(r.startswith(clause) for r in res["void_conditions"]), res["void_conditions"]


def test_a_c10_fail_part_is_a_fail_not_a_void(world):
    world.stand.over["c10"] = lambda run, a, f: {"pass": False, "parts": dict(
        {p: True for p in checks.C10_PARTS}, **{"C10.5": False})}
    assert world.runner.main(["--dev"]) == 1
    res = result_of(world.root, lines_of(world.root)[1])
    assert res["overall"] == "DEV_INSTRUMENT_CHECKS_FAIL"
    assert res["checks"]["C10"]["failing"] == ["C10.5"]


def test_another_interpreter_in_the_main_process_is_void(world, monkeypatch):
    real = isolation.interpreter
    monkeypatch.setattr(isolation, "interpreter", lambda: dict(real(), **{"sys.version": "x"}))
    world.stand.over["c6"] = lambda run: setattr(run, "children", {
        n: dict(c, report=dict(c["report"], interpreter=real())) for n, c in children().items()
    }) or {"pass": True}
    assert world.runner.main(["--dev"]) == 1
    res = result_of(world.root, lines_of(world.root)[1])
    assert any(r.startswith("P8.6") for r in res["void_conditions"])


def test_the_result_file_is_never_overwritten(world, monkeypatch):
    """P4.9.1, P7.1: the result is opened for exclusive creation. A run that finds its name
    taken raises and leaves a start line with no result line (P8.13)."""
    monkeypatch.setattr(world.runner, "utc_stamp", lambda: "20991231T000000Z")
    taken = world.root / "results" / "dev" / "CHECKS_20991231T000000Z.json"
    taken.parent.mkdir(parents=True)
    taken.write_bytes(b"kept")
    with pytest.raises(FileExistsError):
        world.runner.main(["--dev"])
    assert taken.read_bytes() == b"kept"
    assert [line["line"] for line in lines_of(world.root)] == ["start"]


def test_an_earlier_result_with_another_freeze_hash_is_void(world):
    """P8.11: the sha256 of FROZEN_SPEC.json is compared with every earlier result under
    results/dev/."""
    earlier = world.root / "results" / "dev" / "CHECKS_20000101T000000Z.json"
    earlier.parent.mkdir(parents=True)
    earlier.write_text(json.dumps({"mode": "dev", "freeze_files": {"FROZEN_SPEC.json": "0" * 64}}),
                       encoding="utf-8")
    assert world.runner.main(["--dev"]) == 1
    res = result_of(world.root, lines_of(world.root)[1])
    assert any(r.startswith("P8.11") for r in res["void_conditions"])
    assert res["earlier results compared (P8.11)"] == ["results/dev/CHECKS_20000101T000000Z.json"]


# ------------------------------------------------------------------ the registered path
def test_registered_refuses_without_a_code_freeze(world):
    """P2.5: --registered does not start unless the freeze check passes. Nothing is written."""
    assert world.runner.main(["--registered"]) == 3
    assert lines_of(world.root) == [] and list(world.local.iterdir()) == []
    assert world.stand.calls == []


def freeze_copy(world):
    """Make the copy's stage 2 differ from the folder's by one byte, then freeze the copy's
    code (freeze.ROOT is the copy). Returns h of P4.3.2 for the copy."""
    rel = "tests/isolation.py"
    data = (world.root / rel).read_bytes() + b"\n# a copy of the folder\n"
    (world.root / rel).write_bytes(data)
    assert data != (paths.HERE / rel).read_bytes()
    assert freeze.ROOT == world.root and freeze.cmd_code(None) == 0
    assert (world.root / "FROZEN_CODE.json").is_file()
    assert not (paths.HERE / "FROZEN_CODE.json").exists() or (
        (paths.HERE / "FROZEN_CODE.json").read_bytes() != (world.root / "FROZEN_CODE.json").read_bytes())
    return freeze.registered_base_hash()


def test_the_registered_path_in_a_frozen_copy(world):
    h = freeze_copy(world)
    assert world.runner.main(["--registered"]) == 0
    start, end = lines_of(world.root)
    assert start["mode"] == "registered" and start["BASE"] == "parta-core|" + h      # P4.3.2
    assert start["run_folder"] == "run_registered_" + start["stamp"]
    assert end["file"] == "results/CHECKS_%s.json" % start["stamp"]
    res = result_of(world.root, end)
    assert res["overall"] == "INSTRUMENT_CHECKS_PASS" and res["h"] == h          # no DEV_
    assert res["freeze check at the start"]["ok"] is True
    assert sorted(res["freeze_files"]) == ["FROZEN_CODE.json", "FROZEN_SPEC.json"]
    # P8.9: a second registered run is refused while the first start line is quoted nowhere
    assert world.runner.main(["--registered"]) == 3
    assert len(lines_of(world.root)) == 2
    # a VOID note that quotes the stamp lets a repeat start, with the same seed (P7.8)
    (world.root / "VOID_20991231.md").write_text("VOID: run " + start["stamp"], encoding="utf-8")
    assert world.runner.main(["--registered"]) == 0
    again = lines_of(world.root)[2]
    assert again["BASE"] == start["BASE"]
    # a development run in the frozen copy still takes the development seed (P4.3.3)
    assert world.runner.main(["--dev"]) == 0
    assert lines_of(world.root)[-2]["BASE"] == "dev-20261119"


def test_registered_refuses_when_a_frozen_file_changed(world):
    freeze_copy(world)
    path = world.root / "parta" / "walk.py"
    path.write_bytes(path.read_bytes() + b"\n")
    assert world.runner.main(["--registered"]) == 3
    assert lines_of(world.root) == [] and world.stand.calls == []


def test_registered_refuses_an_unquoted_registered_start_line(world):
    freeze_copy(world)
    (world.root / "results").mkdir()
    (world.root / "results" / "RUN_HASHES.jsonl").write_text(json.dumps(
        {"line": "start", "mode": "registered", "stamp": "20991230T000000Z"}) + "\n",
        encoding="utf-8")
    assert world.runner.main(["--registered"]) == 3
    assert len(lines_of(world.root)) == 1


# ------------------------------------------------------------------ the child, in this process
@pytest.fixture(scope="module")
def child():
    spec = importlib.util.spec_from_file_location(
        "parta_child_under_test", paths.HERE / "scripts" / "child_determinism.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_child_script_holds_the_inputs_of_c6_7(child, fixtures):
    item = fixtures["groups"]["c6_session"]["items"]["child_c"]
    assert child.TAUS == ((0, 1), (1, 2), (1, 1)) and child.STEPS == 500
    assert item["cue_rows_needed"] == [0, child.STEPS - 1]
    assert (child.SESSION, child.CLASS, child.MODE, child.MAXLEN) == (
        "c6c", "partner:human", "input_word", 40)


def test_the_child_refuses_another_command_line(child, monkeypatch):
    import io
    out = io.StringIO()
    monkeypatch.setattr(child.sys, "stdout", out)
    assert child.main(["child_determinism.py"]) == 1
    monkeypatch.undo()
    report = json.loads(out.getvalue())
    assert "usage" in report["error"] and report["taus"] == {}
    assert sorted(report) == sorted(["argv", "audit", "error", "first_modules", "hash_a",
                                     "interpreter", "later_modules", "taus"])
    assert checks._c6_7_complete(report) is False


def test_a_few_steps_of_the_child_are_deterministic(child, tmp_path):
    """run_tau on three steps at tau 1/1 (not the 1/2 a tau-blind child would fix), twice, in this process: the same four values; the reply hash
    is that of the reply texts of the ledger joined by a line feed."""
    folder = paths.new_run_dir("child_steps", root=tmp_path)
    s_log = child.build_s(folder)
    cues = checks.corpus.load_cues().texts()
    first = child.run_tau(folder, s_log, "dev-20261119|C6c", (1, 1), cues, steps=3)
    again_folder = paths.new_run_dir("child_steps_again", root=tmp_path)
    again = child.run_tau(again_folder, child.build_s(again_folder), "dev-20261119|C6c", (1, 1),
                          cues, steps=3)
    assert {k: first[k] for k in checks.C6_7_VALUES} == {k: again[k] for k in checks.C6_7_VALUES}
    records = [json.loads(x) for x in (folder / "tau_1_1" / "ledger.jsonl").read_text(
        encoding="utf-8").splitlines()]
    assert len(records) == 3
    # the steps use the tau they are given (a child that ignored tau would pass C6.7, which
    # compares children with each other, not taus: a test-only guard)
    assert all(r["tau"] == [1, 1] and r["maxlen"] == 40 and r["seed_mode"] == "input_word"
               and r["rng"]["run_seed"] == "dev-20261119|C6c" for r in records)
    assert first["replies"] == hashlib.sha256(
        "\n".join(r["text"] for r in records).encode("utf-8")).hexdigest()
    assert first["steps"] == 3 and first["log_path"] == str(folder / "tau_1_1" / "log.jsonl")


# ------------------------------------------------------------------ the read-outs (P6)
@pytest.fixture(scope="module")
def readouts():
    spec = importlib.util.spec_from_file_location(
        "parta_run_readouts_under_test", paths.HERE / "scripts" / "run_readouts.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_p6_9_is_d_only_with_its_label(readouts):
    """P6.9, S17.11: D of the held-out seed and pool items under the stream labels
    voice|seedpool|s; no p-value. One subsample seed here, recomputed from the parts."""
    from parta import rng, voice
    got = readouts.seed_against_pool(checks.DEV_SEED, seeds=(0,))
    assert got["labels"] == ["voice|seedpool|0"] and "No p-value" in got["label"]
    assert not any("p" == key or key.startswith("p ") for key in got)
    assert got["sizes"]["voice training"] == 175 and got["sizes"]["held-out seed"] == 174
    texts = checks.corpus.load_seed().texts()
    items = [("S:%d" % i, t) for i, t in enumerate(texts)]
    blocks, order = checks._c9_blocks()
    ordered = rng.shuffle(order, rng.Stream.labelled(checks.DEV_SEED, checks.C9_ORDER_LABEL))
    heard = [x for b in ordered[480:600] for x in blocks[b]]
    pool = [x for b in ordered[600:720] for x in blocks[b]]
    kept_v, kept_h, _info = voice.equalise(items[0::2], heard,
                                           rng.Stream.labelled(checks.DEV_SEED, "voice|seedpool|0"))
    v, h = voice.train(kept_v, "voice"), voice.train(kept_h, "heard")
    assert got["D per subsample seed"] == {"held-out seed": [voice.D(items[1::2], v, h)],
                                           "held-out pool": [voice.D(pool, v, h)]}
    assert got["mean D"] == {k: vals[0] for k, vals in got["D per subsample seed"].items()}
    assert readouts.P6_9_SEEDS == tuple(range(10))


def test_p6_1_to_p6_4_on_a_few_walks(readouts, run_sq):
    got = readouts.walk_sets(run_sq, sets=(("W", 3, 40), ("WC", 2, 3)))
    assert len(got) == 2 * 2 * 3 * 2
    for key, cell in got.items():
        n = 3 if key.startswith("W ") else 2
        assert cell["replies"] == n and sum(cell["X distribution"].values()) == n
        assert sum(cell["footprint distribution"].values()) == n
        assert abs(sum(cell["share by seed reason"].values()) - 1) < 1e-12
        assert 0 <= cell["share cut"]["both"] <= min(cell["share cut"]["forward"],
                                                    cell["share cut"]["backward"])
        assert cell["P6.3"]["whole_line.seed and no cut"] <= n
    lines = readouts.long_lines(run_sq)
    texts = checks.corpus.load_seed().texts()
    assert lines["S maxlen 3"] == sum(1 for t in texts if len(textsplit_words(t)) >= 3)
    assert lines["S voice lines"] == sum(1 for t in texts if textsplit_words(t))


def textsplit_words(text):
    from tests import textsplit
    return textsplit.split_intake(text)[0]


def test_run_readouts_writes_once_beside_the_result(readouts, tmp_path, monkeypatch):
    monkeypatch.setattr(readouts, "LOCAL", tmp_path)
    monkeypatch.setattr(readouts, "SETS", (("W", 1, 40), ("WC", 1, 3)))
    monkeypatch.setattr(readouts, "P6_9_SEEDS", (0,))
    monkeypatch.setattr(readouts, "seed_against_pool",
                        lambda base, seeds=(0,): {"label": readouts.P6_9_NOTE, "stand-in": True})
    source = tmp_path / "CHECKS_20991231T000000Z.json"
    source.write_text(json.dumps({"BASE": checks.DEV_SEED, "stamp": "20991231T000000Z",
                                  "mode": "dev", "checks": {}}), encoding="utf-8")
    assert readouts.main([str(source)]) == 0
    out = json.loads((tmp_path / "READOUTS_20991231T000000Z.json").read_text(encoding="utf-8"))
    for key in ("P6.1", "P6.2", "P6.3", "P6.4", "P6.5", "P6.6", "P6.7 and P6.11 to P6.13",
                "P6.8", "P6.9", "P6.10"):
        assert key in out
    assert out["reported"] is False and out["BASE"] == checks.DEV_SEED
    assert out["P6.10"]["sizes"]["S"]["lines"] == 349
    with pytest.raises(FileExistsError):
        readouts.main([str(source)])
    assert readouts.main([]) == 2

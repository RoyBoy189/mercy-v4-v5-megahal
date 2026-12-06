"""symbols, paths and errors (BUILD_SPEC S2, S3.14, S20.1, S20.2; PREREG C8.16, P8.5)."""

import hashlib

import pytest

import parta
from parta import errors
from parta import paths
from parta import symbols


def test_symbols_are_those_of_s20_2():
    assert (symbols.START, symbols.END) == ("<START>", "<END>")
    assert symbols.CLASSES == ("seed", "self", "partner:human", "partner:llm")
    assert symbols.LEARNED_CLASSES == ("seed", "partner:human")
    assert symbols.TABLES_FORMAT == "parta-tables-v1"
    assert symbols.RECORD_FORMAT == "parta-reply-v1"
    assert symbols.STREAM_PREFIX == "parta-core-v1"
    assert symbols.W_SCALE == 4294967296 and type(symbols.W_SCALE) is int
    assert symbols.DEFAULT_MAXLEN == 40
    names = sorted(n for n in vars(symbols) if not n.startswith("_"))
    assert names == sorted([
        "START", "END", "CLASSES", "LEARNED_CLASSES", "TABLES_FORMAT", "RECORD_FORMAT",
        "STREAM_PREFIX", "W_SCALE", "DEFAULT_MAXLEN"])
    assert not any(ch.isalnum() for ch in "<>")  # so no word can equal a boundary symbol (S4.11)


def test_version_is_a_string():
    assert isinstance(parta.__version__, str) and parta.__version__


def test_folder_root_and_local_folder():
    for name in ("BUILD_SPEC.md", "PREREG.md", "FIXTURES.json", "FROZEN_SPEC.json", "freeze.py"):
        assert (paths.HERE / name).is_file()
    assert paths.HERE.name == "megahal_parta_core_20261119"
    assert str(paths.LOCAL_ROOT).replace("\\", "/") == (
        "C:/Users/roypo/Desktop/IdenityExperiments_local/megahal_parta_core_20261119")
    assert paths.LOCAL_ROOT.is_dir()
    assert "OneDrive" not in paths.LOCAL_ROOT.parts  # the local folder is outside OneDrive
    assert not paths.is_under(paths.LOCAL_ROOT, paths.HERE)
    assert not paths.is_under(paths.HERE, paths.LOCAL_ROOT)


def test_is_under():
    root = paths.LOCAL_ROOT
    assert paths.is_under(root, root)
    assert paths.is_under(root / "a" / "b.txt", root)
    assert paths.is_under(str(root).upper() + "\\A", root)  # case-normalised
    assert paths.is_under(root / "a" / ".." / "b", root)
    assert not paths.is_under(root / ".." / "x", root)
    assert not paths.is_under(str(root) + "_other", root)  # a sibling with a longer name
    assert not paths.is_under(root.parent, root)


def test_new_run_dir_makes_a_folder(tmp_path):
    made = paths.new_run_dir("run_a", root=tmp_path)
    assert made == tmp_path / "run_a" and made.is_dir() and list(made.iterdir()) == []
    assert paths.new_run_dir("run_b", root=tmp_path).is_dir()
    assert paths.new_run_dir("inner", root=made) == made / "inner"


def test_new_run_dir_refuses_a_folder_that_exists(tmp_path):
    made = paths.new_run_dir("run_a", root=tmp_path)
    (made / "log.jsonl").write_bytes(b"kept\n")
    with pytest.raises(FileExistsError):
        paths.new_run_dir("run_a", root=tmp_path)
    with pytest.raises(FileExistsError):
        paths.new_run_dir("RUN_A", root=tmp_path)  # the same folder on this file system
    assert (made / "log.jsonl").read_bytes() == b"kept\n"
    assert sorted(p.name for p in tmp_path.iterdir()) == ["run_a"]
    (tmp_path / "a_file").write_bytes(b"")
    with pytest.raises(FileExistsError):
        paths.new_run_dir("a_file", root=tmp_path)


def test_new_run_dir_default_root_is_the_local_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "LOCAL_ROOT", tmp_path)
    assert paths.new_run_dir("run_a") == tmp_path / "run_a"
    with pytest.raises(FileExistsError):
        paths.new_run_dir("run_a")


def test_new_run_dir_refuses_other_places_and_names(tmp_path):
    for root in (paths.HERE, paths.HERE / "results", paths.LOCAL_ROOT.parent):
        with pytest.raises(ValueError):
            paths.new_run_dir("run_a", root=root)
    for name in ("", ".", "..", "a/b", "a\\b", "..\\x", "c:x", None, 5):
        with pytest.raises(ValueError):
            paths.new_run_dir(name, root=tmp_path)
    with pytest.raises(FileNotFoundError):  # the root is not made for the caller
        paths.new_run_dir("run_a", root=tmp_path / "missing")
    assert list(tmp_path.iterdir()) == []
    assert not (paths.HERE / "run_a").exists()


def test_errors():
    data = b"abc"
    sha = hashlib.sha256(data).hexdigest()
    assert errors.sha256_hex(data) == sha
    assert errors.require_sha256("x", data, sha) is None
    with pytest.raises(errors.InputHashError) as info:
        errors.require_sha256("corpus/x.txt", data + b"\n", sha)
    assert "corpus/x.txt" in str(info.value) and sha in str(info.value)
    with pytest.raises(errors.InputHashError):
        errors.require_sha256("x", data, sha.upper())  # hex is compared as written: lower case
    for cls in (errors.InputHashError, errors.WalkInvariantError, errors.VoiceLeakError):
        assert issubclass(cls, Exception) and not issubclass(cls, ValueError)

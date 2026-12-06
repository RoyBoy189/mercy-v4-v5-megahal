"""The vendored files and their verifying loader (BUILD_SPEC S20.3, S19.8; PREREG P3.1, P8.5)."""

import hashlib
import json
import sys

import pytest

from parta import errors
from parta import paths
from parta.vendor import load as vload

# BUILD_SPEC S20.3 / PREREG P3.1: copy under parta/vendor/, sha256, bytes.
P3_1 = [
    ("parta/vendor/mercy_v5_min/events.py",
     "bff13d9bc5d07c141ecae921ac8749794d092ceecb1ea3b29133849ab1aa76fb", 7712),
    ("parta/vendor/mercy_v5_min/contracts.py",
     "30498d28bf15d3e4fb38df15b2e23fdaee5a3247867d9babd7538651fbb0ab18", 4274),
    ("parta/vendor/identity_prior/letter_prior.py",
     "03822730609b9694466cc02aff889ea32a52231878d52cbf47dcc38020bba528", 5270),
    ("parta/vendor/identity_prior/alphabet.py",
     "2288a63256375a5b8ccf1a6def135db10ef87ffa7264bf1656ccda4ce499e27c", 1044),
    ("parta/vendor/megahal_port/segment.py",
     "a139b8c7426194ddcb00d02996285e540374fc32e9050cad4e03ec9d275e1644", 833),
]
NAMES = {"events": 0, "contracts": 1, "letter_prior": 2, "alphabet": 3, "segment": 4}


def copy_of_vendor(dst_root):
    """A byte copy of the manifest and the five vendored files, under `dst_root`."""
    for rel in [vload.MANIFEST] + [row[0] for row in P3_1]:
        target = dst_root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((paths.HERE / rel).read_bytes())


def test_manifest_names_the_five_files_of_p3_1_in_order():
    rows = vload.manifest_rows()
    assert list(rows) == [rel for rel, _, _ in P3_1]
    for rel, sha, size in P3_1:
        assert rows[rel]["sha256"] == sha
        assert rows[rel]["bytes"] == size
        assert rows[rel]["role"] == "vendored, verbatim"


def test_every_vendored_hash_verifies():
    assert vload.verify_all() == [
        {"file": rel, "sha256": sha, "bytes": size} for rel, sha, size in P3_1]
    for rel, sha, size in P3_1:  # a second hash, made here, of the bytes the loader returns
        data = vload.read_verified(rel)
        assert hashlib.sha256(data).hexdigest() == sha
        assert len(data) == size


def test_an_untouched_copy_verifies(tmp_path, monkeypatch):
    copy_of_vendor(tmp_path)
    monkeypatch.setattr(vload, "ROOT", tmp_path)
    assert [row["sha256"] for row in vload.verify_all()] == [sha for _, sha, _ in P3_1]


@pytest.mark.parametrize("name", sorted(NAMES))
def test_a_tampered_copy_is_refused(name, tmp_path, monkeypatch):
    rel = P3_1[NAMES[name]][0]
    copy_of_vendor(tmp_path)
    target = tmp_path / rel
    target.write_bytes(target.read_bytes() + b"\n")  # one byte more; the code is unchanged
    monkeypatch.setattr(vload, "ROOT", tmp_path)
    modules_before = dict(sys.modules)

    with pytest.raises(errors.InputHashError):
        vload.read_verified(rel)
    with pytest.raises(errors.InputHashError):
        vload.verify_all()
    with pytest.raises(errors.InputHashError):
        vload.load(name)

    assert dict(sys.modules) == modules_before  # nothing was loaded from the copy
    assert not any(key[0] == str(tmp_path) for key in vload._LOADED)
    for other, i in NAMES.items():  # the other four files of the copy still verify
        if other != name:
            vload.read_verified(P3_1[i][0])


def test_a_dependency_that_fails_stops_the_dependent_file(tmp_path, monkeypatch):
    copy_of_vendor(tmp_path)
    monkeypatch.setattr(vload, "ROOT", tmp_path)
    for broken, dependent in (("contracts", "events"), ("alphabet", "letter_prior")):
        target = tmp_path / P3_1[NAMES[broken]][0]
        target.write_bytes(target.read_bytes().replace(b"\n", b"\r\n", 1))
        modules_before = dict(sys.modules)
        with pytest.raises(errors.InputHashError):
            vload.load(dependent)
        assert dict(sys.modules) == modules_before


def test_a_file_missing_from_the_manifest_is_refused(tmp_path, monkeypatch):
    copy_of_vendor(tmp_path)
    path = tmp_path / vload.MANIFEST
    manifest = json.loads(path.read_bytes().decode("utf-8"))
    manifest["files"] = [r for r in manifest["files"] if not r["file"].endswith("segment.py")]
    path.write_bytes(json.dumps(manifest).encode("utf-8"))
    monkeypatch.setattr(vload, "ROOT", tmp_path)
    with pytest.raises(errors.InputHashError):
        vload.read_verified("parta/vendor/megahal_port/segment.py")


def test_a_manifest_of_another_format_is_refused(tmp_path, monkeypatch):
    copy_of_vendor(tmp_path)
    path = tmp_path / vload.MANIFEST
    manifest = json.loads(path.read_bytes().decode("utf-8"))
    manifest["format"] = "parta-vendor-manifest-v2"
    path.write_bytes(json.dumps(manifest).encode("utf-8"))
    monkeypatch.setattr(vload, "ROOT", tmp_path)
    with pytest.raises(errors.InputHashError):
        vload.verify_all()


def test_unknown_name_is_refused():
    with pytest.raises(ValueError):
        vload.load("random")


def test_loaded_modules_are_the_checked_files_and_are_cached():
    for name, i in NAMES.items():
        module = vload.load(name)
        rel = P3_1[i][0]
        assert module.__name__ == rel[:-3].replace("/", ".")
        assert sys.modules[module.__name__] is module
        assert paths.is_under(module.__file__, paths.HERE)
        assert vload.load(name) is module


def test_the_bytes_that_were_checked_are_the_bytes_that_run(monkeypatch):
    """load() compiles what read_verified() returned; it does not read the file again."""
    real = vload.load("segment")
    package = sys.modules["parta.vendor.megahal_port"]
    monkeypatch.setitem(sys.modules, real.__name__, real)  # put back after the test
    monkeypatch.setattr(package, "segment", real)
    monkeypatch.setattr(vload, "_LOADED", {})
    monkeypatch.setattr(vload, "read_verified", lambda rel: b"CHECKED_BYTES = 41\n")
    stand_in = vload.load("segment")
    assert stand_in.CHECKED_BYTES == 41 and not hasattr(stand_in, "segment")
    assert stand_in.__file__ == real.__file__


def test_segment_splits_into_alternating_pieces():
    seg = vload.load("segment")
    assert seg.segment("don't") == [("word", "don"), ("nonword", "'"), ("word", "t")]
    assert seg.segment("") == []
    text = "  Hello,  World!\n\t2nd "
    assert seg.join(seg.segment(text)) == text


def test_events_relative_import_resolves_to_the_checked_contracts():
    contracts = vload.load("contracts")
    events = vload.load("events")
    assert events.Actor is contracts.Actor
    assert events.__package__ == "parta.vendor.mercy_v5_min"
    assert [a.value for a in contracts.Actor] == [
        "partner", "mercy", "operator", "system", "reader"]


def test_event_log_round_trip_in_basetemp(tmp_path):
    events = vload.load("events")
    path = tmp_path / "log.jsonl"
    log = events.EventLog(path)
    event = events.Event(
        event_id="E00000000", kind="line", session="s", turn=0,
        actor=events.Actor.OPERATOR, observed_at=0.0,
        payload={"text": "Yes.", "class": "seed", "learn": "now",
                 "answers": None, "status": None})
    log.append(event)
    raw = path.read_bytes()
    assert raw.endswith(b"\n") and b"\r" not in raw and raw.count(b"\n") == 1
    record = json.loads(raw.decode("utf-8"))
    assert sorted(record) == sorted([
        "schema_version", "event_id", "kind", "session", "turn", "actor", "observed_at",
        "payload", "provenance", "authorization"])  # the ten fields of S3.2
    assert record["provenance"] == {} and record["authorization"] is None
    again = events.EventLog(path)
    assert [e.event_id for e in again._read_file()] == ["E00000000"]


def test_alphabet_alias_exists_only_while_letter_prior_loads(monkeypatch):
    assert "alphabet" not in sys.modules
    alphabet = vload.load("alphabet")
    letter_prior = vload.load("letter_prior")
    assert "alphabet" not in sys.modules
    assert letter_prior.normalize is alphabet.normalize
    assert letter_prior.SIZE == 28 and letter_prior.SYMBOLS == alphabet.SYMBOLS

    # A fresh load, with a module of that name already present: it is put back afterwards.
    # (monkeypatch puts every name this second load replaces back after the test.)
    sentinel = object()
    package = sys.modules["parta.vendor.identity_prior"]
    monkeypatch.setitem(sys.modules, "alphabet", sentinel)
    monkeypatch.setattr(vload, "_LOADED", {})
    for module, name in ((letter_prior, "letter_prior"), (alphabet, "alphabet")):
        monkeypatch.setitem(sys.modules, module.__name__, module)
        monkeypatch.setattr(package, name, module)
    fresh = vload.load("letter_prior")
    assert fresh is not letter_prior
    assert sys.modules["alphabet"] is sentinel
    assert fresh.normalize is vload.load("alphabet").normalize


def test_normalize_and_letter_prior_work(fixtures):
    item = fixtures["groups"]["misc"]["items"]["normalised_characters_example"]
    alphabet = vload.load("alphabet")
    assert alphabet.normalize(item["text"]) == item["normalised"]
    assert len(alphabet.normalize(item["text"])) == item["chars"] == 17
    model = vload.load("letter_prior").LetterPrior("t")
    assert model.update("a b. a b. a c.") == 14
    scored = model.bits("a b.")
    assert scored["chars"] == 4 and 0.0 < scored["bpc"] < alphabet.UNIFORM_BITS

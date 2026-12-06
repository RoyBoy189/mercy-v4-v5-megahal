"""The hash-checked corpus loaders (BUILD_SPEC S19; PREREG P3.4, P3.5, P4.6.5, P8.5)."""

import hashlib
import json

import pytest

from parta import corpus
from parta import errors
from parta import paths
from parta import symbols

SEED_SHA = "0eba71383012cab3031349cefda2c01b833ec6037eed954a5b3ff4f0a25d5c53"  # S19.1, P3.4
# PREREG P3.5: file -> (dialogues, lines, seed lines, partner:human lines, bytes, sha256)
P3_5 = {
    "corpus/pool_sample_v1.jsonl": (
        1000, 7780, 3890, 3890, 1243066,
        "335fb83540aae221f78482374d86d894c9a9ef1564001159e95ec1805dfa9bd6"),
    "corpus/pool_cues_v1.jsonl": (
        200, 1534, 767, 767, 243946,
        "4fdfafd0c2e9863b249333dc4c4eed2996d6a5832318e822ff1e68ceec9df10d"),
    "corpus/pool_voicecheck_v1.jsonl": (
        3600, 26878, 13439, 13439, 4335016,
        "a937bcf248c3bc033855c4afd666d548e9cf69614aedb60af408ba69fb56964f"),
}
LOADERS = {
    "corpus/pool_sample_v1.jsonl": corpus.load_pool_sample,
    "corpus/pool_cues_v1.jsonl": corpus.load_cues,
    "corpus/pool_voicecheck_v1.jsonl": corpus.load_voicecheck,
}


@pytest.fixture(scope="module")
def manifest():
    return json.loads((paths.HERE / corpus.MANIFEST).read_bytes().decode("utf-8"))


@pytest.fixture(scope="module")
def loaded():
    return {rel: loader() for rel, loader in LOADERS.items()}


def dialogues_of(rows):
    """[(corpus, dialogue_id), [row, ...]] in file order; a dialogue is one unbroken stretch."""
    out = []
    for row in rows:
        key = (row["corpus"], row["dialogue_id"])
        if not out or out[-1][0] != key:
            out.append((key, []))
        out[-1][1].append(row)
    return out


# ---------------------------------------------------------------- the manifest
def test_manifest_layout(manifest):
    assert manifest["format"] == "parta-corpus-manifest-v1"
    files = [row["file"] for row in manifest["files"]]
    assert files == sorted(files) == sorted([corpus.SEED_FILE] + list(P3_5))
    for row in manifest["files"]:
        assert sorted(row) == ["bytes", "file", "lines", "section", "sha256"]


# ---------------------------------------------------------------- the seed
def test_seed_is_349_lines_and_19737_characters(manifest):
    seed = corpus.load_seed()
    assert seed.file == "corpus/personality_default.txt" and seed.kind == "seed"
    assert len(seed) == len(seed.rows) == 349
    assert sum(len(line) for line in seed.rows) == 19737
    assert seed.sha256 == SEED_SHA
    section = manifest["seed"]
    assert section["lines"] == 349 and section["chars_without_line_ends"] == 19737
    assert all(line != "" for line in seed.rows) and section["blank_lines"] == 0
    assert all(line.isascii() for line in seed.rows) and section["ascii_only"] is True
    assert not any("\r" in line or "\n" in line for line in seed.rows)
    assert seed.texts() == list(seed.rows)


def test_seed_file_bytes_match_s19_1():
    raw = (paths.HERE / corpus.SEED_FILE).read_bytes()
    assert len(raw) == 20435 and hashlib.sha256(raw).hexdigest() == SEED_SHA
    assert raw.count(b"\r\n") == 349 == raw.count(b"\n")
    assert "\r\n".join(corpus.load_seed().rows).encode("utf-8") + b"\r\n" == raw


def test_seed_items_follow_s19_2():
    seed = corpus.load_seed()
    items = seed.items()
    assert len(items) == 349
    for i, (text, cls, session, turn, prov) in enumerate(items):
        assert text == seed.rows[i]
        assert cls == "seed" and session == "seed:megahal_personality" and turn == i
        assert prov == {"source": "corpus/personality_default.txt", "sha256": SEED_SHA, "row": i}


# ---------------------------------------------------------------- the three pool files
@pytest.mark.parametrize("rel", sorted(P3_5))
def test_line_and_class_counts_equal_manifest_and_p3_5(rel, loaded, manifest):
    dialogues, lines, n_seed, n_heard, size, sha = P3_5[rel]
    got = loaded[rel]
    by_class = {cls: sum(1 for row in got.rows if row["class"] == cls)
                for cls in symbols.LEARNED_CLASSES}
    assert got.file == rel and got.kind == "pool"
    assert len(got) == lines
    assert by_class == {"seed": n_seed, "partner:human": n_heard}
    assert len(dialogues_of(got.rows)) == dialogues
    assert got.sha256 == sha

    files_row = [row for row in manifest["files"] if row["file"] == rel][0]
    assert (files_row["lines"], files_row["bytes"], files_row["sha256"]) == (lines, size, sha)
    assert files_row["section"] == "pool"
    out = manifest["pool"]["outputs"][rel]
    assert out["lines"] == lines and out["dialogues"] == dialogues
    assert out["lines_by_class"] == by_class
    assert (out["bytes"], out["sha256"]) == (size, sha)
    for name, counts in out["by_corpus"].items():
        rows = [row for row in got.rows if row["corpus"] == name]
        assert counts["lines"] == len(rows)
        assert counts["dialogues"] == len(dialogues_of(rows))
        assert counts["lines_by_class"] == {
            cls: sum(1 for row in rows if row["class"] == cls)
            for cls in symbols.LEARNED_CLASSES}
    assert sum(c["lines"] for c in out["by_corpus"].values()) == lines


@pytest.mark.parametrize("rel", sorted(P3_5))
def test_byte_form_of_s19_6(rel, loaded):
    raw = (paths.HERE / rel).read_bytes()
    assert len(raw) == P3_5[rel][4]
    assert b"\r" not in raw and not raw.startswith(b"\xef\xbb\xbf") and raw.endswith(b"\n")
    again = "".join(
        json.dumps(row, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n"
        for row in loaded[rel].rows).encode("utf-8")
    assert again == raw
    for row in loaded[rel].rows:
        assert sorted(row) == ["class", "corpus", "dialogue_id", "text", "utt"]
        assert type(row["utt"]) is int and type(row["text"]) is str


@pytest.mark.parametrize("rel", sorted(P3_5))
def test_order_and_class_rule_of_s19_4(rel, loaded, manifest):
    got = dialogues_of(loaded[rel].rows)
    assert len({key for key, _ in got}) == len(got)  # no dialogue is split in two
    digests = [hashlib.sha256(("parta-pool-sample-v1|" + c + "|" + d).encode("utf-8")).hexdigest()
               for (c, d), _ in got]
    assert digests == sorted(digests)  # rank order (S19.3)
    out = manifest["pool"]["outputs"][rel]
    assert out["first_dialogue"]["digest"] == digests[0]
    assert out["last_dialogue"]["digest"] == digests[-1]
    first_utt = {}
    for (name, _), rows in got:
        utts = [row["utt"] for row in rows]
        assert utts == sorted(set(utts)) and utts[0] >= 0
        for row in rows:  # S19.4 rule 3: odd u is seed, even u is partner:human
            assert row["class"] == ("seed" if row["utt"] % 2 == 1 else "partner:human")
        first_utt.setdefault(name, {})
        first_utt[name][utts[0]] = first_utt[name].get(utts[0], 0) + 1
    shift = {"personachat": 0, "empatheticdialogues": -1}  # S19.4 rule 1: u of the first context
    for name, counts in out["by_corpus"].items():
        want = {int(t) + shift[name]: n for t, n in counts["first_turn_idx"].items()}
        assert first_utt[name] == want


def test_unusual_starts_are_six_and_all_in_the_voicecheck_file(loaded):
    late = {rel: sum(1 for _, rows in dialogues_of(got.rows) if rows[0]["utt"] != 0)
            for rel, got in loaded.items()}
    assert late == {"corpus/pool_sample_v1.jsonl": 0, "corpus/pool_cues_v1.jsonl": 0,
                    "corpus/pool_voicecheck_v1.jsonl": 6}


@pytest.mark.parametrize("rel", sorted(P3_5))
def test_no_pool_line_is_wordless(rel, loaded):
    assert all(any(ch.isalnum() for ch in row["text"]) for row in loaded[rel].rows)


def test_cue_file_has_the_lines_the_checks_need(loaded, manifest):
    cues = loaded["corpus/pool_cues_v1.jsonl"]
    assert len(cues) >= 1000  # P4.6.5
    assert manifest["pool"]["outputs"][cues.file]["min_lines_required"] == 1000
    assert cues.texts()[0] == cues.rows[0]["text"] and len(cues.texts()) == len(cues)
    with pytest.raises(ValueError):  # S19.7: cue lines are never taken in as corpus
        cues.items()


def test_pool_items_follow_s19_5(loaded):
    q = loaded["corpus/pool_sample_v1.jsonl"]
    items = q.items()
    assert len(items) == 7780
    for i, (text, cls, session, turn, prov) in enumerate(items):
        row = q.rows[i]
        assert (text, cls, turn) == (row["text"], row["class"], row["utt"])
        assert session == "pool:" + row["corpus"] + ":" + row["dialogue_id"]
        assert prov == {"source": "corpus/pool_sample_v1.jsonl", "sha256": q.sha256, "row": i}


def test_each_call_returns_fresh_rows():
    a, b = corpus.load_cues(), corpus.load_cues()
    assert a.rows == b.rows and a.rows[0] is not b.rows[0]


# ---------------------------------------------------------------- refusals (copies in basetemp)
def copy_to(dst_root, rels):
    for rel in rels:
        target = dst_root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((paths.HERE / rel).read_bytes())


def test_an_untouched_copy_loads(tmp_path, monkeypatch):
    copy_to(tmp_path, [corpus.MANIFEST, corpus.SEED_FILE, corpus.CUES_FILE])
    monkeypatch.setattr(corpus, "ROOT", tmp_path)
    assert len(corpus.load_seed()) == 349 and len(corpus.load_cues()) == 1534


def test_a_tampered_seed_is_refused(tmp_path, monkeypatch):
    copy_to(tmp_path, [corpus.MANIFEST, corpus.SEED_FILE])
    target = tmp_path / corpus.SEED_FILE
    raw = target.read_bytes()
    target.write_bytes(raw.replace(b"\r\n", b"\n"))  # same lines, other line ends
    monkeypatch.setattr(corpus, "ROOT", tmp_path)
    with pytest.raises(errors.InputHashError):
        corpus.load_seed()


def test_a_tampered_pool_file_is_refused(tmp_path, monkeypatch):
    copy_to(tmp_path, [corpus.MANIFEST, corpus.CUES_FILE])
    target = tmp_path / corpus.CUES_FILE
    raw = target.read_bytes()
    target.write_bytes(raw[:-2] + (b"?" if raw[-2:-1] != b"?" else b"!") + raw[-1:])
    monkeypatch.setattr(corpus, "ROOT", tmp_path)
    with pytest.raises(errors.InputHashError):
        corpus.load_cues()
    with pytest.raises(FileNotFoundError):  # a file that is not there is not loaded either
        corpus.load_pool_sample()


def test_a_file_missing_from_the_manifest_is_refused(tmp_path, monkeypatch):
    copy_to(tmp_path, [corpus.MANIFEST, corpus.SEED_FILE])
    path = tmp_path / corpus.MANIFEST
    manifest = json.loads(path.read_bytes().decode("utf-8"))
    manifest["files"] = [row for row in manifest["files"] if row["file"] != corpus.SEED_FILE]
    path.write_bytes(json.dumps(manifest).encode("utf-8"))
    monkeypatch.setattr(corpus, "ROOT", tmp_path)
    with pytest.raises(errors.InputHashError):
        corpus.load_seed()


def write_pool_copy(root, rel, data, lines):
    (root / "corpus").mkdir(parents=True, exist_ok=True)
    (root / rel).write_bytes(data)
    manifest = {"format": "parta-corpus-manifest-v1", "files": [{
        "file": rel, "section": "pool", "bytes": len(data), "lines": lines,
        "sha256": hashlib.sha256(data).hexdigest()}]}
    (root / corpus.MANIFEST).write_bytes(json.dumps(manifest).encode("utf-8"))


def test_pool_files_are_split_on_lf_only(tmp_path, monkeypatch):
    # U+2028, U+0085 and a form feed are line ends for splitlines(), not for S19.6.
    texts = ["one two", "three\u0085four\x0cfive"]
    rows = [{"class": "seed", "corpus": "c", "dialogue_id": "d", "text": t, "utt": 2 * i + 1}
            for i, t in enumerate(texts)]
    data = "".join(json.dumps(r, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n"
                   for r in rows).encode("utf-8")
    assert len(data.decode("utf-8").splitlines()) > 2
    write_pool_copy(tmp_path, corpus.POOL_SAMPLE_FILE, data, 2)
    monkeypatch.setattr(corpus, "ROOT", tmp_path)
    assert corpus.load_pool_sample().texts() == texts


def test_a_pool_file_without_a_final_line_feed_is_refused(tmp_path, monkeypatch):
    row = {"class": "seed", "corpus": "c", "dialogue_id": "d", "text": "t", "utt": 1}
    data = json.dumps(row, sort_keys=True, separators=(",", ":")).encode("utf-8")
    write_pool_copy(tmp_path, corpus.POOL_SAMPLE_FILE, data, 1)
    monkeypatch.setattr(corpus, "ROOT", tmp_path)
    with pytest.raises(ValueError):
        corpus.load_pool_sample()

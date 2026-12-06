"""Step 0 of the CTP program: build the frozen boot pool from the two official archives. 0 calls.
    py -3 experiments/ctp/pool/build_pool.py            -> pool.jsonl, FOLDS.json, POOL_MANIFEST.json
    py -3 experiments/ctp/pool/build_pool.py --smoke    -> parse the Gutenberg plays with the same pair format (wiring only)
Side-effect-free import; explicit main. This script NEVER imports a run loader and never opens a run file: the pool is
built from the archives alone, so no partner (dana / teo / noor / fl-ask) content can be in it by construction.
Rows: {corpus, dialogue_id, turn_idx, context, response, direction}. Every supplied annotation (persona lines,
situations / prompts, emotion labels, self-evaluations, tags, candidate lists) is dropped."""
from __future__ import annotations

import csv
import hashlib
import json
import random
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
RAW = HERE / "raw"
SEED = 20260930
N_FOLDS = 5
SOURCES = {
    "empatheticdialogues": {"archive": "empatheticdialogues.tar.gz",
                            "url": "https://dl.fbaipublicfiles.com/parlai/empatheticdialogues/empatheticdialogues.tar.gz",
                            "files": ["ed/empatheticdialogues/train.csv", "ed/empatheticdialogues/valid.csv", "ed/empatheticdialogues/test.csv"],
                            "direction": "speaker->listener only", "paper": "Rashkin, Smith, Li & Boureau, ACL 2019"},
    "personachat": {"archive": "personachat.tgz", "url": "http://parl.ai/downloads/personachat/personachat.tgz",
                    "files": ["pc/personachat/train_none_original.txt", "pc/personachat/valid_none_original.txt", "pc/personachat/test_none_original.txt"],
                    "direction": "both", "paper": "Zhang et al., ACL 2018 (ConvAI2 release via ParlAI)"},
}
LICENCE_PINS = {
    "empatheticdialogues": {"file": "ED_LICENSE.txt", "source": "https://raw.githubusercontent.com/facebookresearch/EmpatheticDialogues/master/LICENSE",
                            "note": "the archive itself carries no licence file; text pinned from the official repository"},
    "personachat": {"file": "parlai_task_list.py", "source": "https://raw.githubusercontent.com/facebookresearch/ParlAI/main/parlai/tasks/task_list.py",
                    "note": "the archive itself carries no licence file; the ParlAI task registry entry is pinned (its 'license' field, if present, is quoted in the manifest)"},
}
LEAK_PATTERNS = [r"your persona:", r"partner's persona:", r"_comma_", r"selfeval", r"\bhit:\d+_conv:", r"\|"]


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def clean(s):
    return " ".join((s or "").replace("_comma_", ",").split())


# ---------------------------------------------------------------- parsers
def parse_ed(paths):
    """ED csv: conv_id, utterance_idx, context(emotion), prompt(situation), speaker_idx, utterance, selfeval, tags.
    speaker_idx is a crowdworker id (values like 27, 126), NOT a 0/1 role: the SPEAKER is the worker who opens the
    conversation (utterance_idx 1) and the LISTENER is the other. Pairs: speaker turn k -> listener turn k+1 only."""
    convs = defaultdict(dict)
    for p in paths:
        with open(p, encoding="utf-8", newline="") as fh:
            for x in csv.DictReader(fh):
                convs[x["conv_id"]][int(x["utterance_idx"])] = (int(x["speaker_idx"]), clean(x["utterance"]))
    rows, n_turns = [], 0
    for cid, turns in convs.items():
        idxs = sorted(turns)
        n_turns += len(idxs)
        speaker = turns[idxs[0]][0]   # speaker_idx is a WORKER id, not a role: the speaker is whoever opens the conversation
        for a, b in zip(idxs, idxs[1:]):
            if b != a + 1:
                continue
            sa, ta = turns[a]; sb, tb = turns[b]
            if sa == speaker and sb != speaker and ta and tb:
                rows.append({"corpus": "empatheticdialogues", "dialogue_id": cid, "turn_idx": a, "context": ta, "response": tb, "direction": "speaker->listener"})
    return rows, {"dialogues": len(convs), "utterances": n_turns}


def parse_personachat(paths):
    """PersonaChat *_none_original: lines 'N <partner turn>\\t<own turn>\\t<reward>\\t<candidates|...>'; N resets to 1 per
    dialogue; the two tab fields are consecutive turns by the two speakers. Candidates and everything after the second tab
    are dropped. Pairs in both directions (every turn is context for the next)."""
    rows, n_dial, n_turns = [], 0, 0
    for p in paths:
        turns, did = [], None
        def flush():
            nonlocal n_dial, n_turns
            if turns:
                n_dial += 1; n_turns += len(turns)
                for k, (a, b) in enumerate(zip(turns, turns[1:])):
                    if a and b:
                        rows.append({"corpus": "personachat", "dialogue_id": did, "turn_idx": k, "context": a, "response": b, "direction": "both"})
        with open(p, encoding="utf-8") as fh:
            for line in fh:
                m = re.match(r"^(\d+) (.*)$", line.rstrip("\n"))
                if not m:
                    continue
                n, body = int(m.group(1)), m.group(2)
                if n == 1:
                    flush(); turns = []; did = f"{Path(p).stem}:{n_dial}"
                if body.startswith("your persona:") or body.startswith("partner's persona:"):
                    continue
                fields = body.split("\t")
                if len(fields) >= 2:
                    turns.append(clean(fields[0])); turns.append(clean(fields[1]))
        flush()
    return rows, {"dialogues": n_dial, "utterances": n_turns}


SPEAKER = re.compile(r"^([A-Z][A-Z'-]*(?:\.? [A-Z][A-Z'-]*)*)(?=[\s.\[])\s*(\[[^\]]*\])?\s*\.?\s*")
STAGE = re.compile(r"\[[^\]]*\]", re.S)


def parse_play(path):
    """Wiring smoke only (N5's play parser, copied so this script imports no run module)."""
    t = Path(path).read_text(encoding="utf-8-sig").replace("’", "'")
    body = t.split("*** START", 1)[1].split("\n", 1)[1].split("*** END", 1)[0]
    utts = []
    for para in re.split(r"\n\s*\n", body):
        line = " ".join(para.split()); m = SPEAKER.match(line)
        if not m or not line[:2].isupper():
            continue
        sp = m.group(1).strip(" .")
        if len(sp) < 2 or "ACT" in sp.split():
            continue
        text = re.sub(r"^\.\s*", "", STAGE.sub(" ", line[m.end():])).strip()
        if text:
            utts.append((sp, " ".join(text.split())))
    rows = []
    for k, (a, b) in enumerate(zip(utts, utts[1:])):
        if a[0] != b[0]:
            rows.append({"corpus": "play:" + Path(path).stem, "dialogue_id": Path(path).stem, "turn_idx": k, "context": a[1], "response": b[1], "direction": "both"})
    return rows


# ---------------------------------------------------------------- main
def main(smoke=False):
    if smoke:
        books = HERE.parents[1] / "seedling/out/books"
        n = 0
        for name in ("pg844.txt", "pg3825.txt"):
            r = parse_play(books / name); n += len(r); print(name, len(r), r[0] if r else None)
        print("play pairs total", n, "(N5 reference 1883)"); return
    rng = random.Random(SEED)
    manifest = {"built": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "seed": SEED, "sources": {}, "licences": {}, "leak_scan": {}, "folds": N_FOLDS}
    rows = []
    for name, src in SOURCES.items():
        arch = RAW / src["archive"]
        entry = {"url": src["url"], "archive": src["archive"], "archive_sha256": sha(arch), "archive_bytes": arch.stat().st_size,
                 "files": {f: sha(RAW / f) for f in src["files"]}, "direction": src["direction"], "paper": src["paper"]}
        parsed, counts = (parse_ed if name == "empatheticdialogues" else parse_personachat)([RAW / f for f in src["files"]])
        entry.update(counts); entry["pairs"] = len(parsed)
        entry["generic_top5"] = Counter(" ".join(r["response"].lower().split()) for r in parsed).most_common(5)
        manifest["sources"][name] = entry
        rows.extend(parsed)
    for name, pin in LICENCE_PINS.items():
        p = RAW / pin["file"]
        text = p.read_text(encoding="utf-8", errors="replace")
        lic = {"source": pin["source"], "pinned_file": pin["file"], "sha256": sha(p), "note": pin["note"]}
        if name == "empatheticdialogues":
            lic["first_line"] = text.strip().splitlines()[0][:200]
        else:
            m = re.search(r'"id":\s*"Persona-Chat".*?\n    \},', text, re.S)
            blk = m.group(0) if m else ""
            lm = re.search(r'"license":\s*"([^"]+)"', blk)
            lic["registry_entry_excerpt"] = " ".join(blk.split())[:600]; lic["license_field"] = lm.group(1) if lm else None
            lic["finding"] = ("the ParlAI registry entry for Persona-Chat carries NO licence field or statement; the CC BY 4.0 "
                              "claim made in the room is NOT confirmed by any pinned artefact and must be resolved by Roy before "
                              "PersonaChat is used beyond local research")
            m2 = re.search(r'"id":\s*"EmpatheticDialogues".*?\n    \},', text, re.S)
            lic["ed_registry_statement"] = " ".join((m2.group(0) if m2 else "").split())[:400]
        manifest["licences"][name] = lic
    # leak scan over the pool text
    joined = "\n".join(r["context"] + "\n" + r["response"] for r in rows)
    manifest["leak_scan"] = {pat: len(re.findall(pat, joined)) for pat in LEAK_PATTERNS}
    manifest["leak_scan"]["fields_present"] = sorted({k for r in rows for k in r})
    # folds by dialogue
    dids = sorted({(r["corpus"], r["dialogue_id"]) for r in rows}); rng.shuffle(dids)
    folds = {f"{c}|{d}": i % N_FOLDS for i, (c, d) in enumerate(dids)}
    out = HERE / "pool.jsonl"
    with open(out, "w", encoding="utf-8", newline="\n") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    (HERE / "FOLDS.json").write_text(json.dumps({"seed": SEED, "n_folds": N_FOLDS, "by_dialogue": folds}, indent=0), encoding="utf-8")
    manifest["pool"] = {"path": "pool.jsonl", "rows": len(rows), "sha256": sha(out), "folds_sha256": sha(HERE / "FOLDS.json"),
                        "fold_sizes": dict(Counter(folds.values()))}
    manifest["assertions"] = {"no_run_loader_imported": True, "no_run_file_opened": True,
                              "note": "built from the archives alone; partner content absent by construction"}
    (HERE / "POOL_MANIFEST.json").write_text(json.dumps(manifest, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in manifest.items() if k != "licences"}, indent=1, ensure_ascii=False))
    print(json.dumps(manifest["licences"], indent=1)[:1500])


if __name__ == "__main__":
    main(smoke="--smoke" in sys.argv)

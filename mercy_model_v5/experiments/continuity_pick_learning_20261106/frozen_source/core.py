"""Pilot-only records, literal ENA surfaces, and fixed baseline. No live calls."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import math
import os
import random
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
VERSION = "continuity-supply-pilot/1"
ACTOR = "sim_gemma"
SUPPLIER = "ena-conversation-surfaces/1"
FORMS = (
    ("mention", 'You mentioned “{quote}”.'),
    ("happened", 'What happened with “{quote}”?'),
    ("feel", 'How do you feel about “{quote}”?'),
    ("do", 'What would you like to do about “{quote}”?'),
)
PROFILES = {
    "work": "Talk about an ordinary workday in a consistent fictional situation of your choice.",
    "cooking": "Talk about making a meal in a consistent fictional situation of your choice.",
    "hobbies": "Talk about practicing a hobby in a consistent fictional situation of your choice.",
    "travel": "Talk about planning or recounting a trip in a consistent fictional situation of your choice.",
}
PARTNER_PROMPT = (
    "You are a fictional adult having an ordinary conversation with Mercy. "
    "Your private profile is supplied below. Treat only the supplied actual conversation as what was said. "
    "Reply naturally to Mercy's actual last response, even if it is awkward; do not invent a better response "
    "for Mercy. Keep your fictional situation consistent. Use familiar words and at most sixty words. "
    "Short answers, clarifications, or revisions are welcome when natural, but are not required at any "
    "particular turn. Do not provide teaching targets, semantic labels, ratings, or explanations of this "
    "protocol. The session has the stated number of exchanges. Return exactly one JSON object with only "
    'the field "text", a nonempty string containing your next utterance.'
)
PICKER_PROMPT = (
    "Imagine being the partner in the actual conversation below. Which single displayed Mercy response "
    "would you prefer next? Choose at most one based on this exchange and the response text. It is okay "
    "to choose no response. Do not repair the options or supply a correct answer. Do not give ratings, "
    "explanations, or semantic labels. Return exactly one JSON object with only the field "
    '"pick_id": copy the chosen candidate_id exactly, or use null if you make no pick.'
)


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(value):
    if not isinstance(value, bytes):
        value = (value if isinstance(value, str) else canonical(value)).encode("utf-8")
    return hashlib.sha256(value).hexdigest()


def utc():
    return datetime.now(timezone.utc).isoformat()


def write_once(path, value):
    """Atomic publication; identical retries are idempotent, conflicting writes fail."""
    path = Path(path)
    body = (canonical(value) + "\n").encode("utf-8")
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if path.read_bytes() != body:
            raise ValueError(f"immutable file conflict: {path}")
        return
    temp = path.parent / ("." + path.name + "." + uuid.uuid4().hex + ".tmp")
    with temp.open("xb") as stream:
        stream.write(body)
        stream.flush()
        os.fsync(stream.fileno())
    # The run has one OS-locked writer. Temporary files from interrupted writes stay uncommitted.
    if path.exists():
        raise ValueError("concurrent immutable writer")
    os.replace(temp, path)


class RunLock:
    def __init__(self, directory):
        self.directory = Path(directory)

    def __enter__(self):
        self.directory.mkdir(parents=True, exist_ok=True)
        self.stream = (self.directory / ".writer.lock").open("a+b")
        if self.stream.seek(0, 2) == 0:
            self.stream.write(b"0")
            self.stream.flush()
        self.stream.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(self.stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self.stream.close()
            raise RuntimeError("another process holds the run lock")
        return self

    def __exit__(self, *args):
        self.stream.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(self.stream.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(self.stream, fcntl.LOCK_UN)
        self.stream.close()


class Journal:
    """Append-only, hash-chained immutable records; no mutable checkpoint authority."""
    def __init__(self, directory):
        self.directory = Path(directory)
        self.records_dir = self.directory / "records"
        self.records_dir.mkdir(parents=True, exist_ok=True)
        self.rows = []
        self.by_id = {}
        previous = "0" * 64
        for path in sorted(self.records_dir.glob("*.json")):
            row = json.loads(path.read_text(encoding="utf-8"))
            body = {k: v for k, v in row.items() if k != "sha256"}
            if row["seq"] != len(self.rows) + 1 or row["previous"] != previous or digest(body) != row["sha256"]:
                raise ValueError(f"journal chain mismatch: {path}")
            if row["record_id"] in self.by_id:
                raise ValueError("duplicate journal identity")
            if path.name != f'{row["seq"]:06d}_{digest(row["record_id"])[:24]}.json':
                raise ValueError("journal filename mismatch")
            self.rows.append(row)
            self.by_id[row["record_id"]] = row
            previous = row["sha256"]

    def get(self, key):
        row = self.by_id.get(key)
        return row["payload"] if row else None

    def append(self, key, kind, payload):
        if key in self.by_id:
            old = self.by_id[key]
            if old["kind"] != kind or old["payload"] != payload:
                raise ValueError(f"conflicting repeated record: {key}")
            return old["payload"]
        identity = self.get("run_identity")
        actor = identity["actor"] if identity else payload.get("actor", "synthetic_test")
        row = {"seq": len(self.rows) + 1, "record_id": key, "kind": kind, "actor": actor,
               "payload": payload, "previous": self.rows[-1]["sha256"] if self.rows else "0" * 64}
        row["sha256"] = digest(row)
        write_once(self.records_dir / f'{row["seq"]:06d}_{digest(key)[:24]}.json', row)
        self.rows.append(row)
        self.by_id[key] = row
        return payload

    def of_kind(self, kind):
        return [row["payload"] for row in self.rows if row["kind"] == kind]


def context(turns):
    visible = [{"role": t["speaker"], "text": t["text"]} for t in turns]
    text = canonical(visible)
    return {"context_event_ids": [t["event_id"] for t in turns], "context": visible,
            "context_serialized": text, "context_sha256": digest(text)}


def candidates(turns):
    partners = [turn for turn in turns if turn["speaker"] == "partner"]
    if not partners or turns[-1]["event_id"] != partners[-1]["event_id"]:
        raise ValueError("a menu must follow the current partner utterance")
    current = partners[-1]["event_id"]
    groups = {}
    for offset, turn in enumerate(reversed(partners[-3:])):
        source = {"event_id": turn["event_id"], "speaker": "partner", "turn_index": turn["turn_index"],
                  "span": [0, len(turn["text"])], "text_sha256": digest(turn["text"]),
                  "source_offset": offset}
        for form_id, template in FORMS:
            text = template.format(quote=turn["text"])
            groups.setdefault(text, {"form": form_id, "sources": []})["sources"].append(source)
    result = []
    for text, group in groups.items():
        sources = sorted(group["sources"], key=lambda s: (-s["turn_index"], s["event_id"]))
        result.append({"candidate_id": digest([SUPPLIER, text]), "text": text, "form": group["form"],
                       "sources": sources, "canonical_source": sources[0],
                       "earlier_source_only": all(s["event_id"] != current for s in sources)})
    text = "Go on."
    result.append({"candidate_id": digest([SUPPLIER, text]), "text": text, "form": "floor", "sources": [],
                   "canonical_source": None, "earlier_source_only": False})
    return sorted(result, key=lambda c: c["candidate_id"])


def verify_menu(menu, turns):
    if context(turns) != {key: menu[key] for key in context(turns)}:
        raise ValueError("menu context differs from original prefix")
    if candidates(turns) != menu["candidates"]:
        raise ValueError("menu supplier/provenance mismatch")
    if sorted(menu["display_order"]) != sorted(c["candidate_id"] for c in menu["candidates"]):
        raise ValueError("invalid display permutation")
    if menu["baseline_id"] not in menu["display_order"]:
        raise ValueError("baseline not offered")


class Recorder:
    def __init__(self, journal):
        self.journal = journal

    def turns(self, session):
        return [t for t in self.journal.of_kind("utterance") if t["session"] == session]

    def append_utterance(self, session, decision, speaker, text):
        if speaker not in ("partner", "mercy") or not isinstance(text, str) or not text.strip():
            raise ValueError("invalid actual utterance")
        key = f"turn:{session}:{decision}:{speaker}"
        old = self.journal.get(key)
        if old:
            if old["text"] != text:
                raise ValueError("conflicting actual speech")
            return old
        prior = self.turns(session)
        expected = "partner" if not prior or prior[-1]["speaker"] == "mercy" else "mercy"
        if speaker != expected:
            raise ValueError("actual speakers must alternate")
        return self.journal.append(key, "utterance", {"event_id": key, "session": session,
            "decision": decision, "speaker": speaker, "text": text, "turn_index": len(prior)})

    def prepare_menu(self, session, decision, encoder, phase, profile):
        key = f"menu:{session}:{decision}"
        old = self.journal.get(key)
        if old:
            return old
        turns = self.turns(session)
        supplied = candidates(turns)
        vectors = encoder.vectors([t["text"] for t in turns] + [c["text"] for c in supplied])
        history = vectors[:len(turns)]
        mean = [sum(row[i] for row in history) / len(history) for i in range(len(history[0]))]
        norm = math.sqrt(sum(v * v for v in mean))
        mean = [v / norm for v in mean] if norm else mean
        scores = {c["candidate_id"]: float(sum(a * b for a, b in zip(mean, vec)))
                  for c, vec in zip(supplied, vectors[len(turns):])}
        if not all(math.isfinite(v) for v in scores.values()):
            raise ValueError("nonfinite baseline")
        baseline = min(supplied, key=lambda c: (-scores[c["candidate_id"]], c["candidate_id"]))
        order = [c["candidate_id"] for c in supplied]
        random.Random(int(digest([VERSION, "display", key])[:16], 16)).shuffle(order)
        menu = {"menu_id": key, "session": session, "decision": decision, "phase": phase, "profile": profile,
                "supplier": SUPPLIER, **context(turns), "candidates": supplied, "display_order": order,
                "baseline_id": baseline["candidate_id"], "baseline_scores": scores,
                "encoding": encoder.details([t["text"] for t in turns] + [c["text"] for c in supplied])}
        verify_menu(menu, turns)
        return self.journal.append(key, "menu", menu)

    def record_pick(self, menu, outcome):
        if outcome["status"] == "valid":
            selected = outcome["value"]["pick_id"]
            if selected is not None and selected not in menu["display_order"]:
                raise ValueError("unshown pick")
            status = "picked" if selected is not None else "no_pick"
        else:
            selected, status = None, "missing"
        return self.journal.append("pick:" + menu["menu_id"], "pick", {
            "menu_id": menu["menu_id"], "phase": menu["phase"], "status": status, "pick_id": selected,
            "request_status": outcome["status"], "request_id": outcome["request_id"]})

    def emit(self, menu):
        choice = next(c for c in menu["candidates"] if c["candidate_id"] == menu["baseline_id"])
        turn = self.append_utterance(menu["session"], menu["decision"], "mercy", choice["text"])
        return self.journal.append("emission:" + menu["menu_id"], "emission", {
            "menu_id": menu["menu_id"], "phase": menu["phase"], "candidate_id": choice["candidate_id"],
            "text": choice["text"], "event_id": turn["event_id"], "form": choice["form"]})


class FrozenEncoder:
    def __init__(self):
        import torch
        torch.set_num_threads(2)
        torch.use_deterministic_algorithms(True)
        path = ROOT / "mercy_search/minilm.py"
        spec = importlib.util.spec_from_file_location("continuity_pinned_minilm", path)
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        with torch.no_grad():
            self.encoder = module.MiniLM()
        self.torch = torch
        self.source_module = module
        for parameter in self.encoder.model.parameters():
            parameter.requires_grad_(False)
        self.before = self.state_hash()

    def vectors(self, texts):
        with self.torch.no_grad():
            return self.encoder.vectors(texts).tolist()

    def details(self, texts):
        counts = [len(self.encoder.tokenizer(t, truncation=False)["input_ids"]) for t in texts]
        return {"encoder": "pinned-MiniLM", "token_counts": counts,
                "truncated_indices": [i for i, n in enumerate(counts) if n > 384]}

    def state_hash(self):
        h = hashlib.sha256()
        for name, tensor in sorted(self.encoder.model.state_dict().items()):
            h.update(name.encode())
            h.update(tensor.detach().cpu().contiguous().numpy().tobytes())
        return h.hexdigest()

    def verify_unchanged(self):
        after = self.state_hash()
        if after != self.before:
            raise ValueError("encoder state changed")
        return {"before": self.before, "after": after, "unchanged": True}


class FakeEncoder:
    """Synthetic mechanics only; never a substitute in a live run."""
    def vectors(self, texts):
        rows = []
        for text in texts:
            row = [float(int(digest(text)[i:i+2], 16) - 128) for i in range(0, 32, 2)]
            norm = math.sqrt(sum(x*x for x in row))
            rows.append([x / norm for x in row])
        return rows

    def details(self, texts):
        return {"encoder": "synthetic_test", "texts": len(texts)}

    def verify_unchanged(self):
        return {"synthetic_test": True, "unchanged": True}

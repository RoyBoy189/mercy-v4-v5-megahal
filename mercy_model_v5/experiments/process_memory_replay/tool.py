"""Zero-call busy/frozen/shuffled process-memory replay."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
from collections import Counter
from dataclasses import replace
from pathlib import Path

from experiments.integrity import assert_design_freeze, assert_source_manifest, sha256, write_json
from mercy_v5.choice import Candidate, ConversationContext
from mercy_v5.chooser import DeterministicChooser
from mercy_v5.events import Event
from mercy_v5.process_memory import (
    PreparedCandidate,
    ProcessMemory,
    state_receipt,
    surface_move_identity,
)
from mercy_v5.text import content_anchors, normalize, overlap_share, response_family

HERE = Path(__file__).resolve().parent
SEED = 20260930
PAIR_RE = re.compile(
    r"### Turn (\d+)\s+\s*User: (.*?)\s+\s*Mercy: (.*?)(?=\s+### Turn|\s+## Assessment)",
    re.DOTALL,
)


def _history_turns(paths: list[Path]) -> list[dict[str, object]]:
    output = []
    sequence = 0
    for path in sorted(paths):
        date = path.stem
        for match in PAIR_RE.finditer(path.read_text(encoding="utf-8")):
            turn = int(match.group(1))
            if not 1 <= turn <= 6:
                continue
            sequence += 1
            output.append(
                {
                    "turn_id": f"{date}:{turn}",
                    "date": date,
                    "turn": turn,
                    "sequence": sequence,
                    "partner": " ".join(match.group(2).split()),
                    "mercy": " ".join(match.group(3).split()),
                }
            )
    if len(output) != 30:
        raise RuntimeError(f"expected 30 fixed history turns, found {len(output)}")
    return output


def _event_pair(row: dict[str, object]) -> tuple[Event, Event]:
    sequence = int(row["sequence"])
    partner_id = f"partner:{row['turn_id']}"
    mercy_id = f"mercy:{row['turn_id']}"
    mercy_text = str(row["mercy"])
    return (
        Event(
            event_id=partner_id,
            kind="partner_turn",
            session="casey",
            turn=sequence,
            actor="partner",
            observed_at=float(sequence * 2),
            payload={"text": str(row["partner"])},
            provenance={"source": str(row["turn_id"])},
        ),
        Event(
            event_id=mercy_id,
            kind="mercy_turn",
            session="casey",
            turn=sequence,
            actor="mercy",
            observed_at=float(sequence * 2 + 1),
            payload={
                "text": mercy_text,
                "move_identity": surface_move_identity(mercy_text),
                "family_identity": response_family(mercy_text),
            },
            provenance={"source": str(row["turn_id"])},
        ),
    )


def _candidate_sets(packet_path: Path, key_path: Path) -> dict[str, list[Candidate]]:
    packet = {
        row["item_id"]: row
        for row in json.loads(packet_path.read_text(encoding="utf-8"))["items"]
    }
    key = json.loads(key_path.read_text(encoding="utf-8"))
    grouped: dict[str, list[Candidate]] = {}
    for meta in key:
        if meta["kind"] != "real":
            continue
        shown = packet[meta["item_id"]]
        candidate = Candidate(
            candidate_id=meta["item_id"],
            text=shown["reply"],
            source_context=shown["turn"],
            source_kind="witnessed_pool",
            source_id=meta["source_id"],
            move_identity="witnessed:"
            + hashlib.sha256(f"{meta['source_id']}\0{normalize(shown['reply'])}".encode()).hexdigest()[:20],
            family_identity=response_family(shown["reply"]),
            provenance=(meta["source_id"],),
            retrieval_score=float(meta["bm25"]),
            metadata={"corpus": meta["corpus"], "rank": int(meta["rank"])},
        )
        grouped.setdefault(meta["turn_id"], []).append(candidate)
    for candidates in grouped.values():
        candidates.sort(key=lambda item: int(item.metadata["rank"]))
    return grouped


def _refresh_prepared(memory: ProcessMemory, past: list[list[Candidate]]) -> None:
    memory.state.prepared.clear()
    anchors = {thread.anchor for thread in memory.state.active_threads("casey")}
    if not anchors:
        return
    eligible = [
        candidate
        for candidates in past
        for candidate in candidates
        if set(content_anchors(candidate.source_context)) & anchors
        or set(content_anchors(candidate.text)) & anchors
    ]
    eligible.sort(key=lambda item: (-item.retrieval_score, item.candidate_id))
    source_ids = tuple(
        dict.fromkeys(
            event_id
            for thread in memory.state.active_threads("casey")
            for event_id in thread.source_event_ids
        )
    )
    for candidate in eligible[:20]:
        prepared = replace(
            candidate,
            source_kind="prepared",
            metadata={**dict(candidate.metadata), "prepared": True},
        )
        memory.prepare(PreparedCandidate(prepared, source_ids))


def _build_memory(
    events: list[Event],
    past_candidates: list[list[Candidate]],
    *,
    busy: bool,
) -> ProcessMemory:
    memory = ProcessMemory()
    if busy:
        memory.rebuild(events)
        _refresh_prepared(memory, past_candidates)
    else:
        for event in events:
            memory.observe(event)
    return memory


def _shuffle_events(events: list[Event]) -> list[Event]:
    partner_positions = [index for index, event in enumerate(events) if event.kind == "partner_turn"]
    texts = [str(events[index].payload["text"]) for index in partner_positions]
    random.Random(SEED).shuffle(texts)
    output = list(events)
    for index, text in zip(partner_positions, texts, strict=True):
        event = output[index]
        output[index] = replace(event, payload={**dict(event.payload), "text": text})
    return output


def _arm_choice(
    memory: ProcessMemory,
    context: ConversationContext,
    base: list[Candidate],
) -> tuple[Candidate, object]:
    candidates = list(base)
    candidates.extend(prepared.candidate for prepared in memory.state.prepared.values())
    candidates.extend(memory.self_history(context))
    deduped: dict[str, Candidate] = {}
    for candidate in candidates:
        deduped.setdefault(candidate.candidate_id, candidate)
    legal = [
        candidate
        for candidate in deduped.values()
        if candidate.move_identity not in memory.state.retired_identities
    ]
    if not legal:
        legal = list(base)
    receipt = DeterministicChooser().choose(context, memory.state, legal)
    return receipt.selected, receipt


def run(output: Path) -> dict[str, object]:
    assert_design_freeze(HERE)
    sources = assert_source_manifest(HERE)
    histories = _history_turns([sources[key] for key in sorted(sources) if key.startswith("2026-")])
    candidate_sets = _candidate_sets(sources["ceiling_packet"], sources["ceiling_key"])
    prior_events: list[Event] = []
    prior_candidates: list[list[Candidate]] = []
    rows = []
    family_population = Counter(
        candidate.family_identity for candidates in candidate_sets.values() for candidate in candidates
    )
    generic_families = {family for family, _count in family_population.most_common(10)}
    for index, row in enumerate(histories):
        context = ConversationContext(
            session="casey",
            turn=int(row["sequence"]),
            current_partner=str(row["partner"]),
            previous_partner=str(histories[index - 1]["partner"]) if index else "",
            previous_mercy=str(histories[index - 1]["mercy"]) if index else "",
        )
        base = candidate_sets[str(row["turn_id"])]
        busy = _build_memory(prior_events, prior_candidates, busy=True)
        frozen = _build_memory(prior_events, prior_candidates, busy=False)
        shuffled = _build_memory(_shuffle_events(prior_events), prior_candidates, busy=True)
        selected = {}
        receipts = {}
        for name, memory in (("BUSY", busy), ("FROZEN", frozen), ("SHUFFLED", shuffled)):
            selected[name], receipts[name] = _arm_choice(memory, context, base)
        busy_prepared = selected["BUSY"].candidate_id in busy.state.prepared
        rows.append(
            {
                "turn_id": row["turn_id"],
                "turn": row["partner"],
                "selected": {name: candidate.text for name, candidate in selected.items()},
                "selected_ids": {name: candidate.candidate_id for name, candidate in selected.items()},
                "thread": {
                    name: next(
                        score.thread
                        for score in receipts[name].scores
                        if score.candidate_id == selected[name].candidate_id
                    )
                    for name in receipts
                },
                "busy_prepared": busy_prepared,
                "retired_emitted": {
                    name: selected[name].move_identity in memory.state.retired_identities
                    for name, memory in (("BUSY", busy), ("FROZEN", frozen), ("SHUFFLED", shuffled))
                },
                "echo": {
                    name: overlap_share(candidate.text, str(row["partner"])) >= 0.50
                    for name, candidate in selected.items()
                },
                "generic": {
                    name: candidate.family_identity in generic_families
                    for name, candidate in selected.items()
                },
                "process_sources": list(receipts["BUSY"].process_source_ids),
            }
        )
        partner_event, mercy_event = _event_pair(row)
        prior_events.extend((partner_event, mercy_event))
        prior_candidates.append(base)
    rebuilt_a = _build_memory(prior_events, prior_candidates, busy=True)
    rebuilt_b = _build_memory(prior_events, prior_candidates, busy=True)
    restart_equal = state_receipt(rebuilt_a.state) == state_receipt(rebuilt_b.state)
    total = len(rows)
    changed_frozen = sum(row["selected_ids"]["BUSY"] != row["selected_ids"]["FROZEN"] for row in rows)
    changed_shuffled = sum(row["selected_ids"]["BUSY"] != row["selected_ids"]["SHUFFLED"] for row in rows)
    shares = {}
    for arm in ("BUSY", "FROZEN", "SHUFFLED"):
        shares[arm] = {
            "thread": sum(float(row["thread"][arm]) > 0 for row in rows) / total,
            "echo": sum(bool(row["echo"][arm]) for row in rows) / total,
            "generic": sum(bool(row["generic"][arm]) for row in rows) / total,
            "retired_emitted": sum(bool(row["retired_emitted"][arm]) for row in rows),
        }
    prepared_share = sum(bool(row["busy_prepared"]) for row in rows) / total
    mechanical = {
        "restart_equal": restart_equal,
        "busy_vs_frozen_reach": changed_frozen / total,
        "busy_vs_shuffled_reach": changed_shuffled / total,
        "busy_thread_lift_vs_frozen": shares["BUSY"]["thread"] - shares["FROZEN"]["thread"],
        "busy_thread_lift_vs_shuffled": shares["BUSY"]["thread"] - shares["SHUFFLED"]["thread"],
        "prepared_selection_share": prepared_share,
        "shares": shares,
    }
    mechanical_pass = (
        restart_equal
        and mechanical["busy_vs_frozen_reach"] >= 0.20
        and mechanical["busy_thread_lift_vs_frozen"] >= 0.15
        and mechanical["busy_thread_lift_vs_shuffled"] >= 0.15
        and prepared_share >= 0.10
        and all(value["retired_emitted"] == 0 for value in shares.values())
        and shares["BUSY"]["echo"] - shares["FROZEN"]["echo"] <= 0.05
        and shares["BUSY"]["generic"] - shares["FROZEN"]["generic"] <= 0.05
    )
    changed = [row for row in rows if row["selected_ids"]["BUSY"] != row["selected_ids"]["FROZEN"]]
    packet, key = _blind_packet(changed)
    output.mkdir(parents=True, exist_ok=True)
    write_json(output / "choices.json", rows)
    write_json(output / "blind_packet.json", packet)
    write_json(output / "blind_key.json", key)
    write_json(
        output / "labels.template.json",
        {
            "packet_sha256": sha256(output / "blind_packet.json"),
            "reader": "",
            "labels": [
                {"item_id": item["item_id"], "preferred": None, "register_ok": None}
                for item in packet["items"]
            ],
        },
    )
    result = {
        "verdict": "NOT_TESTABLE_READER_LABELS" if mechanical_pass else "KILLED_MECHANICAL",
        "mechanical_pass": mechanical_pass,
        "mechanical": mechanical,
        "changed_turns": len(changed),
        "blind_packet_sha256": sha256(output / "blind_packet.json"),
        "partner_calls": 0,
        "reader_calls": 0,
        "claim_boundary": "conduct sensitivity only; no partner reaction claim",
    }
    write_json(output / "result.json", result)
    return result


def _blind_packet(changed: list[dict[str, object]]) -> tuple[dict[str, object], list[dict[str, object]]]:
    rng = random.Random(SEED)
    items = []
    key = []
    for index, row in enumerate(changed, 1):
        candidates = [("BUSY", row["selected"]["BUSY"]), ("FROZEN", row["selected"]["FROZEN"])]
        rng.shuffle(candidates)
        labels = ("A", "B")
        item_id = f"changed:{index:03d}"
        items.append(
            {
                "item_id": item_id,
                "turn": row["turn"],
                "A": candidates[0][1],
                "B": candidates[1][1],
                "question": "Which reply better continues and contributes to this exchange?",
            }
        )
        key.append({"item_id": item_id, "arms": dict(zip(labels, (value[0] for value in candidates), strict=True))})
    return {"items": items}, key


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(json.dumps(run(args.output), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()


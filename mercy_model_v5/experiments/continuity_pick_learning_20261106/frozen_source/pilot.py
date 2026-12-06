"""Freeze, run only smoke/pilot/audit, and stop. No training or counted-study path."""
from __future__ import annotations

import importlib.metadata
import json
import platform
from pathlib import Path

from core import (ACTOR, FORMS, HERE, PARTNER_PROMPT, PICKER_PROMPT, PROFILES, ROOT, VERSION,
                  Journal, Recorder, context, digest, utc, write_once)
from provider import CAP, Caller, picker_body, partner_body, reversed_body

CODE_FILES = ("core.py", "provider.py", "analyze.py", "pilot.py", "run.py", "tests/test_pilot.py", "README.md", "ANTECEDENTS.json")
MANIFEST_PATH = HERE / "PILOT_MANIFEST.json"


def source_pins():
    result = {str((HERE / name).resolve()): digest((HERE / name).read_bytes()) for name in CODE_FILES}
    source = ROOT / "mercy_search/minilm.py"
    result[str(source)] = digest(source.read_bytes())
    # Read constants with AST, never execute or load the model during freeze/analysis.
    import ast
    tree = ast.parse(source.read_text(encoding="utf-8"))
    values = {}
    for statement in tree.body:
        if isinstance(statement, ast.Assign):
            for target in statement.targets:
                if isinstance(target, ast.Name) and target.id == "MODEL_FILES":
                    values["files"] = ast.literal_eval(statement.value)
    model_dir = Path("C:/Users/roypo/.cache/huggingface/hub/models--sentence-transformers--all-MiniLM-L6-v2/"
                     "snapshots/1110a243fdf4706b3f48f1d95db1a4f5529b4d41")
    for name, expected in values["files"].items():
        got = digest((model_dir / name).read_bytes())
        if got != expected:
            raise ValueError("encoder artifact mismatch: " + name)
        result[str(model_dir / name)] = got
    return result


def dependencies():
    return {"python": platform.python_version(), **{name: importlib.metadata.version(name)
            for name in ("torch", "numpy", "transformers", "tokenizers", "pytest")}}


def freeze():
    if MANIFEST_PATH.exists():
        return check_manifest()
    manifest = {"version": VERSION, "created_utc": utc(), "actor": ACTOR, "scope": "smoke + pilot + audit only",
        "forms": [list(f) for f in FORMS], "profiles": PROFILES,
        "partner_prompt": PARTNER_PROMPT, "picker_prompt": PICKER_PROMPT,
        "sampling": {role: partner_body("work", PROFILES["work"], "manifest", "smoke", 1, 4, [])["options"]
                     if role == "partner" else picker_body({"phase": "smoke", "profile": "work", "session": "manifest",
                         "decision": 1, "context": [], "candidates": [], "display_order": []})["options"]
                     for role in ("partner", "picker")},
        "phases": {"smoke_decisions": 4, "pilot_sessions": 4, "pilot_decisions_per_session": 8,
                   "audit_menus": 16, "audit_repeats": ["same", "reverse"]},
        "planned_successful_calls": 104, "attempt_cap": CAP, "dependencies": dependencies(),
        "sources": source_pins(), "prohibited": ["training", "counted study", "automatic extension", "human labels"]}
    write_once(MANIFEST_PATH, manifest)
    return manifest


def check_manifest():
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    if manifest["version"] != VERSION or manifest["sources"] != source_pins():
        raise ValueError("pilot implementation or source pin changed; preserve run and create a new manifest/version")
    if manifest["dependencies"] != dependencies():
        raise ValueError("dependency drift")
    if manifest["forms"] != [list(f) for f in FORMS] or manifest["profiles"] != PROFILES or \
       manifest["partner_prompt"] != PARTNER_PROMPT or manifest["picker_prompt"] != PICKER_PROMPT:
        raise ValueError("protocol drift")
    return manifest


def initialize(journal, mode, manifest):
    payload = {"version": VERSION, "actor": ACTOR if mode == "live" else "synthetic_test", "mode": mode,
               "manifest_sha256": digest(manifest), "planned_calls": 104, "attempt_cap": CAP}
    journal.append("run_identity", "run_identity", payload)
    write_once(journal.directory / "MANIFEST_SNAPSHOT.json", manifest)


def session(journal, caller, encoder, phase, profile, length, *, live=False):
    session_id = f"{phase}:{profile}:01"
    if journal.get("session_complete:" + session_id):
        return journal.get("session_complete:" + session_id)
    if live:
        check_manifest()
    recorder = Recorder(journal)
    journal.append("session_started:" + session_id, "session_started", {
        "session": session_id, "phase": phase, "profile": profile, "expected_decisions": length})
    error = None
    for decision in range(1, length + 1):
        menu_id = f"menu:{session_id}:{decision}"
        if journal.get("emission:" + menu_id):
            continue
        journal.append(f"decision:{session_id}:{decision}", "decision", {
            "session": session_id, "phase": phase, "profile": profile, "decision": decision})
        partner_id = f"partner:{session_id}:{decision}"
        old_turn = journal.get(f"turn:{session_id}:{decision}:partner")
        if not old_turn:
            prefix = context(recorder.turns(session_id))["context"]
            request = partner_body(profile, PROFILES[profile], session_id, phase, decision, length, prefix)
            outcome = caller.call(partner_id, request, "partner")
            if outcome["status"] != "valid":
                error = "terminal partner failure: " + outcome["status"]
                break
            recorder.append_utterance(session_id, decision, "partner", outcome["value"]["text"])
        menu = recorder.prepare_menu(session_id, decision, encoder, phase, profile)
        request_id = "picker:" + menu_id
        outcome = caller.call(request_id, picker_body(menu), "picker", menu["display_order"])
        recorder.record_pick(menu, outcome)
        recorder.emit(menu)
        if phase == "smoke" and outcome["status"] != "valid":
            error = "smoke picker protocol failure: " + outcome["status"]
            break
    completed = sum(e["menu_id"].startswith(f"menu:{session_id}:") for e in journal.of_kind("emission"))
    result = {"session": session_id, "phase": phase, "expected_decisions": length,
              "completed_decisions": completed, "complete": completed == length and error is None, "error": error}
    journal.append("session_complete:" + session_id, "session_complete", result)
    return result


def run(journal, caller, encoder, *, live=False):
    if journal.get("run_complete"):
        return
    smoke = session(journal, caller, encoder, "smoke", "work", 4, live=live)
    if not smoke["complete"]:
        journal.append("smoke_failed", "smoke_failed", smoke)
        return
    for profile in PROFILES:
        session(journal, caller, encoder, "pilot", profile, 8, live=live)
    if live:
        check_manifest()
    selection = journal.get("audit_selection")
    if selection is None:
        menus = [m for m in journal.of_kind("menu") if m["phase"] == "pilot"]
        selected = sorted(menus, key=lambda m: digest([VERSION, "audit-select", m["menu_id"]]))[:16]
        selection = {"menu_ids": [m["menu_id"] for m in selected], "rule": "lowest seeded hash, independent of picks"}
        journal.append("audit_selection", "audit_selection", selection)
    for menu_id in selection["menu_ids"]:
        menu = journal.get(menu_id)
        original = journal.get("request:picker:" + menu_id)["body"]
        for variant in ("same", "reverse"):
            request_id = f"audit:{variant}:{menu_id}"
            request = original if variant == "same" else reversed_body(original)
            outcome = caller.call(request_id, request, "picker", menu["display_order"])
            journal.append(f"audit:{menu_id}:{variant}", "audit", {
                "menu_id": menu_id, "variant": variant, "request_id": request_id,
                "status": outcome["status"],
                "pick_id": outcome["value"]["pick_id"] if outcome["status"] == "valid" else None})
    journal.append("run_complete", "run_complete", {
        "scope": "smoke + four pilot sessions + audit; STOP", "attempts": caller.used(), "utc": utc()})

"""Judge-free analysis over immutable pilot records; no encoder or network import."""
from __future__ import annotations

from collections import Counter, defaultdict
from pathlib import Path

from core import FORMS, Journal, canonical, verify_menu


def fraction(n, d):
    return {"n": n, "denominator": d, "rate": n / d if d else None}


def verify_records(journal):
    recorder_turns = journal.of_kind("utterance")
    turns_by_id = {t["event_id"]: t for t in recorder_turns}
    for menu in journal.of_kind("menu"):
        prefix = [turns_by_id[key] for key in menu["context_event_ids"]]
        verify_menu(menu, prefix)
        actual = [t for t in recorder_turns if t["session"] == menu["session"]
                  and t["turn_index"] <= prefix[-1]["turn_index"]]
        if actual != prefix:
            raise ValueError("menu does not bind the exact actual prefix")
        ids = menu["display_order"]
        pick = journal.get("pick:" + menu["menu_id"])
        if pick and pick["pick_id"] is not None and pick["pick_id"] not in ids:
            raise ValueError("unshown recorded pick")
        emission = journal.get("emission:" + menu["menu_id"])
        if emission:
            choice = next(c for c in menu["candidates"] if c["candidate_id"] == menu["baseline_id"])
            if emission["candidate_id"] != choice["candidate_id"] or emission["text"] != choice["text"]:
                raise ValueError("emission changed to a preferred alternative")
            if turns_by_id[emission["event_id"]]["text"] != emission["text"]:
                raise ValueError("emission/actual speech mismatch")
        request = journal.get("request:picker:" + menu["menu_id"])
        if request:
            import json
            public = json.loads(request["body"]["messages"][1]["content"])
            if public["conversation"] != menu["context"]:
                raise ValueError("picker saw a different prefix")
            if [o["candidate_id"] for o in public["options"]] != ids:
                raise ValueError("picker saw a different order")
            for option in public["options"]:
                original = next(c for c in menu["candidates"] if c["candidate_id"] == option["candidate_id"])
                if option["text"] != original["text"]:
                    raise ValueError("picker text mismatch")
    return {"chain_records": len(journal.rows), "menus_verified": len(journal.of_kind("menu")),
            "actual_utterances": len(recorder_turns), "status": "verified"}


def summarize(journal):
    verification = verify_records(journal)
    menus = [m for m in journal.of_kind("menu") if m["phase"] == "pilot"]
    picks = {p["menu_id"]: p for p in journal.of_kind("pick")}
    emissions = {e["menu_id"]: e for e in journal.of_kind("emission")}
    valid = [m for m in menus if picks.get(m["menu_id"], {}).get("status") in ("picked", "no_pick")]
    picked = [m for m in valid if picks[m["menu_id"]]["status"] == "picked"]
    selected = []
    positions = defaultdict(lambda: {"prepared_exposures": 0, "valid_response_exposures": 0, "picks": 0})
    sizes = defaultdict(lambda: {"menus": 0, "valid_responses": 0, "picks": 0})
    form_picks = Counter({form: 0 for form, _ in FORMS} | {"floor": 0})
    offset_picks = Counter({"0": 0, "1": 0, "2": 0, "none": 0})
    for menu in menus:
        pick = picks.get(menu["menu_id"], {})
        k = len(menu["display_order"])
        is_valid = pick.get("status") in ("picked", "no_pick")
        sizes[k]["menus"] += 1
        sizes[k]["valid_responses"] += int(is_valid)
        sizes[k]["picks"] += int(pick.get("status") == "picked")
        for pos, candidate_id in enumerate(menu["display_order"], 1):
            cell = positions[(k, pos)]
            cell["prepared_exposures"] += 1
            cell["valid_response_exposures"] += int(is_valid)
            cell["picks"] += int(pick.get("status") == "picked" and pick["pick_id"] == candidate_id)
        if pick.get("status") == "picked":
            candidate = next(c for c in menu["candidates"] if c["candidate_id"] == pick["pick_id"])
            selected.append(candidate)
            form_picks[candidate["form"]] += 1
            source = candidate["canonical_source"]
            offset_picks[str(source["source_offset"]) if source else "none"] += 1
    earlier = sum(c["earlier_source_only"] for c in selected)
    baseline_forms = Counter({form: 0 for form, _ in FORMS} | {"floor": 0})
    baseline_offsets = Counter()
    for menu in menus:
        if menu["menu_id"] in emissions:
            candidate = next(c for c in menu["candidates"] if c["candidate_id"] == menu["baseline_id"])
            baseline_forms[candidate["form"]] += 1
            source = candidate["canonical_source"]
            baseline_offsets[str(source["source_offset"]) if source else "none"] += 1
    selection = journal.get("audit_selection") or {"menu_ids": []}
    audits = {row["menu_id"] + "|" + row["variant"]: row for row in journal.of_kind("audit")}
    eligible = [key for key in selection["menu_ids"] if picks.get(key, {}).get("status") == "picked"]
    audit_summary = {}
    for variant in ("same", "reverse"):
        n = 0
        inclusive_n = 0
        inclusive_d = 0
        complete = 0
        transitions = Counter()
        missing = []
        for key in selection["menu_ids"]:
            original = picks.get(key, {})
            audit = audits.get(key + "|" + variant)
            a_valid = audit is not None and audit["status"] == "valid"
            o_valid = original.get("status") in ("picked", "no_pick")
            if key in eligible:
                complete += int(a_valid)
                n += int(a_valid and audit["pick_id"] == original["pick_id"])
                if not a_valid:
                    missing.append(key)
            if o_valid and a_valid:
                inclusive_d += 1
                inclusive_n += int(original["pick_id"] == audit["pick_id"])
                transitions[("pick" if original["pick_id"] else "null") + "->" +
                            ("pick" if audit["pick_id"] else "null")] += 1
        audit_summary[variant] = {"eligible_agreement": fraction(n, len(eligible)),
            "eligible_valid_responses": complete, "eligible_missing": missing,
            "inclusive_valid_agreement": fraction(inclusive_n, inclusive_d),
            "missing_or_invalid_all": sum(1 for key in selection["menu_ids"]
                if not audits.get(key + "|" + variant) or audits[key + "|" + variant]["status"] != "valid"),
            "null_transitions": dict(transitions)}
    gates = {
        "pilot_all_32_completed": len(menus) == 32 and sum(m["menu_id"] in emissions for m in menus) == 32,
        "at_least_16_picks": len(picked) >= 16,
        "at_least_8_earlier_source_only": earlier >= 8,
        "picks_span_two_forms": sum(v > 0 for v in form_picks.values()) >= 2,
        "sixteen_audit_menus": len(selection["menu_ids"]) == 16,
        "eight_eligible_audit_menus": len(eligible) >= 8,
        "complete_eligible_audit": all(audit_summary[v]["eligible_valid_responses"] == len(eligible)
                                       for v in ("same", "reverse")),
        "same_order_agreement_80pct": bool(eligible) and audit_summary["same"]["eligible_agreement"]["rate"] >= .8,
        "reverse_order_agreement_80pct": bool(eligible) and audit_summary["reverse"]["eligible_agreement"]["rate"] >= .8,
        "floor_emissions_at_most_8": baseline_forms["floor"] <= 8,
        "two_nonfloor_forms_four_emissions_each": sum(v >= 4 for k, v in baseline_forms.items() if k != "floor") >= 2,
    }
    result = {"scope": "Feasibility of quoted response supply and Gemma preferences; no learner trained.",
        "actor": journal.get("run_identity")["actor"], "human_evidence": False, "verification": verification,
        "pilot": {"attempted_decisions": sum(d["phase"] == "pilot" for d in journal.of_kind("decision")),
            "menus": len(menus), "completed_decisions": sum(m["menu_id"] in emissions for m in menus),
            "valid_picker_responses": len(valid), "picks": len(picked), "no_picks": len(valid) - len(picked),
            "missing_preferences": len(menus) - len(valid), "earlier_source_only_picks": earlier,
            "selected_forms": dict(form_picks), "selected_canonical_offsets": dict(offset_picks),
            "multi_occurrence_picks": sum(len(c["sources"]) > 1 for c in selected),
            "baseline_forms": dict(baseline_forms), "baseline_offsets": dict(baseline_offsets)},
        "audit": {"selected_menu_ids": selection["menu_ids"], "eligible_original_picks": len(eligible), **audit_summary},
        "positions": [{"menu_size": k, "position": pos, **cell,
                       "pick_rate_on_valid_responses": cell["picks"] / cell["valid_response_exposures"]
                       if cell["valid_response_exposures"] else None}
                      for (k, pos), cell in sorted(positions.items())],
        "menu_sizes": [{"menu_size": k, **value} for k, value in sorted(sizes.items())],
        "sessions": journal.of_kind("session_complete"),
        "requests": {"attempts": len(journal.of_kind("attempt")),
                     "logical_requests": len(journal.of_kind("request")),
                     "results": dict(Counter(r["status"] for r in journal.of_kind("request_complete"))),
                     "uncertain_attempts": sum(r["kind"] == "uncertain" for r in journal.of_kind("call_result")),
                     "suspensions": journal.of_kind("suspension")},
        "screening": gates, "all_screening_met": all(gates.values()),
        "decision": "REVIEW_CHECKPOINT_ONLY" if all(gates.values()) else "FEASIBILITY_SCREEN_NOT_MET",
        "run_complete": journal.get("run_complete") is not None,
        "encoder_checks": journal.of_kind("encoder_check")}
    return result


def markdown(result, journal):
    p = result["pilot"]
    label = "Gemma preferences, not human judgments" if result["actor"] == "sim_gemma" else "SYNTHETIC TEST ONLY; no Gemma or human evidence"
    lines = ["# Mercy conversation-supply pilot: read-out", "",
        "**" + label + ". No learner was trained.**", "",
        f"Decision: **{result['decision']}**. Stop at this read-out; there is no automatic counted study.", "",
        "The options quote partner utterances in four fixed forms. This measures supply, picker stability, "
        "and faithful records; it does not measure correction recognition, meaning recovery, lesson "
        "application, or learned conversational continuity.", "",
        "## Pilot observations", "", "| Measure | Observed |", "|---|---:|"]
    for label, value in [("Attempted pilot decisions", p["attempted_decisions"]), ("Prepared menus", p["menus"]),
        ("Completed decisions", p["completed_decisions"]), ("Explicit original picks", p["picks"]),
        ("Valid no-picks", p["no_picks"]), ("Missing preferences", p["missing_preferences"]),
        ("Earlier-source-only picks", p["earlier_source_only_picks"]),
        ("Total provider attempts, including smoke and repeats", result["requests"]["attempts"])]:
        lines.append(f"| {label} | {value} |")
    lines += ["", "## Screening criteria", "", "| Criterion | Met |", "|---|---|"]
    lines += [f"| {name} | {'yes' if value else 'no'} |" for name, value in result["screening"].items()]
    lines += ["", "## Picker repeat audit", "", f"Eligible original non-null picks: {result['audit']['eligible_original_picks']}.", "",
        "| Order | Original-ID agreement | Eligible valid repeats | Inclusive valid agreement, nulls included |",
        "|---|---|---:|---|"]
    for variant in ("same", "reverse"):
        row = result["audit"][variant]
        a, b = row["eligible_agreement"], row["inclusive_valid_agreement"]
        lines.append(f"| {variant} | {a['n']}/{a['denominator']} | {row['eligible_valid_responses']} | {b['n']}/{b['denominator']} |")
    lines += ["", "Reversed choices are matched by candidate ID, not position. Repeats never replace original labels.",
        "", "## Forms and source offsets", "", "| Form | Picked | Actually emitted by baseline |", "|---|---:|---:|"]
    for form in p["selected_forms"]:
        lines.append(f"| {form} | {p['selected_forms'][form]} | {p['baseline_forms'][form]} |")
    lines += ["", "Selected canonical source offsets: `" + canonical(p["selected_canonical_offsets"]) + "`.",
        "Earlier-source-only excludes candidates whose identical quote also occurs in the current turn.",
        "", "## Original-menu position counts", "",
        "| Menu size | Position | Valid-response exposures | Picks | Pick/exposure |", "|---:|---:|---:|---:|---:|"]
    for row in result["positions"]:
        rate = row["pick_rate_on_valid_responses"]
        lines.append(f"| {row['menu_size']} | {row['position']} | {row['valid_response_exposures']} | {row['picks']} | {rate:.3f} |"
                     if rate is not None else f"| {row['menu_size']} | {row['position']} | 0 | 0 | unavailable |")
    lines += ["", "These are descriptive exposure counts, not an independent position-effect estimate.",
        "", "## Operational accounting", "", "```json", canonical(result["requests"]), "```", "",
        "Detailed session completion and encoder checks are in READOUT.json. Raw requests, responses, "
        "prefixes, source occurrences, and attempts remain in the hash-chained records directory.",
        "", "## Representative exchanges", "",
        "Selection rule: first two and final completed decisions of each pilot session, in session order. "
        "All actual utterances are also in TRANSCRIPTS.md."]
    turns = journal.of_kind("utterance")
    pilot_sessions = [s for s in journal.of_kind("session_started") if s["phase"] == "pilot"]
    for session in pilot_sessions:
        actual = [t for t in turns if t["session"] == session["session"]]
        indices = sorted({t["decision"] for t in actual if t["speaker"] == "mercy"})
        selected_indices = set(indices[:2] + indices[-1:])
        lines += ["", "### " + session["session"], ""]
        for t in actual:
            if t["decision"] in selected_indices:
                lines.append(f"- **{t['speaker']} ({t['decision']}):** {t['text'].replace(chr(10), ' ')}")
    lines += ["", "## Interpretation and next decision", "",
        "A passed screen would establish only that this setup deserves review for further learning work. "
        "A failed or thin screen identifies supply, baseline, reliability, or observation limitations; "
        "it does not establish that conversational history or language learning is impossible. "
        "No new calls, models, or counted study follow automatically.", ""]
    return "\n".join(lines)


def export_reports(directory):
    directory = Path(directory)
    journal = Journal(directory)
    if not journal.get("run_identity"):
        raise ValueError("not a pilot run")
    result = summarize(journal)
    # These are derived views, not mutable authorities; raw records never change.
    (directory / "READOUT.json").write_text(canonical(result) + "\n", encoding="utf-8")
    (directory / "READOUT.md").write_text(markdown(result, journal), encoding="utf-8")
    lines = ["# Actual transcripts", "", "Actor: " + journal.get("run_identity")["actor"] + ". Baseline responses, never preferred alternatives."]
    for session in journal.of_kind("session_started"):
        lines += ["", "## " + session["session"], ""]
        for turn in journal.of_kind("utterance"):
            if turn["session"] == session["session"]:
                lines.append(f"- **{turn['speaker']} ({turn['decision']}):** {turn['text'].replace(chr(10), ' ')}")
    (directory / "TRANSCRIPTS.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return result

"""Query pre-annotated event records for times and places."""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
from pathlib import Path


ROLES = {"when", "where"}
PLAN_STANCES = {"planned", "expected"}
ROLE_NOUNS = {"when": "time", "where": "place"}
FIXTURES = Path(__file__).with_name("EVENT_RECORD_FIXTURES_20261118.json")


def ordered_unique(items):
    return list(dict.fromkeys(items))


def sentence(text):
    text = text.strip()
    return text[:1].upper() + text[1:] + ("" if text.endswith((".", "!", "?")) else ".")


def quote(source):
    attribution = {"PARTNER": "You", "SELF": "I"}.get(source["by"], source["by"])
    return f'{attribution} said, “{source["text"]}”'


def output(kind, text, sources=(), event_ids=()):
    return {
        "kind": kind, "text": text, "source_ids": ordered_unique(sources),
        "matched_events": ordered_unique(event_ids),
    }


def with_reports(kind, matched, reports, sources, *, before="", after=""):
    ids = ordered_unique(report["source"] for report in reports)
    text = " ".join(item for item in (before, *(quote(sources[id_]) for id_ in ids), after) if item)
    return output(kind, text, ids, matched)


def available_reports(event):
    """An explicit correction affects only the named fields of its target report."""
    revised = defaultdict(set)
    for report in event["reports"]:
        change = report.get("revises")
        if change:
            revised[change["report"]].update(change["fields"])
    return [
        {
            **report,
            "fields": {name: value for name, value in report["fields"].items() if name not in revised[report["id"]]},
        }
        for report in event["reports"]
    ]


def available_details(reports, role):
    details = [(report, report["fields"][role]) for report in reports if role in report["fields"]]
    literal = [(report, detail) for report, detail in details if "key" in detail]
    return literal or details


def value_key(detail):
    if "key" in detail:
        return ("literal", detail["key"])
    return (detail["relation"], detail["anchor"], detail.get("offset", ""))


def render_detail(detail, events):
    if "key" in detail:
        return detail["text"], ()
    anchor = events[detail["anchor"]]
    text = " ".join(
        chunk for chunk in (detail.get("offset"), detail["relation"], anchor["label"]) if chunk
    )
    first_assertion = next((report for report in anchor["reports"] if report["stance"] == "occurred"),
                           anchor["reports"][0])
    return text, (first_assertion["source"],)


def ambiguous(matches, reports_by_event, role, basis):
    labels = []
    for event in matches:
        label = event.get("episode", event["label"])
        reports = reports_by_event[event["id"]]
        admissible = [report for report in reports if fits_basis(report, basis)]
        notes = available_details(admissible, role)
        literal = {detail["key"]: detail["text"] for _, detail in notes if "key" in detail}
        if event.get("episode") and len(literal) == 1:
            labels.append(sentence(f"the {label} was {next(iter(literal.values()))}"))
        else:
            labels.append(sentence(f"One account refers to “{label}”"))
    return output(
        "disambiguation", " ".join([*labels, "Which one do you mean?"]),
        (report["source"] for event in matches for report in reports_by_event[event["id"]]),
        (event["id"] for event in matches),
    )


def fits_basis(report, basis):
    return report["stance"] == "occurred" if basis == "actual" else report["stance"] in PLAN_STANCES


def respond(source_rows, event_rows, query, *, use_status=True):
    """Inputs include the annotated question fields and no target event ID."""
    role, basis, selector = query["role"], query["basis"], query["selector"]
    if role not in ROLES or basis not in {"actual", "plan"}:
        raise ValueError("Expected an actual or plan question about a time or place.")
    sources = {row["event_id"]: row for row in source_rows}
    events = {
        row["id"]: row if use_status else {
            **row, "reports": [{**report, "stance": "occurred"} for report in row["reports"]],
        }
        for row in event_rows
    }
    matches = [
        event for event in events.values()
        if event["predicate"] == selector["predicate"]
        and all(event["participants"].get(participant) == name
                for participant, name in selector["participants"].items())
        and ("episode" not in selector or selector["episode"] == event.get("episode"))
    ]
    if not matches:
        return output("clarification", "Which account describes that event?")
    reports_by_event = {event["id"]: available_reports(event) for event in matches}
    if len(matches) > 1:
        return ambiguous(matches, reports_by_event, role, basis)

    event_id = matches[0]["id"]
    reports = reports_by_event[event_id]
    matching = [report for report in reports if fits_basis(report, basis)]
    denial = [report for report in reports if report["stance"] == "denied"]
    if basis == "actual" and matching and denial:
        return with_reports("conflict", [event_id], matching + denial, sources,
                            before="The accounts disagree on whether it happened.")

    details = available_details(matching, role)
    if len({value_key(detail) for _, detail in details}) > 1:
        return with_reports("conflict", [event_id], [report for report, _ in details], sources,
                            before=f"The accounts give different {ROLE_NOUNS[role]}s.")
    if details:
        detail = details[0][1]
        text, anchor_sources = render_detail(detail, events)
        evidence = [report["source"] for report, _ in details]
        return output("answer", sentence(text), [*evidence, *anchor_sources], [event_id])

    kind = ROLE_NOUNS[role]
    other_role = "where" if role == "when" else "when"
    other_details = available_details(matching, other_role)
    if other_details and len({value_key(detail) for _, detail in other_details}) == 1:
        text, anchor_sources = render_detail(other_details[0][1], events)
        evidence = [report["source"] for report, _ in other_details]
        return output("grounded_follow_up",
                      f"The account puts it {text.rstrip('.')}. Was a {kind} also recorded?",
                      [*evidence, *anchor_sources], [event_id])

    qualified = [report for report in reports if not fits_basis(report, basis) and role in report["fields"]]
    if basis == "actual" and not qualified:
        qualified = [report for report in reports if report["stance"] in {*PLAN_STANCES, "canceled", "denied", "conditional", "possible"}]
    if qualified:
        if basis == "plan":
            follow_up = f"Was a planned {kind} recorded as well?"
        elif matching:
            follow_up = f"Was a {kind} for the actual event recorded?"
        elif any(report["stance"] == "canceled" for report in qualified):
            follow_up = "Was it rescheduled?"
        else:
            follow_up = "Did it happen?"
        return with_reports("qualified", [event_id], qualified, sources, after=follow_up)
    return with_reports("grounded_follow_up", [event_id], matching, sources,
                        after=f"Was a {kind} for that event recorded?")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture", type=Path, default=FIXTURES)
    parser.add_argument("--scenario", required=True)
    parser.add_argument("--question", type=int, default=1, help="One-based question index in the scenario")
    args = parser.parse_args()
    dialogues = json.loads(args.fixture.read_text(encoding="utf-8"))
    item = next((row for row in dialogues if row["id"] == args.scenario), None)
    if item is None or not 1 <= args.question <= len(item["questions"]):
        parser.error("Scenario or question index is outside the fixture.")
    query = {key: value for key, value in item["questions"][args.question - 1].items() if key != "want"}
    print(json.dumps(respond(item["sources"], item["events"], query), indent=2))


if __name__ == "__main__":
    main()

"""Authored examples and gold actions for the isolated offline comparison."""

from conversation import details


# Each row gives two plausible interpretations of the same surface form.
# Training and development use separate wording pools and event names.
LANGUAGE = {
    "yes": (
        "Yes|Sure|Go ahead|I agree|Approved|Please do|Yeah|Okay|That works|I approve|Confirmed|All right|Absolutely|"
        "Sounds good|Yep|Do it|That's fine|Works for me|Fine|I'm good with that|Let's do that|Yup|Okay, please|Perfect",
        "I agree, thanks|Yeah, please|Sounds good, thanks|Do it, please|Go ahead, thanks|That's all right",
    ),
    "no": (
        "No|Nope|Nah|Leave it|Keep it|Don't|Do not|Scratch that|Stay with it|I decline|Hold off|I'd keep it|"
        "Please leave it|Please keep it|Cancel that|Let's keep it|Let's leave it|No, thanks|I don't want that|Negative|"
        "Forget that|I would leave it|Not this time|I disagree",
        "No, please|Nope, thanks|I decline, thanks|Please don't|Hold off, please|Nah, thanks",
    ),
    "date": (
        "Monday|On Tuesday|It's Wednesday|Actually, Thursday|Instead Friday|Yes, but make it Saturday|Sunday|On Monday|"
        "Today|It's Tuesday|Tomorrow|Around Wednesday|Try this Thursday|Yesterday|On Sunday|Make it Friday|"
        "On March 14|Yes, but Friday|Go with Saturday|On July 3|It's next Tuesday|How about Sunday|Could we do Monday|"
        "Switch to Thursday",
        "Make it next Friday|On April 8|Around Saturday|Yes, but make it this Sunday|It's Wednesday, please|On Thursday",
    ),
    "clock": (
        "4 p.m.|At 8 p.m.|Noon|At midnight|It's 7 p.m.|On 12:30|Around 5:45|At 2 a.m.|It's 8:15|At 19:45|"
        "Make it 10 p.m.|At 9:05 a.m.|9 a.m.|At 3 p.m.|18:30|It is at 6:10|Around 11 p.m.|At 2:45 p.m.|"
        "Yes, but make it 8 a.m.|Try 12:15|Instead 5 p.m.|At 6:45 a.m.|It's noon|At 5:35",
        "At 10:55|Around 14:20|It's 11:40|Yes, but make it 6:15|At 8:50 a.m.|At 16:30",
    ),
    "place": (
        "At the terminal|In Room 4|Inside the pavilion|Outside the station|Near the garden|It's at the lobby|"
        "At the warehouse|In the library|The garage|In the courtyard|At the west entrance|In room 11|The depot|"
        "At the fountain|Near the gym|Inside the studio|In the kitchen|At the chapel|The old school|At the market|"
        "Yes, but make it in the orange room|In the testing hall|At the harbor|At the bus stop",
        "At the dock|In Studio 3|The loading bay|Inside the white tent|At the wharf|In the old gym",
    ),
}

ROLES = {"date": "date", "clock": "clock", "place": "place"}
ASK = {"date": "What day", "clock": "What time", "place": "Where"}


def training_rows(split):
    training = split == "train"
    events = ("lantern rehearsal", "boat meeting", "printmaking demo") if training else (
        "chess workshop", "opera briefing", "cedar visit")
    rows = []
    for family, pools in LANGUAGE.items():
        for index, phrase in enumerate(pools[0 if training else 1].split("|")):
            event = events[index % len(events)]
            named = family in {"yes", "no"} and index % 6 == 2
            text = f"{phrase} for the {event}." if named else phrase + "."
            roles = sorted(details({"event_id": "cue", "text": text}, allow_to=True, bare_place=True))
            if family in ROLES:
                field = ROLES[family]
                other = next(role for role in tuple(ROLES)[index % 3:] + tuple(ROLES) if role != field)
                cases = [("fill", field, "supply"),
                         ("fill", other, "counter") if index % 2 else ("confirm", field, "counter")]
            else:
                field = tuple(ROLES)[index % 3]
                cases = [("confirm", field, "accept" if family == "yes" else "reject"),
                         ("fill", field, "acknowledge")]
            for kind, role, label in cases:
                previous_act = "proposal" if kind == "confirm" else ("schedule" if index % 4 == 1 else "grounded_follow_up")
                rows.append({"text": text, "template": f"{split}-{family}-{index}", "event": event, "roles": roles,
                             "previous_act": previous_act, "kind": kind, "role": role,
                             "event_match": "named" if named else "inherited", "label": label})
    assert len(rows) == (240 if training else 60)
    return rows


def side(history, active, kind, *, label=None, changed=None, need=(), proposal=None, pending=None):
    return {"history": history, "active": active, "kind": kind, "label": label,
            "changed": changed or {}, "need": list(need), "proposal": proposal, "pending": pending}


def paired_tests():
    pairs = []

    def add(family, text, first, second):
        pairs.append({"id": f"chat-{len(pairs) + 1:02d}", "family": family, "text": text, "sides": [first, second]})

    for name, text in zip(
        ("safety drill", "quilt class", "windsurfing lesson", "meteorology briefing", "costume fitting rehearsal", "film meetup"),
        ("Yes, please.", "Yup, thanks.", "Works for me, thanks.", "I approve, please.", "Let's do that, please.", "That works, thanks."),
    ):
        start = f"The {name} is set for Tuesday in the hangar."
        add("affirmation", text,
            side([start, f"Could we move the {name} to Friday?"], [name, "confirm", "date"], "update",
                 label="accept", changed={f"{name}.date": "Friday"}, need=(name, "Friday")),
            side([start, f"What time is the {name}?"], [name, "fill", "clock"], "grounded_follow_up",
                 label="acknowledge", need=(name, "start time"), pending=[name, "fill", "clock"]))

    for name, text in zip(
        ("maritime demo", "potluck dinner", "heritage tour", "paper folding class", "campus inspection", "parade practice"),
        ("Nope, please.", "Stay with it, thanks.", "Scratch that, please.", "I'd keep it, thanks.", "No, thank you.", "Let's keep it, please."),
    ):
        start = f"The {name} is set for Wednesday at the kiosk."
        add("rejection", text,
            side([start, f"Can we move the {name} to Monday?"], [name, "confirm", "date"], "proposal_rejected",
                 label="reject", need=(name, "current day")),
            side([start, f"What time is the {name}?"], [name, "fill", "clock"], "grounded_follow_up",
                 label="acknowledge", need=(name, "start time"), pending=[name, "fill", "clock"]))

    for name, field, other, old, text, value in (
        ("robotics workshop", "clock", "place", "8 p.m.", "At 6:20 p.m.", "6:20 p.m."),
        ("glider demo", "clock", "place", "9 a.m.", "It's 7:05 a.m.", "7:05 a.m."),
        ("grant review meeting", "date", "place", "Tuesday", "On April 22.", "April 22"),
        ("fire safety test", "date", "clock", "Tuesday", "On December 5.", "December 5"),
        ("orchard visit", "place", "clock", "at the orchard shed", "In the glasshouse.", "In the glasshouse"),
        ("knitting lesson", "place", "clock", "in the side annex", "At the tool rack.", "At the tool rack"),
    ):
        body = {"date": "Tuesday", "clock": "at 8 p.m.", "place": "in the side annex"}
        body[field] = "at " + old if field == "clock" else old

        def history(excluded):
            literal = " ".join(value for role, value in body.items() if role != excluded)
            return [f"The {name} is set for {literal}.", f"{ASK[excluded]} is the {name}?"]

        add("literal", text,
            side(history(field), [name, "fill", field], "update", label="supply",
                 changed={f"{name}.{field}": value}, need=(name, value)),
            side(history(other), [name, "fill", other], "proposal", label="counter",
                 need=(name, old, value), proposal=[name, field, value]))

    for name, text, day in (
        ("pottery kiln workshop", "Yes, but make it next Monday.", "next Monday"),
        ("birch trail tour", "Fine, but make it this Thursday.", "this Thursday"),
        ("diorama class", "Okay, but go with October 9.", "October 9"),
    ):
        add("counterproposal", text,
            side([f"The {name} is set for Tuesday at noon in a side room.", f"How about moving the {name} to Friday?"],
                 [name, "confirm", "date"], "proposal", label="counter", need=(name, day), proposal=[name, "date", day]),
            side([f"The {name} is set for noon in a side room.", f"What day is the {name}?"],
                 [name, "fill", "date"], "update", label="supply", changed={f"{name}.date": day}, need=(name, day)))

    for name, other, text in (
        ("bridge maintenance visit", "piano recital practice", "Sure, thanks."),
        ("gallery opening rehearsal", "riverside cleanup meeting", "Go ahead, please."),
        ("pressure chamber test", "sunset cruise tour", "All right, please."),
    ):
        start = [f"The {name} is set for Tuesday at noon in the plane hangar.",
                 f"The {other} is set for Sunday at noon in the assembly room.", f"How about moving the {name} to Friday?",
                 f"Where is the {other}?"]
        add("interruption", text,
            side([*start, f"Back to the proposed change for the {name}."], [name, "confirm", "date"],
                 "update", label="accept", changed={f"{name}.date": "Friday"}, need=(name, "Friday")),
            side(start, None, "remark", need=(other, "plan")))
    assert len(pairs) == 24
    return pairs

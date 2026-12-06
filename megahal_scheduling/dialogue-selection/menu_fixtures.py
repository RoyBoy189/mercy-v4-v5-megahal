"""Frozen reply menus for measuring answer coverage and ranking separately."""

from random import Random


DIRECT = (
    ("Where did the field team store the sample kits?", "In the freezer by the freight elevator.", "The field team needed a place for the sample kits.", "The field team stored the sample kits.", "Which freezer are you asking about?"),
    ("Who signed the final release?", "Mina signed it after the audit.", "The final release was ready for a signature.", "Someone in the audit team signed the final release.", "Are you asking who signed the final release?"),
    ("At what time did the backup start?", "It began at 2:15 a.m.", "The backup started overnight.", "The start time of the backup was recorded.", "When did the backup start?"),
    ("Which entrance is wheelchair accessible?", "Use the east doors by the ramp.", "The wheelchair-accessible entrance is marked.", "The building has more than one entrance.", "Which entrance can a wheelchair use?"),
    ("Which committee reviews travel exceptions?", "The finance panel handles them.", "Travel exceptions need a committee review.", "The committee reviews exceptions to travel rules.", "Could you specify which exception you're asking about?"),
    ("What did Tariq bring to the rehearsal?", "He brought a spare microphone.", "Tariq brought something useful to the rehearsal.", "A spare microphone came up during rehearsal.", "Are you asking about Tariq's supplies?"),
    ("On what day did the shipment arrive?", "It reached the dock on Wednesday.", "The shipment arrived at the dock.", "The shipment's arrival date was recorded.", "Which shipment was delivered?"),
    ("What room is the recording in?", "Studio Seven.", "The recording is in one of the studios.", "The room for the recording was reserved.", "Are you asking about the recording room?"),
    ("Who is covering the front desk this afternoon?", "Jules will be at the desk from noon.", "The afternoon front desk shift is covered.", "Someone has to cover the front desk this afternoon.", "Could you tell me which shift?"),
    ("What size bolt fits the bracket?", "Use an M8 bolt.", "The bracket takes a specific bolt size.", "Please check how the bracket and bolt fit.", "Is this about the size of the bracket?"),
    ("Where is the missing cart now?", "The cart is in the north stairwell.", "The missing cart has been located.", "The cart was moved out of the hallway.", "Which cart are you looking for?"),
    ("What were the finalists asked to submit?", "Each had to send a two-page budget.", "The finalists were given submission instructions.", "The finalists had to submit their material.", "Was the request sent to all finalists?"),
)

EXPLANATION = (
    ("Why does the mirror fog after a hot shower?", "Water vapor condenses into droplets when it touches the cooler glass.", "A hot shower makes bathroom mirrors foggy.", "The fog forms on the bathroom mirror after the shower.", "Why does hot shower water fog the mirror?"),
    ("How does a clicker help train a dog?", "The click marks the instant the dog does the desired behavior and predicts a reward.", "A clicker is useful when training dogs.", "Clicker training lets a trainer use a click.", "How can a clicker be useful in dog training?"),
    ("Why does frost form on the grass but not the pavement?", "Grass can cool below freezing overnight while pavement releases the heat it stored during the day.", "Frost may collect on grass even when the pavement is clear.", "Grass and pavement have different surface conditions.", "Why is there frost on the lawn?"),
    ("How does a check digit catch a typo?", "A rule recomputes the digit from the other characters, and a typo often breaks that rule.", "Check digits make it easier to catch typing errors.", "The check digit is part of the number you type.", "How do check digits detect mistakes?"),
    ("Why do gears trade speed for force?", "A larger driven gear turns fewer times per input turn and produces more torque for the same power.", "Gear ratios control the trade between speed and force.", "Gears transmit movement between rotating parts.", "Why is speed related to force when using gears?"),
    ("How does a rain garden reduce runoff?", "Its shallow basin holds stormwater long enough for it to soak into the soil.", "Rain gardens are installed to reduce stormwater runoff.", "Stormwater can pass through a rain garden.", "How do rain gardens reduce stormwater runoff?"),
    ("Why does bread go stale even inside a sealed bag?", "The starch chains in baked bread gradually reorganize and firm up the crumb.", "Bread can go stale in a sealed bag.", "A sealed bag can slow how fast the bread dries.", "Why does sealed bread still go stale?"),
    ("How does a bicycle dynamo make electricity?", "The wheel turns a magnet near a coil, changing the magnetic field and inducing a current.", "A bicycle dynamo can supply electricity for a light.", "A dynamo spins when the bicycle is moving.", "How can a bicycle dynamo generate power?"),
    ("Why do lighter-colored roofs stay cooler in sunshine?", "They reflect more incoming sunlight, so they absorb less energy as heat.", "Light-colored roofs are often cooler in sunshine.", "Roof color can affect temperature on a clear day.", "Why does sunshine affect light and dark roofs differently?"),
    ("How does a siphon keep moving water uphill over the rim?", "Gravity pulls the longer descending column toward the lower outlet, and the continuous liquid column draws more water over the rim.", "A siphon moves water up and over a rim.", "The outlet on a working siphon is below the reservoir.", "How does water go uphill in a siphon?"),
    ("Why can a metal handrail feel colder than wood in the same room?", "Metal conducts heat out of your hand faster, which increases the sensation of cold.", "Metal often feels colder than wood.", "Both handrails can be at the same room temperature.", "Why does metal feel colder at the same temperature?"),
    ("How does a one-way valve stop water from flowing backward?", "Reverse pressure presses the flap against its seat, sealing the passage.", "A one-way valve prevents backflow.", "Water passes through the valve in one direction.", "How can a valve stop reverse flow?"),
)


def build(pairs):
    rng = Random(20261118)
    rows = []

    def add(family, question, choices, has_answer=True, **trace):
        ordered = [{"id": str(index + 1), "text": text} for index, text in enumerate(choices) if index or has_answer]
        rng.shuffle(ordered)
        rows.append({"id": f"menu-{len(rows) + 1:02d}", "family": family, "question": question,
                     "menu": ordered, "acceptable": ["1"] if has_answer else [], **trace})

    for family, items in (("direct", DIRECT), ("explanation", EXPLANATION)):
        for index, (question, *choices) in enumerate(items):
            add(family, question, choices, index not in (5, 11))

    selections = ([(index, 1) for index in range(6)] + [(index, 0) for index in (7, 8, 10)]
                  + [(index, 1) for index in (12, 13, 16)])
    for index, (pair_index, side_index) in enumerate(selections):
        pair = pairs[pair_index]
        reference = pair["sides"][side_index]
        event = reference["active"][0]
        if reference["kind"] == "grounded_follow_up":
            choices = (f"What start time should I record for {event}?", f"I've got the time for {event}.",
                       "Yes, that sounds right.", f"Did something change for {event}?")
        elif reference["kind"] == "proposal_rejected":
            choices = (f"I'll keep {event} on Wednesday.", f"Should I move {event} to Monday?",
                       f"Okay, I've moved {event} to Monday.", "Could you tell me more?")
        else:
            _, field, value = reference["proposal"]
            label = "start time" if field == "clock" else "venue"
            choices = (f"Should I change {event}'s {label} to {value.rstrip('.')}?",
                       f"I've changed {event}'s {label}.", f"Is that about {event}?",
                       f"What should I record for {event}?")
        add("follow_up", pair["text"], choices, index not in (2, 8), context_pair=pair["id"], side=side_index)
    assert len(rows) == 36
    return rows

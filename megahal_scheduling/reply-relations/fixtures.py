"""Hand-authored matched conversations. Each case has one shared reply menu."""

from random import Random


# Final user turn, two possible topics, two useful replies, and a plausible weak reply.
TRAIN_NEAR = [
    ("Any way around that?", "The shuttle leaves before sunrise.", "The overflow lot charges for each entry.", "Could you take the later shuttle?", "Would a flat-rate parking garage help?", "Transportation arrangements can be difficult."),
    ("Can you help me change it?", "Your swim class uses a shared lane.", "Your swim class meets on Monday.", "Would you like a private lane instead?", "Which day should I look for?", "Your swim class has a few details to sort out."),
    ("I need a different one.", "The rental bike has no rack for luggage.", "The rental bike is fitted for a tall rider.", "Shall I look for a bike with a luggage rack?", "What rider height should I fit the bike for?", "We can try to find a different rental bike."),
    ("Could we look at alternatives?", "The ferry departs after the last tram gets in.", "The ticket includes an overnight cabin.", "Would a morning sailing work?", "Would you prefer a seat-only ticket?", "There are alternatives to this ferry ticket."),
    ("That's a problem for me.", "The rehearsal hall has no piano.", "The rehearsal hall has a two-hour minimum booking.", "Should I look for a hall with an instrument?", "Would you prefer a room you can book for an hour?", "The rehearsal hall has some limitations."),
    ("I'd prefer something else.", "The course is taught entirely in French.", "The course requires three hours of homework per night.", "Which teaching language would you prefer?", "Should I find a course with a lighter workload?", "You'd prefer a different course."),
]

TEST_NEAR = [
    ("That won't work.", "The proposed appointment starts at 8 a.m.", "The proposed room can only be reached by stairs.", "What appointment time would work for you?", "Would a step-free room solve this?", "It sounds like the proposed appointment won't work."),
    ("Could we get around this?", "The campsite's water tap is out of service.", "The campsite gates shut at six.", "Should I look for a campsite with drinking water?", "What arrival time does the campsite need to allow?", "There are a couple of issues with the campsite."),
    ("Could you suggest a better fit?", "The borrowed projector requires a separate adapter.", "The borrowed projector is too dim for a room with daylight.", "Should I look for one that connects directly to your laptop?", "Would a brighter projector suit the room?", "A better fit would make the projector easier to use."),
    ("I can't go with that version.", "The printing quote is for single-sided pages.", "The printing quote uses a glossy finish.", "Should I ask for double-sided printing?", "Would you prefer matte paper?", "The printing quote can be revised."),
    ("I'd have to rule that out.", "The studio listing has no overnight storage.", "The studio listing only allows evening bookings.", "Should I look for a studio where your equipment can stay overnight?", "Would a studio with daytime hours work better?", "There are limitations in that studio listing."),
    ("I'd need that adjusted first.", "The catering proposal has no vegetarian main course.", "The catering proposal has a minimum order of forty meals.", "Should I ask for a vegetarian main course?", "How many meals do you actually need to order?", "I can ask the caterer about adjustments."),
]

# Final user turn, then (prior statement, focus turn, useful reply) for each side,
# then a menu distractor. The final acknowledgment is shared across both histories.
TRAIN_RETURN = [
    ("Can we fix that part?", ("Sofia's delivery is penciled in for the afternoon.", "Going back to Sofia's delivery time.", "What delivery time would suit Sofia?"), ("Sofia's order will arrive in three boxes.", "Back to the packaging for Sofia's order.", "Should I ask for one consolidated box?"), "We can revisit Sofia's arrangements."),
    ("Can we change it?", ("The workshop ticket is nonrefundable.", "About the refund policy on that workshop.", "Would a refundable ticket solve it?"), ("The workshop venue is a long walk from the station.", "I want to revisit the venue's distance from the station.", "Would a venue closer to the station suit you?"), "We can work through the workshop details."),
    ("What else could we do?", ("The screen is fixed to the wall in the main room.", "Let's go back to the screen setup.", "Would a portable screen help?"), ("The audio desk only accepts wired inputs.", "Let's pick up the audio connection issue.", "Would a setup that accepts wireless input help?"), "There are a few ways to change the room setup."),
    ("What would the alternative be?", ("The study group has been meeting during lunch.", "I'm asking about the study group's time again.", "Would meeting after class be better?"), ("The study group uses the library's quiet floor.", "I'm asking again about the meeting location.", "Could the group use a discussion room instead?"), "We can look at other arrangements for the group."),
    ("I'd like to avoid that.", ("The appointment generates a paper bill by post.", "Could we return to how the bill is sent?", "Would you like to ask for paperless billing?"), ("The appointment requires a second visit to collect the receipt.", "My concern is going back to collect the receipt.", "Should we ask if the receipt can be sent to you?"), "The appointment paperwork can be inconvenient."),
    ("Can we use a different approach?", ("The booth signs are laminated permanently.", "I'm returning to how the signs are made.", "Should we look for signs with replaceable inserts?"), ("The booth signs currently use small print.", "I'm returning to the lettering size.", "Would you like larger lettering on the signs?"), "Let's review the booth signs."),
]

TEST_RETURN = [
    ("Would there be another way?", ("The archive sends scans only as zipped attachments.", "I'm back to how the scans get delivered.", "Would a download link work better for the scans?"), ("The archive scans bound volumes one week per request.", "I'm still concerned about how long the scanning takes.", "Should I ask whether rush scanning is available?"), "The archive has different procedures for scan requests."),
    ("Can we get something different in place?", ("The exhibit guide is available only as recorded audio.", "Let's return to the guide format.", "Would a written guide work for the exhibit?"), ("The exhibit guide is narrated only in Italian.", "Can we pick up the guide's language problem?", "What language would you like the narration in?"), "We can revisit the exhibit guide."),
    ("What would you propose instead?", ("The machine's default label is printed on paper.", "I meant the material the label is made from.", "Would a washable plastic label suit the machine?"), ("The machine labels are printed in batches of fifty.", "I was talking about how many labels we have to print.", "Should we look for a way to print individual labels?"), "We have a few options for the machine labels."),
    ("Is there a simpler choice?", ("The courier requires a signature in person.", "I'm thinking about actually receiving the parcel.", "Would pickup at a locker work instead of signing in person?"), ("The courier quotes a separate fuel surcharge.", "I'm thinking about the extra charge on the quote.", "Should I look for a courier with an all-in price?"), "The courier quote can be simplified."),
    ("How could we improve it?", ("The linen order is limited to one set per guest.", "Let's go back to how many sets we get.", "Would you like me to ask for spare linens?"), ("The linen order requires collection at the office.", "Let's return to the pickup arrangement.", "Could we request delivery to the rooms?"), "We can improve the linen order."),
    ("What other possibility do we have?", ("The prototype only uploads readings over Wi-Fi.", "Back to the network connection for readings.", "Would offline logging be useful for the prototype?"), ("The prototype logs a reading only once per hour.", "Back to how often it takes a reading.", "Would shorter intervals between readings help?"), "There are other ways to use the prototype."),
]

TRAIN_EXPLAIN = [
    ("How does that come about?", "A glass of iced water gets wet on the outside.", "A warm drink in an uncovered cup gradually cools.", "Moisture from the surrounding air condenses on the cold glass.", "The drink transfers heat to the cooler air and surroundings.", "Both effects can be observed when serving drinks."),
    ("What's behind that effect?", "The laundry dries faster on a windy line.", "The dark cloth feels warmer in direct sun.", "Moving air carries away water vapor and allows more evaporation.", "The darker cloth absorbs more of the incoming light.", "The weather changes how the cloth feels."),
    ("Why would it do that?", "The swing moves through the bottom of its arc fastest.", "The swing changes direction at the end of its arc.", "Gravity turns the swing's height into speed as it descends.", "At the end of the arc its upward motion stops, and gravity pulls it back down.", "The swing moves differently in different parts of its arc."),
    ("Could you explain what's causing it?", "The bread crust softens in a closed container.", "Fresh bread turns firmer after a few days.", "Moisture from the inside of the bread is trapped and softens the crust.", "The starch in the crumb reorganizes over time, making it firmer.", "Bread changes as it sits in the container."),
    ("What's the actual mechanism there?", "The wall clock loses time when its battery is nearly empty.", "A pendulum clock's rate changes when its pendulum changes length.", "A depleted battery can cause the clock's drive to miss steps.", "A longer pendulum takes longer to complete each swing.", "Both clock mechanisms can drift."),
    ("Can you explain how?", "A soap bubble looks colorful in sunlight.", "A soap bubble can burst as its film dries.", "Light reflecting from the two surfaces of the thin film interferes, emphasizing different colors.", "As water evaporates, the film thins until it can tear.", "A bubble's thin film affects how it behaves."),
]

TEST_EXPLAIN = [
    ("Why is that?", "The bathroom mirror fogs up after a shower.", "The bathroom mirror clears faster when the exhaust fan runs.", "Water vapor condenses into droplets on the cooler glass.", "The fan removes humid air, so moisture evaporates from the glass more readily.", "The humid bathroom air cools because fog forms on the mirror."),
    ("How does it manage that?", "A thermos keeps hot soup warm for hours.", "A thermos keeps its exterior from feeling hot.", "The insulated walls slow the soup's heat loss toward its surroundings.", "Little heat reaches the outer wall through the insulating gap.", "A thermos can keep soup warm over time."),
    ("What makes that happen?", "An induction cooker heats a metal pan directly.", "An induction cooker leaves a nearby wooden spoon unheated.", "A changing magnetic field drives electrical currents in the pan, heating the metal.", "Wood does not conduct the electrical currents that would heat the spoon by induction.", "The hot pan generates the magnetic field in an induction cooker."),
    ("Can you unpack why?", "An acoustic panel makes echoes shorter.", "A hard ceiling can make speech carry across a room.", "The porous panel absorbs some sound energy on each reflection.", "The smooth hard surface reflects speech sounds instead of absorbing much of their energy.", "The room surfaces affect sound and echoes."),
    ("What's making the difference?", "The onions brown when cooked slowly in a shallow pan.", "The onions stay pale when boiled in water.", "Once surface moisture cooks off, higher temperatures allow browning reactions.", "The cooking water limits the onions' temperature and keeps the surface wet.", "Onion color changes with the way the onions are cooked."),
    ("Why would that happen?", "The paper curls when only one side gets wet.", "The paper flattens somewhat as it dries.", "Fibers on the wet side swell more than the fibers on the dry side.", "As water leaves, the difference in swelling between the sides shrinks.", "Curled paper creates water on the side that bends outward."),
]

# The same last offer contains both issues. The user's earlier constraint changes.
TRAIN_CONSTRAINT = [
    ("That's going to be awkward.", "I don't have a car this month.", "I need to be home before dark.", "Pickup is at the depot outside town at 6:30 p.m.", "Could we arrange delivery somewhere you can reach without a car?", "Would an earlier pickup suit you?", "That's the pickup arrangement listed."),
    ("Can you suggest an alternative?", "I only have a small desk.", "I need to plug in several devices.", "The monitor stand is wide and the dock only has one USB port.", "Would a compact stand fit your desk better?", "How many ports should the dock have?", "The monitor stand and dock come together."),
    ("I don't think that's suitable.", "The parcel needs protection from rain.", "The parcel must fit through a narrow mail slot.", "The parcel can go in a wide unsealed cardboard sleeve.", "Should we use water-resistant packaging?", "What dimensions will fit the mail slot?", "The sleeve is one way to pack the parcel."),
    ("What can we do about it?", "I won't be able to hear audio during the commute.", "My mobile data is capped this week.", "The guide is offered as a streaming audio series.", "Would a written version of the guide work?", "Can you download the episodes on Wi-Fi beforehand?", "The guide is available online."),
    ("I don't think I can use that.", "I can't stand for long stretches.", "I get home late on Tuesdays.", "The tour is standing-only and starts early Tuesday evening.", "Would a tour with seating help?", "Is another evening better for the tour?", "The tour has specific arrangements."),
    ("I was hoping for a different choice.", "My team needs to edit the same document.", "The workspace has no internet access.", "The proposal uses a read-only document hosted on the web.", "Should we use a shared document with editing rights?", "Would an offline copy work for the workspace?", "The proposal uses a hosted document."),
]

TEST_CONSTRAINT = [
    ("Can we make that workable?", "I need to keep the payment under fifty dollars.", "I'm only free during the day.", "The class costs seventy dollars and starts at 7 p.m.", "Should I look for a class within your budget?", "What daytime hours would suit you?", "The class has a price and a scheduled start time."),
    ("That makes it hard to say yes.", "I can't carry heavy equipment upstairs.", "I need enough desk space to spread out three drawings.", "The workroom is on the third floor and has one narrow bench.", "Should we look for a workroom on the ground floor?", "Would a workroom with a wider table solve the problem?", "The workroom has a few practical constraints."),
    ("Could you come up with something that fits?", "Our group needs the audio muted.", "Our group needs to replay each step after the demo.", "The presenter will explain the demo aloud and leave right after the live session.", "Could the presenter provide written instructions or captions?", "Would a recording let the group replay the steps afterward?", "We can adjust the demo arrangements."),
    ("I can already see a snag.", "The artwork can't be folded.", "The recipient won't be home to take a delivery.", "The proposed service uses a folded envelope with delivery to the recipient's door.", "Would a rigid flat mailer protect the artwork?", "Could the recipient collect it from a pickup point?", "There may be a better way to send the artwork."),
    ("Is there a way to accommodate me?", "I'm trying to avoid strong fragrances.", "I have time for at most thirty minutes.", "The proposed treatment is scented and takes an hour.", "Should I ask for an unscented option?", "Would you like me to look for a thirty-minute option?", "We can ask what treatment options are available."),
    ("Can we adapt that setup?", "I need to show this to a group using a projector.", "I need people to be able to print copies at home.", "The file is a tiny interactive preview that can only be opened inside the app.", "Would a full-screen presentation export help?", "Would you like a printable PDF version?", "The file is available through the app."),
]


def build():
    rng = Random(23177)
    splits = {}
    for split, groups in (
        ("train", (TRAIN_NEAR, TRAIN_RETURN, TRAIN_EXPLAIN, TRAIN_CONSTRAINT)),
        ("test", (TEST_NEAR, TEST_RETURN, TEST_EXPLAIN, TEST_CONSTRAINT)),
    ):
        examples = []
        for family, rows in zip(("latest", "return", "explanation", "constraint"), groups):
            for row in rows:
                text, *spec, distractor = row
                if family == "return":
                    (a, cue_a, reply_a), (b, cue_b, reply_b) = spec
                    prefix = [["Mercy", a], ["Mercy", b]]
                    histories = [prefix + [["User", cue], ["Mercy", "Okay, let's focus on that."]]
                                 for cue in (cue_a, cue_b)]
                    targets = [0, 1]
                elif family == "constraint":
                    a, b, offer, reply_a, reply_b = spec
                    histories = [[["User", constraint], ["Mercy", offer]] for constraint in (a, b)]
                    targets = [0, 0]
                else:
                    a, b, reply_a, reply_b = spec
                    histories = [[["Mercy", background], ["User", "And what else did you notice?"], ["Mercy", active]]
                                 for background, active in ((b, a), (a, b))]
                    targets = [2, 2]
                menu = [{"id": item, "text": reply} for item, reply in zip("abc", (reply_a, reply_b, distractor))]
                rng.shuffle(menu)
                cases = [{"history": history, "target": target, "acceptable": item}
                         for history, target, item in zip(histories, targets, "ab")]
                examples.append({"id": f"{split}-{family}-{len(examples) % 6 + 1}", "family": family,
                                 "message": text, "menu": menu, "sides": cases})
        splits[split] = examples
    return splits

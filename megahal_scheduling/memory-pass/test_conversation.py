import json
import unittest

from conversation import Conversation, WEIGHTS
from span_ranker import load_parser


class ConversationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.parser = load_parser()
        cls.weights = json.loads(WEIGHTS.read_text(encoding="utf-8"))

    def setUp(self):
        self.chat = Conversation(self.weights, self.parser)

    def test_correction_preserves_other_slots_and_source_turns(self):
        self.chat.reply("Rehearsal is Tuesday at the depot.")
        changed = self.chat.reply("Actually, Thursday. Same place.")
        self.assertEqual(changed["trace"]["replaced"]["date"]["text"], "Tuesday")
        venue = self.chat.reply("Where is it?")
        self.assertEqual((venue["text"], venue["source_ids"]), ("At the depot.", ["t1"]))
        self.assertEqual(self.chat.reply("When?")["text"], "Thursday.")
        self.assertEqual(self.chat.reply("What time?")["kind"], "grounded_follow_up")
        self.chat.reply("At 7:30 p.m.")
        when = self.chat.reply("When is rehearsal?")
        self.assertEqual((when["text"], when["source_ids"]), ("Thursday at 7:30 p.m.", ["t2", "t6"]))

    def test_proposed_day_is_not_a_correction(self):
        self.chat.reply("The workshop is Tuesday at noon in Studio 2.")
        self.assertEqual(self.chat.reply("What about Friday?")["kind"], "proposal")
        self.assertEqual(self.chat.reply("What day?")["text"], "Tuesday.")

    def test_tracks_topics_and_scopes_cancellation(self):
        self.chat.reply("The committee meeting is Friday at 4 p.m. in Room 4.")
        self.chat.reply("The site visit is Wednesday at the loading dock.")
        self.chat.reply("We canceled the taxi booking.")
        self.assertEqual(self.chat.reply("Where is the site visit?")["text"], "At the loading dock.")
        self.chat.reply("The site visit was canceled.")
        self.assertEqual(self.chat.reply("When is the site visit?")["kind"], "qualified")
        self.assertEqual(self.chat.reply("Where is the committee meeting?")["text"], "In Room 4.")
        self.assertEqual(self.chat.reply("When is lunch?")["kind"], "clarification")

    def test_remark_becomes_a_source_linked_note(self):
        self.chat.reply("Rehearsal is Thursday at the depot.")
        self.chat.reply("I’ll bring coffee.")
        answer = self.chat.reply("What am I bringing?")
        self.assertEqual((answer["text"], answer["source_ids"]), ("Coffee.", ["t2"]))

    def test_actual_question_qualifies_an_expected_event(self):
        self.chat.reply("The conductor expected to review the program on Sunday.")
        answer = self.chat.reply("When did the conductor review the program?")
        self.assertEqual((answer["kind"], answer["source_ids"]), ("qualified", ["t1"]))
        self.assertIn("expected", answer["text"])

    def test_supply_correction_replaces_only_the_named_note(self):
        self.chat.reply("The workshop is Thursday at the depot.")
        self.chat.reply("I'll bring a box of aprons.")
        self.chat.reply("I'll bring paper.")
        changed = self.chat.reply("Actually, I meant gloves, not aprons.")
        self.assertEqual(changed["trace"]["replaced_note"]["text"], "a box of aprons")
        for question in ("What am I bringing?", "What am I bringing now?"):
            answer = self.chat.reply(question)
            self.assertEqual((answer["text"], answer["source_ids"]), ("Gloves, paper.", ["t4", "t3"]))

    def test_indirect_arrival_and_remark_keep_delivery_context(self):
        self.chat.reply("The courier was expected to deliver the projector at noon.")
        plan = self.chat.reply("What time was the courier expected to deliver the projector?")
        self.assertEqual((plan["text"], plan["source_ids"]), ("At noon.", ["t1"]))
        actual = self.chat.reply("Do we know when it actually arrived?")
        self.assertEqual(actual["kind"], "qualified")
        update = self.chat.reply("The courier delivered the projector at 2:15 p.m. in the media room.")
        self.assertIn("2:15 p.m. in the media room", update["text"])
        focus = update["trace"]["event_focus"]
        remark = self.chat.reply("Glad it finally made it.")
        self.assertEqual((remark["kind"], remark["trace"]["event_focus"]), ("remark", focus))
        self.assertEqual(self.chat.reply("Where?")["text"], "In the media room.")


if __name__ == "__main__":
    unittest.main()

import json
from pathlib import Path
import unittest

from conversation import Conversation, WEIGHTS
from interpreter import ReplyInterpreter
from span_ranker import load_parser


class MemoryPassTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.parser = load_parser()
        cls.weights = json.loads(WEIGHTS.read_text(encoding="utf-8"))
        cls.interpreter = ReplyInterpreter.load(Path(__file__).parent / "results/context_weights.json")

    def setUp(self):
        self.chat = Conversation(self.weights, self.parser, interpreter=self.interpreter)

    def test_approval_can_set_a_venue_in_the_same_turn(self):
        self.chat.reply("The research briefing is scheduled for Monday at noon.")
        self.chat.reply("Could we move the research briefing to Tuesday?")
        answer = self.chat.reply("That works. Let's use the training room for it.")
        self.assertEqual(set(answer["trace"]["updated"]), {"date", "place"})
        self.assertEqual((answer["trace"]["updated"]["date"]["source_id"], answer["trace"]["updated"]["place"]["source_id"]), ("t2", "t3"))
        self.assertIn("training room", self.chat.reply("Where is the research briefing?")["text"])

    def test_bare_venue_and_same_venue_with_preposition(self):
        self.chat.reply("The rehearsal is set for Monday at noon.")
        self.assertEqual(self.chat.reply("West Atrium.")["kind"], "update")
        response = self.chat.reply("In the West Atrium.")
        self.assertEqual(response["kind"], "answer")
        self.assertEqual(response["source_ids"], ["t2"])

    def test_a_report_about_the_room_is_not_a_venue_name(self):
        self.chat.reply("The rehearsal is set for Monday at noon.")
        self.chat.reply("The room might be locked.")
        self.assertNotIn("place", self.chat.schedules["rehearsal"].slots)

    def test_a_conditional_cancellation_retains_its_source_and_day(self):
        self.chat.reply("The charity walk is set for Monday at noon in the park.")
        note = self.chat.reply("If the path floods, the charity walk is canceled.")
        reply = self.chat.reply("When is the charity walk?")
        self.assertIsNone(self.chat.schedules["charity walk"].cancellation)
        self.assertEqual(note["trace"]["condition"]["text"], "If the path floods")
        self.assertIn("Monday", reply["text"])
        self.assertIn("if the path floods", reply["text"])
        self.assertEqual(self.chat.reply("If you hear more, please tell me. The charity walk was canceled.")["kind"], "cancellation")

    def test_a_conditional_command_preserves_the_original_day(self):
        self.chat.reply("The rehearsal is set for Monday at noon in the gym.")
        reply = self.chat.reply("Move the rehearsal to Tuesday if the entrance reopens.")
        self.assertEqual(reply["trace"]["condition"]["text"], "if the entrance reopens")
        self.assertEqual(self.chat.reply("What day is the rehearsal?")["text"], "Monday.")

    def test_the_exact_place_is_recovered_from_a_combined_extractor_span(self):
        self.chat.reply("Before I forget, the food packing shift is set for Wednesday at 6 p.m. in the depot.")
        answer = self.chat.reply("Where is the food packing shift?")
        self.assertEqual((answer["kind"], answer["text"], answer["source_ids"]), ("answer", "In the depot.", ["t1"]))
        self.assertEqual(answer["trace"]["memory"]["actions"][0]["action"], "recovered_location_from_source")

    def test_a_grounded_reason_does_not_transfer_to_a_new_move(self):
        self.chat.reply("The supply meeting is set for Tuesday at noon in the office.")
        self.chat.reply("Move the supply meeting to Wednesday.")
        self.chat.reply("Our office is being painted, which is why I moved the meeting.")
        answer = self.chat.reply("Why is the supply meeting on Wednesday?")
        self.assertEqual((answer["kind"], answer["source_ids"]), ("explanation", ["t3"]))
        self.chat.reply("Move the supply meeting to Thursday.")
        self.assertNotEqual(self.chat.reply("Why is the supply meeting on Thursday?")["kind"], "explanation")

    def test_unqualified_acceptance_does_not_consume_a_counterproposal(self):
        self.chat.reply("The rehearsal is set for Monday at noon in the gym.")
        self.chat.reply("Could we move the rehearsal to Friday?")
        self.chat.reply("Yes, but make it Saturday.")
        self.assertEqual(self.chat.schedules["rehearsal"].slots["date"]["text"], "Monday")
        self.assertEqual(self.chat.commitments.active.proposed["text"], "Saturday")


if __name__ == "__main__":
    unittest.main()

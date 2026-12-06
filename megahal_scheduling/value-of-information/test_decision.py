import unittest

from decision import decide


class DecisionTests(unittest.TestCase):
    def test_changes_mind_as_cost_crosses_expected_gain(self):
        answers = {"a": (1, -0.5), "b": (-0.5, 1)}
        questions = {"focused": 1, "generic": 0.1}
        result = decide((0.6, 0.4), answers, questions, 0.25)
        self.assertEqual(result["selected"], "focused")
        self.assertAlmostEqual(result["perfect_information_value"], 0.60)
        self.assertEqual(decide((0.9, 0.1), answers, questions, 0.25)["selected"], "a")

    def test_a_question_is_worthless_if_the_answer_is_the_same(self):
        result = decide((0.5, 0.5), {"same": (0.6, 0.7), "other": (0.1, 0.3)}, {"ask": 1}, 0)
        self.assertEqual(result["selected"], "same")
        self.assertEqual(result["net_question_values"], {"ask": 0.0})

    def test_a_question_that_fails_to_resolve_uncertainty_has_zero_gross_value(self):
        result = decide((0.5, 0.5), {"b": (0, 1), "a": (1, 0)}, {"ask": 0}, 0)
        self.assertEqual(result["selected"], "b")
        self.assertEqual(result["followups"], ["a", "b"])

    def test_known_issue_never_needs_to_be_disambiguated(self):
        result = decide((0.0, 1.0), {"a": (1, 0), "b": (0, 1)}, {"ask": 1}, 0.05)
        self.assertEqual(result["selected"], "b")
        self.assertEqual(result["perfect_information_value"], 0.0)

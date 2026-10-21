import math
import unittest

from exercise import classify_result, summarize


class BoundaryTests(unittest.TestCase):
    def test_threshold_is_strict_and_eligibility_has_priority(self):
        self.assertEqual(classify_result(7.999, True), "controlled")
        self.assertEqual(classify_result(8, True), "not_controlled")
        self.assertEqual(classify_result(None, False), "not_eligible")
        self.assertEqual(classify_result(7, False), "not_eligible")

    def test_missing_and_nonfinite_are_not_treated_as_controlled(self):
        for value in (None, math.nan, math.inf, -math.inf, 0, -1, 30.01):
            with self.subTest(value=value):
                self.assertEqual(classify_result(value, True), "missing_or_invalid")
        self.assertEqual(classify_result(30, True), "not_controlled")

    def test_missing_results_stay_in_denominator_and_empty_is_not_zero_rate(self):
        self.assertEqual(summarize([(7, True), (None, True), (7, False)]),
                         {"eligible": 2, "controlled": 1, "missing": 1, "control_rate": 0.5})
        self.assertIsNone(summarize([(7, False)])["control_rate"])

    def test_solution_does_not_mutate_inputs(self):
        rows = [(7.5, True), (8.1, True)]
        original = list(rows)
        summarize(rows)
        self.assertEqual(rows, original)


if __name__ == "__main__":
    unittest.main()

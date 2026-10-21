import unittest

from review_vocabulary_coverage import Branch, Concept, matching_targets, scan_relationships


class CoverageTests(unittest.TestCase):
    def test_vaccine_branch_requires_cvx_not_rxnorm_target(self):
        branch = Branch("immunization", "immunizations", (), "CVX", "Drug", ("CVX",))
        source = Concept(1, "fixture", "CVX", "Drug", "", "", "Test")
        targets = {
            2: Concept(2, "target", "CVX", "Drug", "S", "", "Test"),
            3: Concept(3, "other", "RxNorm", "Drug", "S", "", "Test"),
        }
        self.assertEqual(
            matching_targets(branch, "fixture", {"fixture": [source]}, {1: {2, 3}}, targets), {2}
        )

    def test_measurement_unit_requires_ucum_source_and_valid_standard_target(self):
        branch = Branch("units", "observations", ("UCUM",), "UCUM", "", ())
        sources = [
            Concept(1, "fixture", "UCUM", "Unit", "S", "", "Test"),
            Concept(2, "fixture", "Other", "Unit", "S", "", "Test"),
        ]
        targets = {
            3: Concept(3, "good", "UCUM", "Unit", "S", "", "Test"),
            4: Concept(4, "invalid", "UCUM", "Unit", "S", "D", "Test"),
            5: Concept(5, "wrong-source", "UCUM", "Unit", "S", "", "Test"),
        }
        self.assertEqual(
            matching_targets(branch, "fixture", {"fixture": sources}, {1: {3, 4}, 2: {5}}, targets),
            {3},
        )

    def test_inactive_and_dangling_maps_are_not_eligible(self):
        rows = [
            ["1", "2", "Maps to", "20000101", "20991231", ""],
            ["1", "3", "Maps to", "20000101", "20991231", "D"],
            ["1", "9", "Maps to", "20000101", "20991231", ""],
            ["1", "3", "Other relationship", "20000101", "20991231", ""],
        ]
        mappings, missing, relevant, count = scan_relationships(rows, {1}, {1, 2, 3})
        self.assertEqual(dict(mappings), {1: {2}})
        self.assertEqual(missing, {"concept_id_2": 1})
        self.assertEqual(relevant, {"active_map_target": 1})
        self.assertEqual(count, 4)

    def test_required_source_lookup_domain_is_respected(self):
        branch = Branch("observation", "conditions", (), "SNOMED", "Observation",
                        ("SNOMED",), "Observation")
        source = Concept(1, "fixture", "SNOMED", "Condition", "S", "", "Test")
        target = Concept(2, "target", "SNOMED", "Observation", "S", "", "Test")
        self.assertEqual(
            matching_targets(branch, "fixture", {"fixture": [source]}, {1: {2}}, {2: target}), set()
        )


if __name__ == "__main__":
    unittest.main()

"""Review eligibility regressions; no application/server/browser processes."""

import copy
import importlib.util
import json
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "build_furniture_pose_review.py"
spec = importlib.util.spec_from_file_location("furniture_pose_review", SCRIPT)
review = importlib.util.module_from_spec(spec)
spec.loader.exec_module(review)


class FurniturePoseReviewTests(unittest.TestCase):
    def setUp(self):
        self.recipe = json.loads(review.RECIPE.read_text())
        self.catalogue = json.loads(
            (review.ROOT / "docs/issue-21/phase-1/catalogue.json").read_text()
        )

    def test_whitelist_covers_all_current_candidates_without_enabling_other_objects(
        self,
    ):
        review.validate(self.recipe, self.catalogue)
        for key in [
            "kitchen_counter",
            "dining_table_oak",
            "bathroom_toilet",
            "lamp_study_tall",
        ]:
            self.assertNotIn(key, self.recipe["items"])
        self.recipe["items"]["kitchen_counter"] = copy.deepcopy(
            self.recipe["items"]["stool"]
        )
        with self.assertRaisesRegex(ValueError, "account for every"):
            review.validate(self.recipe, self.catalogue)

    def test_missing_rotation_or_permissive_default_is_rejected(self):
        self.recipe["default"] = "allow"
        with self.assertRaisesRegex(ValueError, "fail closed"):
            review.validate(self.recipe, self.catalogue)
        self.recipe["default"] = "deny"
        del self.recipe["items"]["sofa_cozy_rose"]["views"]["90"]
        with self.assertRaisesRegex(ValueError, "Missing/unsupported"):
            review.validate(self.recipe, self.catalogue)

    def test_two_people_need_distinct_valid_spots(self):
        sofa = self.recipe["items"]["sofa_cozy_rose"]["views"]["0"]
        sofa["spots"][1] = list(sofa["spots"][0])
        with self.assertRaisesRegex(ValueError, "Duplicate spots"):
            review.validate(self.recipe, self.catalogue)
        sofa["spots"][1] = [999, 10]
        with self.assertRaisesRegex(ValueError, "outside crop"):
            review.validate(self.recipe, self.catalogue)

    def test_view_flip_keeps_ids_and_mirrors_positions_without_merging_slots(self):
        rule = self.recipe["items"]["sofa_cozy_rose"]["views"]["0"]
        original = review.view_spots(rule, 48, False)
        flipped = review.view_spots(rule, 48, True)
        self.assertEqual([spot["id"] for spot in flipped], ["A", "B"])
        for before, after in zip(original, flipped):
            self.assertEqual(before["id"], after["id"])
            self.assertEqual(before["x"] + after["x"], 47)
            self.assertEqual(before["y"], after["y"])
        self.assertNotEqual(flipped[0]["x"], flipped[1]["x"])

    def test_sideways_armchairs_are_explained_and_have_no_seat(self):
        for key in ["armchair_cozy_cream", "armchair_cozy_grey"]:
            for angle in ["90", "270"]:
                rule = self.recipe["items"][key]["views"][angle]
                self.assertIn("native side artwork", rule["disabled"])
                self.assertEqual(review.view_spots(rule, 32, True), [])
        self.recipe["items"]["armchair_cozy_cream"]["views"]["90"]["spots"] = [[16, 16]]
        with self.assertRaisesRegex(ValueError, "Disabled view"):
            review.validate(self.recipe, self.catalogue)

    def test_single_spot_items_cannot_gain_partner_slot_and_overlay_must_be_in_bounds(
        self,
    ):
        self.recipe["items"]["stool"]["views"]["0"]["spots"].append([4, 4])
        with self.assertRaisesRegex(ValueError, "Invalid spot count"):
            review.validate(self.recipe, self.catalogue)
        self.recipe = json.loads(review.RECIPE.read_text())
        self.recipe["items"]["sofa_cozy_rose"]["views"]["0"]["foreground"] = [
            [40, 0, 40, 80]
        ]
        with self.assertRaisesRegex(ValueError, "foreground crop"):
            review.validate(self.recipe, self.catalogue)


if __name__ == "__main__":
    unittest.main()

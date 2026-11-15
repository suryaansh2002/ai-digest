"""Identity/native-grid safeguards for new two-family pose proof art."""

import hashlib
import importlib.util
import json
import unittest
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location(
    "pose_style_art", ROOT / "frontend/scripts/pose_style_art.py"
)
art = importlib.util.module_from_spec(spec)
spec.loader.exec_module(art)


class PoseStyleArtTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.proof = json.loads((ROOT / "docs/issue-21/phase-2/proof.json").read_text())
        cls.catalogue = json.loads(
            (ROOT / "docs/issue-21/phase-1/catalogue.json").read_text()
        )
        cls.atlas = Image.open(ROOT / "docs/issue-21/phase-2/poses.png").convert("RGBA")
        cls.source_review = json.loads(
            (ROOT / "docs/issue-21/rotation-review/review.json").read_text()
        )
        cls.source_atlas = Image.open(
            ROOT / "docs/issue-21/rotation-review/poses.png"
        ).convert("RGBA")

    def cell(self, frame):
        return self.atlas.crop(
            (frame["x"], frame["y"], frame["x"] + 48, frame["y"] + 48)
        )

    def test_seated_bumblebee_keeps_the_exact_native_head_for_all_four_looks_and_directions(
        self,
    ):
        for c in self.catalogue["characters"]:
            if c["family"] != "bumblebee":
                continue
            sheet = Image.open(ROOT / c["sheets"]["idle"]["path"]).convert("RGBA")
            for i, direction in enumerate(["right", "up", "left", "down"]):
                ref = sheet.crop((i * 128, 0, i * 128 + 32, 32))
                result = art.seated_bumblebee(ref, direction, 0)
                self.assertEqual(
                    ref.crop((0, 0, 32, 18)).tobytes(),
                    result.crop((8, 5, 40, 23)).tobytes(),
                    (c["name"], direction),
                )

    def test_every_exported_frame_stays_on_native_grid_and_in_character_palette(self):
        for key, character in self.proof["characters"].items():
            source = next(c for c in self.catalogue["characters"] if c["key"] == key)
            palette = set(
                Image.open(ROOT / source["sheets"]["idle"]["path"])
                .convert("RGBA")
                .get_flattened_data()
            )
            palette.update(
                Image.open(ROOT / source["sheets"]["run"]["path"])
                .convert("RGBA")
                .get_flattened_data()
            )
            if character["family"] == "limezu":
                # Source sitting sheets legitimately expose shades absent from idle/run.
                for source_pose in self.source_review["characters"][key][
                    "poses"
                ].values():
                    for f in source_pose["frames"]:
                        palette.update(
                            self.source_atlas.crop(
                                (f["x"], f["y"], f["x"] + 48, f["y"] + 48)
                            ).get_flattened_data()
                        )
            for pose in character["poses"].values():
                for group in [
                    "frames",
                    "entry",
                    "exit",
                    "standing",
                    "walking",
                    "approaching",
                ]:
                    for frame in pose[group]:
                        image = self.cell(frame)
                        pixels = {p for p in image.get_flattened_data() if p[3]}
                        self.assertTrue(pixels)
                        self.assertTrue(pixels <= palette, (character["name"], group))
                        self.assertEqual(tuple(frame["bounds"]), image.getbbox())

    def test_transitions_are_distinct_drawings_and_exit_restores_native_standing(self):
        for character in self.proof["characters"].values():
            for pose in character["poses"].values():
                self.assertNotEqual(
                    self.cell(pose["entry"][0]).tobytes(),
                    self.cell(pose["entry"][1]).tobytes(),
                )
                self.assertEqual(pose["entry"][-1], pose["frames"][0])
                self.assertEqual(pose["exit"][-1], pose["standing"][0])

    def test_identical_cells_share_one_atlas_slot(self):
        hashes = []
        for index in range(self.proof["counts"]["atlasCells"]):
            x = index % 16 * 48
            y = index // 16 * 48
            hashes.append(
                hashlib.sha256(
                    self.atlas.crop((x, y, x + 48, y + 48)).tobytes()
                ).hexdigest()
            )
        self.assertEqual(len(hashes), len(set(hashes)))
        self.assertLess(self.atlas.width * self.atlas.height * 4, 5_000_000)

    def test_two_place_frontal_candidates_leave_room_for_wider_heads(self):
        for view in self.proof["views"]:
            if (
                view["allowed"]
                and view["capacity"] == 2
                and view["rotation"] in [0, 180]
            ):
                self.assertGreaterEqual(
                    abs(view["spots"][0]["x"] - view["spots"][1]["x"]), 22
                )

    def test_transparent_sampling_never_erases_a_directional_shoe(self):
        image = Image.new("RGBA", (32, 32))
        image.putpixel((16, 31), (110, 55, 12, 255))
        self.assertEqual(art.colour_at(image, 11, 31), (110, 55, 12, 255))
        with self.assertRaisesRegex(ValueError, "empty"):
            art.colour_at(Image.new("RGBA", (32, 32)), 11, 31)

    def test_all_current_pairs_fit_front_and_rear_heads_without_pixel_overlap(self):
        for view in self.proof["views"]:
            if (
                not view["allowed"]
                or view["capacity"] != 2
                or view["rotation"] not in [0, 180]
            ):
                continue
            for a in self.proof["characters"].values():
                for b in self.proof["characters"].values():
                    intervals = []
                    for spot, character in zip(view["spots"], [a, b]):
                        name = (
                            f"sleep-{view['sleepLength']}"
                            if view["action"] == "sleep"
                            else view["facing"]
                        )
                        if spot["id"] == "B" and name in ["up", "down"]:
                            name += "-pair"
                        frame = character["poses"][name]["frames"][0]
                        origin = frame["origin"][0]
                        left, right = frame["bounds"][0], frame["bounds"][2]
                        intervals.append(
                            (
                                spot["x"] + origin + 1 - right,
                                spot["x"] + origin + 1 - left,
                            )
                            if view["flipped"]
                            else (spot["x"] - origin + left, spot["x"] - origin + right)
                        )
                    first, second = sorted(intervals)
                    self.assertLessEqual(
                        first[1], second[0], (view["id"], a["name"], b["name"])
                    )


if __name__ == "__main__":
    unittest.main()

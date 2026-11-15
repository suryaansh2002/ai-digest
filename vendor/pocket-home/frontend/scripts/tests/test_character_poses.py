"""Production asset adoption is reproducible and refuses changed review inputs."""

import importlib.util
import json
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "package_character_poses.py"
spec = importlib.util.spec_from_file_location("package_character_poses", SCRIPT)
package = importlib.util.module_from_spec(spec)
spec.loader.exec_module(package)


class CharacterPosesTests(unittest.TestCase):
    def test_packaged_outputs_match_reviewed_inputs(self):
        for path, data in package.outputs().items():
            self.assertEqual(path.read_bytes(), data, str(path))

    def test_corrupt_review_pixels_are_rejected(self):
        original = Path.read_bytes

        def corrupted(path):
            value = original(path)
            return value + b"changed" if path == package.SOURCE / "poses.png" else value

        with (
            patch.object(Path, "read_bytes", corrupted),
            self.assertRaisesRegex(ValueError, "Unreviewed"),
        ):
            package.outputs()

    def test_all_eight_identities_have_complete_sequences_and_bounded_cells(self):
        data = json.loads(
            (package.GENERATED / "characterPoses.generated.json").read_text()
        )
        self.assertEqual(len(data["characters"]), 8)
        for character in data["characters"].values():
            for pose in character["poses"].values():
                self.assertEqual(len(pose["enter"]), 3)
                self.assertEqual(len(pose["exit"]), 3)
                self.assertTrue(pose["hold"])
                for group in ["enter", "hold", "exit"]:
                    for frame in pose[group]:
                        self.assertLess(frame["frame"], data["cells"])
                        self.assertEqual(len(frame["origin"]), 2)


if __name__ == "__main__":
    unittest.main()

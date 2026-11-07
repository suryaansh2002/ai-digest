"""Production packaging regressions for the selected research artwork."""

import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "package_characters.py"
spec = importlib.util.spec_from_file_location("package_characters", SCRIPT)
packager = importlib.util.module_from_spec(spec)
spec.loader.exec_module(packager)


class CharacterPresetsTests(unittest.TestCase):
    def test_committed_outputs_match_pinned_sources_and_native_frame_bounds(self):
        packager.package(check=True)

    def test_corrupt_source_is_rejected_before_packaging(self):
        original = Path.read_bytes

        def corrupt(path):
            data = original(path)
            return data + b"corrupt" if path.suffix == ".png" else data

        with (
            patch.object(Path, "read_bytes", corrupt),
            self.assertRaisesRegex(ValueError, "Prepared source changed"),
        ):
            packager.outputs()

    def test_check_rejects_missing_or_modified_outputs(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "sample.png"
            with patch.object(packager, "outputs", return_value={target: b"expected"}):
                with self.assertRaisesRegex(ValueError, "Stale packaged"):
                    packager.package(check=True)
                packager.package()
                packager.package(check=True)
                target.write_bytes(b"wrong")
                with self.assertRaisesRegex(ValueError, "Stale packaged"):
                    packager.package(check=True)

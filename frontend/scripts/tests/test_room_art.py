"""Exporter regressions use synthetic PNGs; CI never needs restricted raw packs."""

import copy
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

from PIL import Image
from PIL import __version__ as pillow_version

SCRIPT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("room_art", SCRIPT / "room_art.py")
art = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(art)


class RoomArtTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.raw = self.root / "raw"
        self.raw.mkdir()
        self.repo = self.root / "repo"
        self.repo.mkdir()
        image = Image.new("RGBA", (4, 4))
        for y in range(4):
            for x in range(4):
                image.putpixel((x, y), (20 + x, 40 + y, 60, 128))
        self.original = image
        buffer = BytesIO()
        image.save(buffer, format="PNG")
        data = buffer.getvalue()
        with ZipFile(self.raw / "source.zip", "w") as archive:
            archive.writestr("sprite.png", data)
        (self.repo / "legacy.png").write_bytes(data)
        (self.repo / "notice.txt").write_text(
            "Synthetic test artwork.\n", encoding="utf-8"
        )
        self.recipe = {
            "schema_version": 1,
            "pillow_version": pillow_version,
            "atlas_width": 32,
            "padding": 2,
            "sources": {
                "new": {
                    "archive": "source.zip",
                    "sha256": art.digest((self.raw / "source.zip").read_bytes()),
                    "url": "https://example.com/free",
                },
                "old": {
                    "location": "repository",
                    "file": "legacy.png",
                    "sha256": art.digest(data),
                    "url": "https://example.com/old",
                },
            },
            "credits": [
                {
                    "author": "Test Artist",
                    "source_url": "https://example.com/free",
                    "notice_file": "notice.txt",
                    "notice_sha256": art.digest(
                        (self.repo / "notice.txt").read_bytes()
                    ),
                }
            ],
            "items": [
                {
                    "key": "new_a",
                    "source": "new",
                    "file": "sprite.png",
                    "crop": [0, 0, 2, 2],
                },
                {
                    "key": "new_b",
                    "source": "new",
                    "file": "sprite.png",
                    "crop": [2, 2, 2, 2],
                },
                {
                    "key": "old",
                    "source": "old",
                    "file": "legacy.png",
                    "crop": [2, 0, 2, 2],
                    "existing_sheet": "interiors",
                },
            ],
        }

    def prepare(self, recipe=None):
        return art.prepare_art(recipe or self.recipe, self.raw, self.repo)

    def test_reproducible_output_preserves_native_alpha_and_gutters(self):
        first = self.prepare()
        reversed_recipe = copy.deepcopy(self.recipe)
        reversed_recipe["items"].reverse()
        self.assertEqual(first, self.prepare(reversed_recipe))
        metadata = json.loads(first["roomArt.generated.json"])
        with Image.open(BytesIO(first["furniture.png"])) as atlas:
            for key, expected in [("new_a", (0, 0, 2, 2)), ("new_b", (2, 2, 4, 4))]:
                frame = metadata["frames"][key]
                x, y, w, h = (frame[n] for n in ["x", "y", "w", "h"])
                self.assertEqual(
                    atlas.crop((x, y, x + w, y + h)).tobytes(),
                    self.original.crop(expected).tobytes(),
                )
                self.assertEqual(atlas.getpixel((x - 1, y)), (0, 0, 0, 0))
                self.assertEqual(atlas.getpixel((x + w, y)), (0, 0, 0, 0))
        self.assertEqual(
            metadata["frames"]["old"],
            {"sheet": "interiors", "x": 2, "y": 0, "w": 2, "h": 2},
        )
        self.assertIn(b"Synthetic test artwork", first["NOTICE.txt"])

    def test_facing_export_uses_separate_names_sheet_and_notice(self):
        baseline = self.prepare()
        output = art.prepare_art(self.recipe, self.raw, self.repo, "furniture_facings")
        self.assertEqual(
            set(output),
            {"facings.png", "furnitureFacings.generated.json", "FACINGS_NOTICE.txt"},
        )
        metadata = json.loads(output["furnitureFacings.generated.json"])
        self.assertEqual(metadata["sheet"]["key"], "furniture_facings")
        self.assertEqual(metadata["frames"]["new_a"]["sheet"], "furniture_facings")
        self.assertEqual(metadata["sheet"]["url"], "/assets/rooms/facings.png")
        self.assertEqual(baseline, self.prepare())
        with self.assertRaisesRegex(ValueError, "Unknown output sheet"):
            art.prepare_art(self.recipe, self.raw, self.repo, "../unsafe")

    def test_composition_preserves_transparency_and_layer_order(self):
        recipe = copy.deepcopy(self.recipe)
        recipe["items"].append(
            {
                "key": "bundle",
                "canvas": [3, 3],
                "layers": [
                    {
                        "source": "new",
                        "file": "sprite.png",
                        "crop": [0, 0, 2, 2],
                        "at": [0, 0],
                    },
                    {
                        "source": "new",
                        "file": "sprite.png",
                        "crop": [2, 2, 2, 2],
                        "at": [1, 1],
                    },
                ],
            }
        )
        outputs = self.prepare(recipe)
        f = json.loads(outputs["roomArt.generated.json"])["frames"]["bundle"]
        with Image.open(BytesIO(outputs["furniture.png"])) as atlas:
            self.assertEqual(atlas.getpixel((f["x"], f["y"])), (20, 40, 60, 128))
            self.assertEqual(atlas.getpixel((f["x"] + 1, f["y"] + 1))[3], 192)
            self.assertEqual(atlas.getpixel((f["x"] + 2, f["y"])), (0, 0, 0, 0))

    def test_quarter_turns_are_exact_clockwise_and_only_when_asked(self):
        recipe = copy.deepcopy(self.recipe)
        base = {
            "source": "new",
            "file": "sprite.png",
            "crop": [0, 0, 2, 3] if self.original.height >= 3 else [0, 0, 2, 2],
        }
        recipe["items"] += [
            {**base, "key": "turn_0"},
            {**base, "key": "turn_90", "rotate": 90},
            {**base, "key": "turn_180", "rotate": 180},
            {**base, "key": "turn_270", "rotate": 270},
        ]
        outputs = self.prepare(recipe)
        frames = json.loads(outputs["roomArt.generated.json"])["frames"]
        with Image.open(BytesIO(outputs["furniture.png"])) as atlas:

            def cut(key):
                f = frames[key]
                return atlas.crop((f["x"], f["y"], f["x"] + f["w"], f["y"] + f["h"]))

            source = cut("turn_0")
            self.assertEqual(
                cut("turn_90").tobytes(),
                source.transpose(Image.Transpose.ROTATE_270).tobytes(),
            )  # 90 degrees clockwise
            self.assertEqual(
                cut("turn_180").tobytes(),
                source.transpose(Image.Transpose.ROTATE_180).tobytes(),
            )
            self.assertEqual(
                cut("turn_270").tobytes(),
                source.transpose(Image.Transpose.ROTATE_90).tobytes(),
            )
            self.assertEqual(
                (cut("turn_90").width, cut("turn_90").height),
                (source.height, source.width),
            )
            self.assertEqual(
                sorted(cut("turn_90").tobytes()), sorted(source.tobytes())
            )  # the same pixels, only moved

    def test_an_invalid_quarter_turn_is_rejected(self):
        for bad in (45, 0, "90", 360, None):
            recipe = copy.deepcopy(self.recipe)
            recipe["items"][0]["rotate"] = bad
            with self.assertRaisesRegex(ValueError, "Invalid rotation"):
                self.prepare(recipe)

    def test_missing_or_modified_sources_fail_before_writes(self):
        outputs = self.prepare()
        paths = {name: self.root / "output" / name for name in outputs}
        art.write_outputs(outputs, paths)
        (self.raw / "source.zip").write_bytes(b"Changed download")
        with self.assertRaisesRegex(ValueError, "fingerprint mismatch"):
            self.prepare()
        self.assertEqual(
            {name: path.read_bytes() for name, path in paths.items()}, outputs
        )
        (self.raw / "source.zip").unlink()
        with self.assertRaisesRegex(ValueError, "Obtain the free original"):
            self.prepare()

    def test_invalid_crops_duplicate_keys_and_notices_are_rejected(self):
        for crop in [[-1, 0, 2, 2], [3, 0, 2, 2], [0, 0, 0, 2], [0.5, 0, 2, 2]]:
            recipe = copy.deepcopy(self.recipe)
            recipe["items"][0]["crop"] = crop
            with (
                self.subTest(crop=crop),
                self.assertRaisesRegex(ValueError, "crop|Crop"),
            ):
                self.prepare(recipe)
        recipe = copy.deepcopy(self.recipe)
        recipe["items"].append(copy.deepcopy(recipe["items"][0]))
        with self.assertRaisesRegex(ValueError, "Duplicate item key"):
            self.prepare(recipe)
        (self.repo / "notice.txt").write_text("Different permission", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Notice changed"):
            self.prepare()

    def test_layer_outside_canvas_is_rejected(self):
        recipe = copy.deepcopy(self.recipe)
        recipe["items"].append(
            {
                "key": "bundle",
                "canvas": [2, 2],
                "layers": [
                    {
                        "source": "new",
                        "file": "sprite.png",
                        "crop": [0, 0, 2, 2],
                        "at": [1, 1],
                    },
                ],
            }
        )
        with self.assertRaisesRegex(ValueError, "Layer outside"):
            self.prepare(recipe)

    def test_check_mode_reports_stale_outputs_without_rewriting(self):
        outputs = self.prepare()
        paths = {name: self.root / "output" / name for name in outputs}
        art.write_outputs(outputs, paths)
        art.write_outputs(outputs, paths, check=True)
        paths["furniture.png"].write_bytes(b"Stale")
        with self.assertRaisesRegex(ValueError, "stale: furniture.png"):
            art.write_outputs(outputs, paths, check=True)
        self.assertEqual(paths["furniture.png"].read_bytes(), b"Stale")

    def test_paths_cannot_escape_source_directories(self):
        with self.assertRaisesRegex(ValueError, "stay inside"):
            art.child_path(self.raw, "../outside.png")

    def test_isolated_cli_gives_actionable_missing_input_error(self):
        target = self.root / "scratch"
        completed = subprocess.run(
            [
                sys.executable,
                "-I",
                str(SCRIPT / "process_art.py"),
                "--rooms",
                "--raw-dir",
                str(self.root / "missing"),
                "--output-dir",
                str(target),
            ],
            check=False,
            capture_output=True,
            text=True,
            timeout=20,
        )
        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("Obtain the free original", completed.stderr)
        self.assertFalse(target.exists())


if __name__ == "__main__":
    unittest.main()

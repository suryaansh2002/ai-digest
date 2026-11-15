"""Wardrobe regressions use synthetic layers and committed proofs, never raw packs."""

import copy
import hashlib
import importlib
import json
import sys
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from PIL import Image

SCRIPT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPT))

# The scripts are standalone modules, loaded after adding their directory.
proof = importlib.import_module("build_wardrobe_proof")
art = importlib.import_module("wardrobe_art")

ROOT = SCRIPT.parents[1]
RECIPE = json.loads(
    (ROOT / "frontend/art/wardrobe-spike/looks.json").read_text(encoding="utf-8")
)


class RecipeTests(unittest.TestCase):
    def test_current_recipe_is_valid_without_modification(self):
        recipe = copy.deepcopy(RECIPE)
        proof.validate_recipe(recipe)
        self.assertEqual(recipe, RECIPE)

    def test_missing_unknown_and_wrong_top_level_fields(self):
        cases = [
            None,
            [],
            {},
            {**RECIPE, "unrecognised": True},
            {**RECIPE, "looks": None},
        ]
        for field in RECIPE:
            value = copy.deepcopy(RECIPE)
            del value[field]
            cases.append(value)
        for value in cases:
            with self.subTest(value=value), self.assertRaises(ValueError):
                proof.validate_recipe(value)

    def test_bool_float_and_changed_layout_metadata_are_rejected(self):
        for field in (
            "schemaVersion",
            "frameWidth",
            "frameHeight",
            "framesPerDirection",
        ):
            for value in (True, float(RECIPE[field]), -1, "32"):
                recipe = copy.deepcopy(RECIPE)
                recipe[field] = value
                with (
                    self.subTest(field=field, value=value),
                    self.assertRaises(ValueError),
                ):
                    proof.validate_recipe(recipe)
        for field in ("directions", "layerOrder"):
            recipe = copy.deepcopy(RECIPE)
            recipe[field] = list(reversed(recipe[field]))
            with self.assertRaises(ValueError):
                proof.validate_recipe(recipe)
        for value in ({"idle": 4.0, "run": 8}, {"idle": 4, "run": 8, "walk": 8}, None):
            with self.assertRaises(ValueError):
                proof.validate_recipe({**RECIPE, "auditionFps": value})

    def test_all_source_rows_enforce_integer_bounds(self):
        for group in ("person", "outfit"):
            for field in RECIPE["looks"][0][group]:
                limit = proof.COUNTS["body" if field == "skin" else field]
                for value in (-1, limit, True, 1.0, "0", None):
                    recipe = copy.deepcopy(RECIPE)
                    recipe["looks"][0][group][field] = value
                    with (
                        self.subTest(field=field, value=value),
                        self.assertRaises(ValueError),
                    ):
                        proof.validate_recipe(recipe)

    def test_sample_labels_ids_and_fields_are_safe(self):
        for field, values in {
            "id": ["../escape", "x/y", "Upper", "a" * 42, None],
            "name": ["", " ", "line\nline", "a" * 61, " " * 60 + "a", 2],
        }.items():
            for value in values:
                recipe = copy.deepcopy(RECIPE)
                recipe["looks"][0][field] = value
                with (
                    self.subTest(field=field, value=value),
                    self.assertRaises(ValueError),
                ):
                    proof.validate_recipe(recipe)
        recipe = copy.deepcopy(RECIPE)
        recipe["looks"][1]["id"] = recipe["looks"][0]["id"]
        with self.assertRaises(ValueError):
            proof.validate_recipe(recipe)
        for group in ("person", "outfit"):
            for value in (None, [], {**RECIPE["looks"][0][group], "unsupported": 0}):
                recipe = copy.deepcopy(RECIPE)
                recipe["looks"][0][group] = value
                with self.assertRaises(ValueError):
                    proof.validate_recipe(recipe)

    def test_sample_count_cannot_overflow_review_board(self):
        for count in (9, 12):
            recipe = copy.deepcopy(RECIPE)
            for i in range(count - len(recipe["looks"])):
                recipe["looks"].append(
                    {**copy.deepcopy(recipe["looks"][0]), "id": f"extra-{i}"}
                )
            with self.assertRaisesRegex(ValueError, "at most 8"):
                proof.validate_recipe(recipe)

    def test_comparison_groups_cannot_be_unknown_duplicate_or_trivial(self):
        for field in ("outfitCheck", "personCheck"):
            for value in (
                None,
                "ari-everyday",
                [],
                ["missing", "bea"],
                ["bea", "bea"],
                [[], "bea"],
            ):
                with (
                    self.subTest(field=field, value=value),
                    self.assertRaises(ValueError),
                ):
                    proof.validate_recipe({**RECIPE, field: value})
        for field, value in (
            ("outfitCheck", ["ari-everyday", "bea"]),
            ("personCheck", ["ari-everyday", "ari-stripes"]),
        ):
            with self.assertRaisesRegex(ValueError, "must preserve"):
                proof.validate_recipe({**RECIPE, field: value})
        recipe = copy.deepcopy(RECIPE)
        recipe["looks"][1]["outfit"] = copy.deepcopy(recipe["looks"][0]["outfit"])
        recipe["outfitCheck"] = ["ari-everyday", "ari-stripes"]
        with self.assertRaisesRegex(ValueError, "genuinely different"):
            proof.validate_recipe(recipe)


class PixelTests(unittest.TestCase):
    def test_crop_selects_exact_row_and_preserves_frame_order_and_alpha(self):
        image = Image.new("RGBA", (128, 64))
        for frame in range(4):
            image.putpixel((frame * 32 + 1, 33), (frame * 30, 17, 90, 128))
        strip = art.crop_variant(image, 1)
        for frame in range(4):
            self.assertEqual(
                strip.getpixel((frame * 32 + 1, 1)), (frame * 30, 17, 90, 128)
            )
        self.assertEqual(strip.getpixel((0, 0)), (0, 0, 0, 0))

    def test_crop_rejects_padding_wrong_grid_and_empty_core_frames(self):
        for image, row in (
            (Image.new("RGBA", (128, 32)), 0),
            (Image.new("RGB", (128, 32)), 0),
            (Image.new("RGBA", (127, 32)), 0),
            (Image.new("RGBA", (128, 33)), 0),
            (Image.new("RGBA", (128, 32)), 1),
            (Image.new("RGBA", (128, 32)), True),
        ):
            with self.subTest(size=image.size, row=row), self.assertRaises(ValueError):
                art.crop_variant(image, row)

    def test_occlusion_order_and_partial_alpha_have_known_pixels(self):
        layers = {name: Image.new("RGBA", (2, 2)) for name in art.LAYER_ORDER}
        layers["tops"].putpixel((1, 1), (0, 0, 255, 255))
        layers["hair"].putpixel((1, 1), (255, 0, 0, 128))
        self.assertEqual(
            art.compose_layers(layers).getpixel((1, 1)), (128, 0, 127, 255)
        )
        self.assertEqual(art.compose_layers(layers).getpixel((0, 0)), (0, 0, 0, 0))

    def test_composition_rejects_missing_duplicate_misaligned_and_wrong_mode_layers(
        self,
    ):
        layers = {name: Image.new("RGBA", (2, 2)) for name in art.LAYER_ORDER}
        for replacement in (None, Image.new("RGB", (2, 2)), Image.new("RGBA", (3, 2))):
            value = dict(layers)
            if replacement is None:
                del value["hair"]
            else:
                value["hair"] = replacement
            with self.assertRaises(ValueError):
                art.compose_layers(value)
        with self.assertRaises(ValueError):
            art.compose_layers(layers, art.LAYER_ORDER + ["hair"])

    def test_mask_catches_alpha_only_black_and_rgb_changes_outside_region(self):
        before = Image.new("RGBA", (2, 2))
        for colour in ((0, 0, 0, 255), (80, 0, 0, 0), (0, 90, 0, 255)):
            after = before.copy()
            after.putpixel((1, 1), colour)
            with (
                self.subTest(colour=colour),
                self.assertRaisesRegex(ValueError, "outside"),
            ):
                art.assert_changes_within(before, after, [Image.new("L", (2, 2))])

    def test_partial_alpha_mask_allows_only_its_actual_region(self):
        before = Image.new("RGBA", (2, 2))
        after = before.copy()
        after.putpixel((1, 1), (0, 0, 0, 255))
        mask = Image.new("L", (2, 2))
        mask.putpixel((1, 1), 1)
        art.assert_changes_within(before, after, [mask])
        after.putpixel((0, 0), (1, 2, 3, 4))
        with self.assertRaises(ValueError):
            art.assert_changes_within(before, after, [mask])

    def test_invalid_comparison_and_mask_shapes_are_rejected(self):
        before = Image.new("RGBA", (2, 2))
        for after, masks in (
            (Image.new("RGB", (2, 2)), []),
            (before, [Image.new("L", (1, 1))]),
            (before, [Image.new("RGB", (2, 2))]),
        ):
            with self.assertRaises(ValueError):
                art.assert_changes_within(before, after, masks)


class PreparationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="wardrobe-tests-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.payloads, self.records = {}, {}
        for action in ("Idle", "Run"):
            for direction_i, direction in enumerate(art.DIRECTIONS):
                for layer, rows in proof.COUNTS.items():
                    if layer == "eyes" and direction == "up":
                        continue
                    image = Image.new("RGBA", (128, rows * 32))
                    for row in range(rows):
                        for frame in range(4):
                            if layer == "body":
                                point, colour = (
                                    (1, 1),
                                    (
                                        20 + direction_i * 20,
                                        40 + row * 10,
                                        60 + frame,
                                        255,
                                    ),
                                )
                            elif layer == "hair":
                                point, colour = (2, 2), (255, row * 5, 0, 128)
                            elif layer == "tops":
                                point, colour = (2, 2), (row * 7, 0, 255, 255)
                            elif layer == "eyes":
                                point, colour = (3, 3), (0, 255, row * 20, 255)
                            elif layer == "bottoms":
                                point, colour = (4, 4), (row * 12, 180, 0, 255)
                            else:
                                point, colour = (5, 5), (100, row * 17, 0, 255)
                            image.putpixel(
                                (frame * 32 + point[0], row * 32 + point[1]), colour
                            )
                    buffer = BytesIO()
                    image.save(buffer, format="PNG")
                    name = f"{action}-{direction}-{layer}.png"
                    self.payloads[name] = buffer.getvalue()
                    self.records[name] = {
                        "sha256": proof.sha(buffer.getvalue()),
                        "action": action,
                        "direction": direction,
                        "layer": layer,
                    }
        self.archive = self.root / "source.zip"

    def prepare(self, payloads=None, records=None, stats=None):
        payloads = self.payloads if payloads is None else payloads
        records = self.records if records is None else records
        with ZipFile(self.archive, "w") as archive:
            for name, data in payloads.items():
                archive.writestr(name, data)
        inventory = self.root / "docs/issue-5/bumblebee/inventory.json"
        inventory.parent.mkdir(parents=True, exist_ok=True)
        inventory.write_text(json.dumps({"files": records}), encoding="utf-8")
        with (
            patch.object(proof, "ROOT", self.root),
            patch.object(proof, "ARCHIVE_SHA", proof.sha(self.archive.read_bytes())),
        ):
            return proof.prepare(copy.deepcopy(RECIPE), self.archive, stats)

    def test_source_sheets_are_decoded_once_and_reused_within_the_bounded_batch(self):
        stats = {}
        self.prepare(stats=stats)
        self.assertEqual(stats["decodedSourceSheets"], 46)
        self.assertEqual(stats["sourceCacheHits"], 322)
        self.assertEqual(stats["preparedRgbaBytes"], 1_048_576)

    def test_preparation_maps_all_directions_frames_and_rows_without_flipping(self):
        sheets, outputs, records = self.prepare()
        self.assertEqual(len(outputs), 16)
        self.assertEqual(len(records), 8)
        for action in ("idle", "run"):
            image = sheets[("ari-everyday", action)]
            self.assertEqual(image.size, (512, 32))
            for direction in range(4):
                for frame in range(4):
                    x = direction * 128 + frame * 32
                    self.assertEqual(
                        image.getpixel((x + 1, 1)),
                        (20 + direction * 20, 40, 60 + frame, 255),
                    )
                    self.assertEqual(image.getpixel((x + 2, 2)), (128, 0, 127, 255))
                    self.assertEqual(
                        image.getpixel((x + 3, 3))[3], 0 if direction == 1 else 255
                    )
                    self.assertEqual(image.getpixel((x, 0)), (0, 0, 0, 0))

    def test_person_and_outfit_changes_stay_independent(self):
        _, _, records = self.prepare()
        records = {row["id"]: row for row in records}
        for action in ("idle", "run"):
            first = records["ari-everyday"]["actions"][action]["layerRgbaHashes"]
            outfit = records["ari-stripes"]["actions"][action]["layerRgbaHashes"]
            person = records["bea"]["actions"][action]["layerRgbaHashes"]
            self.assertTrue(
                all(first[k] == outfit[k] for k in ("body", "hair", "eyes"))
            )
            self.assertNotEqual(first["tops"], outfit["tops"])
            self.assertTrue(
                all(first[k] == person[k] for k in ("tops", "bottoms", "shoes"))
            )
            self.assertNotEqual(first["body"], person["body"])

    def test_missing_core_mapping_and_missing_archive_member_are_reported(self):
        name = next(iter(self.records))
        records = dict(self.records)
        del records[name]
        with self.assertRaisesRegex(ValueError, "Missing core source layer"):
            self.prepare(records=records)
        payloads = dict(self.payloads)
        del payloads[name]
        with self.assertRaisesRegex(ValueError, "Missing core source image"):
            self.prepare(payloads=payloads)

    def test_changed_source_image_hash_is_rejected(self):
        records = copy.deepcopy(self.records)
        records[next(iter(records))]["sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "fingerprint"):
            self.prepare(records=records)

    def test_incomplete_source_grid_is_not_silently_padded(self):
        payloads, records = dict(self.payloads), copy.deepcopy(self.records)
        name = next(iter(payloads))
        buffer = BytesIO()
        Image.new("RGBA", (127, 160), "red").save(buffer, format="PNG")
        payloads[name] = buffer.getvalue()
        records[name]["sha256"] = proof.sha(buffer.getvalue())
        with self.assertRaisesRegex(ValueError, "source grid"):
            self.prepare(payloads=payloads, records=records)

    def test_unpinned_archive_is_rejected_before_it_can_be_read_as_images(self):
        self.archive.write_bytes(b"unapproved source")
        with self.assertRaisesRegex(ValueError, "Source differs"):
            proof.prepare(copy.deepcopy(RECIPE), self.archive)

    def test_large_archive_is_rejected_before_loading(self):
        with self.archive.open("wb") as stream:
            stream.truncate(5_000_001)
        with self.assertRaisesRegex(ValueError, "archive size"):
            proof.prepare(copy.deepcopy(RECIPE), self.archive)

    def test_source_colour_mode_is_not_silently_changed(self):
        payloads, records = dict(self.payloads), copy.deepcopy(self.records)
        name = next(iter(payloads))
        buffer = BytesIO()
        Image.new("RGB", (128, 160), "red").save(buffer, format="PNG")
        payloads[name] = buffer.getvalue()
        records[name]["sha256"] = proof.sha(buffer.getvalue())
        with self.assertRaisesRegex(ValueError, "RGBA source"):
            self.prepare(payloads=payloads, records=records)


class CommittedProofTests(unittest.TestCase):
    def test_recipe_and_all_committed_artifact_fingerprints_match(self):
        manifest = json.loads(
            (
                ROOT / "frontend/art/wardrobe-spike/generated/proof.generated.json"
            ).read_text(encoding="utf-8")
        )
        self.assertEqual(
            manifest["recipeSha256"],
            proof.sha((ROOT / "frontend/art/wardrobe-spike/looks.json").read_bytes()),
        )
        for name, record in manifest["outputs"].items():
            path = (ROOT / name).resolve()
            self.assertTrue(path.is_relative_to(ROOT))
            self.assertEqual(
                hashlib.sha256(path.read_bytes()).hexdigest(), record["sha256"], name
            )

    def test_every_committed_native_frame_has_expected_bounds_and_no_clipping(self):
        manifest = json.loads(
            (
                ROOT / "frontend/art/wardrobe-spike/generated/proof.generated.json"
            ).read_text(encoding="utf-8")
        )
        for look in manifest["looks"]:
            for action in look["actions"].values():
                with Image.open(
                    ROOT / "frontend/art/wardrobe-spike/generated" / action["file"]
                ) as image:
                    self.assertEqual(image.size, (512, 32))
                    for index, expected in enumerate(action["frameBounds"]):
                        frame = image.crop((index * 32, 0, (index + 1) * 32, 32))
                        self.assertEqual(
                            list(frame.getchannel("A").getbbox()), expected
                        )
                        self.assertGreater(expected[0], 0)
                        self.assertLess(expected[2], 32)
                        self.assertGreaterEqual(expected[1], 1)

    def test_legacy_character_images_keep_the_phase_1_fingerprints(self):
        baseline = json.loads(
            (ROOT / "docs/issue-5/baseline-inventory.json").read_text(encoding="utf-8")
        )
        self.assertEqual(len(baseline["shipped_pngs"]), 8)
        for name, record in baseline["shipped_pngs"].items():
            self.assertEqual(proof.sha((ROOT / name).read_bytes()), record["sha256"])


if __name__ == "__main__":
    unittest.main()

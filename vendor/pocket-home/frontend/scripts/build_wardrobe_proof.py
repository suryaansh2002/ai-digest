"""Prepare isolated issue #5 Phase 3 proofs with Pillow 13.0.0; no game writes.

Run from the repo root using art/raw/.venv-art/Scripts/python.exe.
The selected free ZIP stays ignored; --check compares all generated artifacts.
"""

import argparse
import io
import json
import zipfile
from pathlib import Path

from audit_bumblebee import ARCHIVE_SHA, COUNTS, ROOT, image_bytes, sha
from PIL import Image, ImageDraw, ImageFont
from PIL import __version__ as pillow_version
from wardrobe_art import assert_changes_within, compose_layers, crop_variant
from wardrobe_art import validate_recipe as validate_appearance_recipe

RECIPE = ROOT / "frontend/art/wardrobe-spike/looks.json"
GENERATED = ROOT / "frontend/art/wardrobe-spike/generated"
REVIEW = ROOT / "docs/issue-5/proofs"
INK, BG, PANEL = "#3A2E4F", "#F3EEFF", "#FFFFFF"
ACTIONS = {"idle": "Idle", "run": "Run"}


def validate_recipe(recipe):
    validate_appearance_recipe(recipe, COUNTS)


def prepare(recipe, archive, stats=None):
    validate_recipe(recipe)
    if archive.stat().st_size > 5_000_000:
        raise ValueError("Unexpected archive size")
    raw = archive.read_bytes()
    if sha(raw) != ARCHIVE_SHA:
        raise ValueError("Source differs from the Phase 2 candidate")
    inventory = json.loads(
        (ROOT / "docs/issue-5/bumblebee/inventory.json").read_text(encoding="utf-8")
    )
    lookup = {
        (v["action"], v["direction"], v["layer"]): (name, v)
        for name, v in inventory["files"].items()
    }
    sheets, components, outputs, evidence = {}, {}, {}, []
    source_hits = 0
    with zipfile.ZipFile(io.BytesIO(raw)) as pack:
        sources = {}
        for look in recipe["looks"]:
            chosen = {
                **look["outfit"],
                "body": look["person"]["skin"],
                "hair": look["person"]["hair"],
                "eyes": look["person"]["eyes"],
            }
            record = {**look, "actions": {}}
            for action, source_action in ACTIONS.items():
                layers = {
                    layer: Image.new("RGBA", (512, 32))
                    for layer in recipe["layerOrder"]
                }
                for direction_i, direction in enumerate(recipe["directions"]):
                    for layer, row in chosen.items():
                        if layer == "eyes" and direction == "up":
                            continue
                        if (source_action, direction, layer) not in lookup:
                            raise ValueError(
                                f"Missing core source layer: {source_action}/{direction}/{layer}"
                            )
                        member, meta = lookup[(source_action, direction, layer)]
                        if member not in sources:
                            try:
                                data = pack.read(member)
                            except KeyError as error:
                                raise ValueError(
                                    f"Missing core source image: {member}"
                                ) from error
                            if sha(data) != meta["sha256"]:
                                raise ValueError(
                                    f"Source fingerprint changed: {member}"
                                )
                            with Image.open(io.BytesIO(data)) as source:
                                if source.mode != "RGBA":
                                    raise ValueError(
                                        f"Expected RGBA source image: {member}"
                                    )
                                sources[member] = source.copy()
                        else:
                            source_hits += 1
                        strip = crop_variant(sources[member], row)
                        layers[layer].paste(strip, (direction_i * 128, 0))
                composite = compose_layers(layers, recipe["layerOrder"])
                path = GENERATED / f"{look['id']}-{action}.png"
                data = image_bytes(composite)
                outputs[path] = data
                sheets[(look["id"], action)] = composite
                components[(look["id"], action)] = layers
                boxes = [
                    composite.crop((f * 32, 0, f * 32 + 32, 32))
                    .getchannel("A")
                    .getbbox()
                    for f in range(16)
                ]
                if not all(boxes):
                    raise ValueError("Unexpected empty composed frame")
                record["actions"][action] = {
                    "file": path.name,
                    "sha256": sha(data),
                    "bytes": len(data),
                    "frameBounds": boxes,
                    "layerRgbaHashes": {
                        layer: sha(im.tobytes()) for layer, im in layers.items()
                    },
                }
            evidence.append(record)
    for action in ACTIONS:
        first = recipe["outfitCheck"][0]
        for other in recipe["outfitCheck"][1:]:
            before, after = components[(first, action)], components[(other, action)]
            if any(
                before[layer].tobytes() != after[layer].tobytes()
                for layer in ("body", "hair", "eyes")
            ):
                raise ValueError("An outfit edit changed person layers")
            masks = [
                variant[layer].getchannel("A")
                for variant in (before, after)
                for layer in ("tops", "bottoms", "shoes")
            ]
            assert_changes_within(
                sheets[(first, action)], sheets[(other, action)], masks
            )
        first = recipe["personCheck"][0]
        for other in recipe["personCheck"][1:]:
            if any(
                components[(first, action)][layer].tobytes()
                != components[(other, action)][layer].tobytes()
                for layer in ("tops", "bottoms", "shoes")
            ):
                raise ValueError("A person edit changed outfit layers")
    if stats is not None:
        stats.update(
            decodedSourceSheets=len(sources),
            sourceCacheHits=source_hits,
            decodedSourceRgbaBytes=sum(
                im.width * im.height * 4 for im in sources.values()
            ),
            preparedRgbaBytes=sum(im.width * im.height * 4 for im in sheets.values()),
            encodedPngBytes=sum(len(data) for data in outputs.values()),
        )
    return sheets, outputs, evidence


def cell(sheet, direction, frame=0):
    x = (direction * 4 + frame) * 32
    return sheet.crop((x, 0, x + 32, 32))


def stamp(board, image, x, y, scale=1):
    resized = image.resize(
        (image.width * scale, image.height * scale), Image.Resampling.NEAREST
    )
    board.paste(resized, (x, y), resized)


def review_images(recipe, sheets):
    font, small = ImageFont.load_default(size=18), ImageFont.load_default(size=12)
    looks = Image.new("RGB", (1120, 880), BG)
    draw = ImageDraw.Draw(looks)
    draw.text(
        (20, 14),
        "Phase 3: composed Bumblebee looks | native 1x + four directions at 3x",
        fill=INK,
        font=font,
    )
    draw.text(
        (20, 42),
        "No production registration. Sample names/rows are review choices, not new account identities.",
        fill=INK,
        font=small,
    )
    for index, look in enumerate(recipe["looks"]):
        x, y = 16 + index % 2 * 552, 75 + index // 2 * 198
        draw.rectangle((x, y, x + 536, y + 184), fill=PANEL)
        draw.text((x + 10, y + 8), look["name"], fill=INK, font=font)
        draw.text(
            (x + 10, y + 32),
            f"Person: {look['person']} / Outfit: {look['outfit']}",
            fill=INK,
            font=small,
        )
        stamp(looks, cell(sheets[(look["id"], "idle")], 3), x + 12, y + 113)
        draw.text((x + 10, y + 153), "1x", fill=INK, font=small)
        for direction_i, direction in enumerate(recipe["directions"]):
            sx = x + 83 + direction_i * 110
            stamp(looks, cell(sheets[(look["id"], "idle")], direction_i), sx, y + 52, 3)
            draw.text((sx + 17, y + 153), direction, fill=INK, font=small)
    comparison = Image.new("RGB", (1100, 465), BG)
    draw = ImageDraw.Draw(comparison)
    draw.text(
        (20, 12),
        "Same feet line, same pixel scale | current characters and native Bumblebee",
        fill=INK,
        font=font,
    )
    draw.text(
        (20, 40),
        "Bumblebee is taller. No cropping, stretching or automatic size matching is applied.",
        fill=INK,
        font=small,
    )
    baseline = json.loads(
        (ROOT / "docs/issue-5/baseline-inventory.json").read_text(encoding="utf-8")
    )
    references = []
    for name, file in (
        ("Luke", "GuyBlonde"),
        ("Max", "GuyBrunette"),
        ("Chloe", "GirlBlonde"),
        ("Ella", "GirlBrunette"),
    ):
        relative = f"frontend/public/assets/limezu/characters/{file}_idle_anim.png"
        data = (ROOT / relative).read_bytes()
        if sha(data) != baseline["shipped_pngs"][relative]["sha256"]:
            raise ValueError("Legacy reference changed from the Phase 1 baseline")
        source = Image.open(io.BytesIO(data)).convert("RGBA")
        references.append((name, source.crop((288, 0, 304, 32))))
    references += [
        (look["name"], cell(sheets[(look["id"], "idle")], 3))
        for look in recipe["looks"][:2]
    ]
    for index, (name, image) in enumerate(references):
        x = 24 + index * 180
        draw.text((x, 95), name, fill=INK, font=font)
        stamp(comparison, image, x + 45, 230 - image.height)
        draw.line((x + 18, 231, x + 142, 231), fill="#E8527A")
        stamp(comparison, image, x + 20, 370 - image.height * 3, 3)
        draw.line((x + 18, 371, x + 142, 371), fill="#E8527A")
    draw.text(
        (24, 410),
        "Upper row: native 1x. Lower row: picker 3x. Pink line: frame bottom, not a collision box.",
        fill=INK,
        font=small,
    )
    frames = []
    for tick in range(24):
        board = Image.new("RGB", (970, 970), BG)
        painter = ImageDraw.Draw(board)
        painter.text(
            (16, 12),
            "All sample looks | idle 4 fps / run 8 fps | source artwork unchanged",
            fill=INK,
            font=font,
        )
        painter.text(
            (16, 39),
            "Offline playback at 2x. Timing is an audition, not authored FPS or a game-performance result.",
            fill=INK,
            font=small,
        )
        for row, look in enumerate(recipe["looks"]):
            y = 84 + row * 110
            painter.text((16, y + 22), look["name"], fill=INK, font=small)
            for direction in range(4):
                x = 205 + direction * 185
                painter.text(
                    (x, y - 5), recipe["directions"][direction], fill=INK, font=small
                )
                stamp(
                    board,
                    cell(sheets[(look["id"], "idle")], direction, tick // 6),
                    x,
                    y + 13,
                    2,
                )
                stamp(
                    board,
                    cell(sheets[(look["id"], "run")], direction, tick // 3 % 4),
                    x + 75,
                    y + 13,
                    2,
                )
                painter.text((x, y + 80), "idle       run", fill=INK, font=small)
        frames.append(board)
    stream = io.BytesIO()
    frames[0].save(
        stream,
        format="GIF",
        save_all=True,
        append_images=frames[1:],
        duration=[40, 40, 40, 40, 40, 50] * 4,
        loop=0,
        optimize=False,
    )
    return {
        REVIEW / "looks.png": image_bytes(looks),
        REVIEW / "legacy-comparison.png": image_bytes(comparison),
        REVIEW / "motion.gif": stream.getvalue(),
    }


def build(archive):
    if pillow_version != "13.0.0":
        raise ValueError("Use the pinned Pillow 13.0.0 art environment")
    recipe = json.loads(RECIPE.read_text(encoding="utf-8"))
    validate_recipe(recipe)
    sheets, outputs, evidence = prepare(recipe, archive)
    outputs.update(review_images(recipe, sheets))
    manifest = {
        "schemaVersion": 1,
        "reviewOnly": True,
        "archiveSha256": ARCHIVE_SHA,
        "recipeSha256": sha(RECIPE.read_bytes()),
        "frameWidth": 32,
        "frameHeight": 32,
        "framesPerDirection": 4,
        "directions": recipe["directions"],
        "auditionFps": recipe["auditionFps"],
        "layerOrder": recipe["layerOrder"],
        "looks": evidence,
        "outfitCheck": recipe["outfitCheck"],
        "personCheck": recipe["personCheck"],
        "checks": {
            "personLayersUnchangedByOutfit": True,
            "outfitLayersUnchangedByPerson": True,
            "outfitChangesStayInsideClothingPixels": True,
        },
        "outputs": {
            p.relative_to(ROOT).as_posix(): {"sha256": sha(data), "bytes": len(data)}
            for p, data in outputs.items()
        },
    }
    outputs[GENERATED / "proof.generated.json"] = (
        json.dumps(manifest, indent=2) + "\n"
    ).encode("utf-8")
    return outputs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--archive",
        type=Path,
        default=ROOT
        / "art/raw/issue-5-research/bumblebee-customizable-character-pack.zip",
    )
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    artifacts = build(args.archive)
    for path, data in artifacts.items():
        if args.check:
            if not path.is_file() or path.read_bytes() != data:
                raise SystemExit(f"Missing or changed proof: {path}")
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
    print(
        f"{'Verified' if args.check else 'Wrote'} {len(artifacts)} review-only proof files; game assets untouched."
    )


if __name__ == "__main__":
    main()

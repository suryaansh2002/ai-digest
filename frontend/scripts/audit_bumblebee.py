"""Inventory the approved Phase 2 candidate without installing game artwork.

Use the pinned Pillow 13.0.0 art environment from the repository root.
Add --check to compare the report and contact sheets without writing files.
Reads the original free ZIP in memory; never extracts or executes its contents.
"""

import argparse
import hashlib
import io
import json
import re
import zipfile
from pathlib import Path, PurePosixPath

from PIL import Image, ImageDraw, ImageFont
from PIL import __version__ as pillow_version

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs/issue-5/bumblebee"
ARCHIVE_SHA = "06520a1bee81f59742d440ba157df0e2988582642da4a5ea5ae23be563680f01"
NOTICE_SHA = "1a2425e266ac252e06e0bed5d3a4e3930128953d2a773b79b3b467aed8db3e34"
PREFIX = "32x32 Customizable Character Pack/"
SOURCE = "https://ordinary-bumblebee.itch.io/customizable-character-pack"
CORE = ("Idle", "Walk", "Run")
DIRECTIONS = {"Right": "right", "Back": "up", "Left": "left", "Front": "down"}
COUNTS = {"body": 5, "hair": 25, "eyes": 4, "tops": 29, "bottoms": 14, "shoes": 10}
FRAMES = {
    "Idle": 4,
    "Walk": 4,
    "Run": 4,
    "Hurt": 3,
    "Interact": 3,
    "Jump": 3,
    "Punch": 5,
    "Sword": 5,
}
INK, BG, PANEL = "#3A2E4F", "#F3EEFF", "#FFFFFF"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def image_bytes(image):
    stream = io.BytesIO()
    image.save(stream, format="PNG")
    return stream.getvalue()


def checkerboard(image, left, top, size):
    draw = ImageDraw.Draw(image)
    for y in range(0, size, 8):
        for x in range(0, size, 8):
            colour = "#C9C2D9" if (x // 8 + y // 8) % 2 else "#DDD7E8"
            draw.rectangle((left + x, top + y, left + x + 7, top + y + 7), fill=colour)


def layer_for(group, filename):
    if group in ("Character", "Hair", "Eyes", "Swords"):
        return {"Character": "body", "Hair": "hair", "Eyes": "eyes", "Swords": "sword"}[
            group
        ]
    for token, layer in (
        ("Bottoms", "bottoms"),
        ("Shoes", "shoes"),
        ("Tops", "tops"),
        ("Top", "tops"),
    ):
        if filename.startswith(f"Clothing_{token}_"):
            return layer
    # Do not silently assume that the Sword action's "Short" file means shoes.
    return "unresolved_clothing"


def inspect_sheet(data):
    with Image.open(io.BytesIO(data)) as source:
        if source.mode != "RGBA" or source.width % 32 or source.height % 32:
            raise ValueError("Expected RGBA sheets on a 32x32 grid")
        image = source.copy()
    boxes, empty = [], []
    columns, rows = image.width // 32, image.height // 32
    for row in range(rows):
        for frame in range(columns):
            cell = image.crop((frame * 32, row * 32, frame * 32 + 32, row * 32 + 32))
            box = cell.getchannel("A").getbbox()
            if box:
                boxes.append(box)
            else:
                empty.append({"row": row, "frame": frame})
    if not boxes:
        raise ValueError("Unexpected wholly empty sheet")
    return image, {
        "sha256": sha(data),
        "bytes": len(data),
        "size": list(image.size),
        "rows": rows,
        "frames": columns,
        "empty_cells": empty,
        "cell_union_bbox": [
            min(b[0] for b in boxes),
            min(b[1] for b in boxes),
            max(b[2] for b in boxes),
            max(b[3] for b in boxes),
        ],
        "max_visible_width": max(b[2] - b[0] for b in boxes),
        "max_visible_height": max(b[3] - b[1] for b in boxes),
    }


def build(archive):
    if pillow_version != "13.0.0":
        raise ValueError("Use the existing art environment with Pillow 13.0.0")
    if archive.stat().st_size > 5_000_000:
        raise ValueError("Unexpected archive size")
    raw = archive.read_bytes()
    if sha(raw) != ARCHIVE_SHA:
        raise ValueError("Archive differs from the inspected free download")
    entries, images, lookup = {}, {}, {}
    hair_alpha_differences = []
    body_palettes_share_alpha = True
    with zipfile.ZipFile(io.BytesIO(raw)) as pack:
        members = pack.infolist()
        if (
            len({m.filename for m in members}) != len(members)
            or sum(m.file_size for m in members) > 20_000_000
        ):
            raise ValueError("Duplicate names or unexpected archive expansion")
        notice = pack.read(PREFIX + "License_CC0.txt")
        if sha(notice) != NOTICE_SHA:
            raise ValueError("Embedded notice differs from the inspected CC0 notice")
        for member in members:
            path = PurePosixPath(member.filename)
            if path.is_absolute() or ".." in path.parts or "\\" in member.filename:
                raise ValueError("Unexpected archive path")
            if member.is_dir() or member.filename == PREFIX + "License_CC0.txt":
                continue
            if path.suffix != ".png":
                raise ValueError("Unexpected non-image input; no contents executed")
            _, action, group, filename = path.parts
            match = re.search(r"_(Right|Back|Left|Front)-Sheet\.png$", filename)
            if action not in FRAMES or not match:
                raise ValueError(f"Unexpected action/direction: {path}")
            direction = DIRECTIONS[match[1]]
            layer = layer_for(group, filename)
            image, record = inspect_sheet(pack.read(member))
            if record["frames"] != FRAMES[action]:
                raise ValueError(f"Unexpected frame count: {path}")
            record.update(action=action, direction=direction, layer=layer)
            entries[member.filename] = record
            images[member.filename] = image
            key = (action, direction, layer)
            if key in lookup:
                raise ValueError(f"Duplicate action/direction/layer: {key}")
            lookup[key] = member.filename
        for action in CORE:
            for direction in DIRECTIONS.values():
                for layer, rows in COUNTS.items():
                    if layer == "eyes" and direction == "up":
                        if (action, direction, layer) in lookup:
                            raise ValueError("Unexpected back-facing eye layer")
                        continue
                    record = entries[lookup[(action, direction, layer)]]
                    if record["rows"] != rows or record["empty_cells"]:
                        raise ValueError(
                            f"Core layer needs review: {action}/{direction}/{layer}"
                        )
                    image = images[lookup[(action, direction, layer)]]
                    if layer == "body":
                        reference = (
                            image.crop((0, 0, image.width, 32))
                            .getchannel("A")
                            .tobytes()
                        )
                        body_palettes_share_alpha &= all(
                            image.crop((0, row * 32, image.width, (row + 1) * 32))
                            .getchannel("A")
                            .tobytes()
                            == reference
                            for row in range(rows)
                        )
                    if layer == "hair":
                        for style in range(5):
                            first = style * 5
                            reference = (
                                image.crop(
                                    (0, first * 32, image.width, (first + 1) * 32)
                                )
                                .getchannel("A")
                                .tobytes()
                            )
                            for row in range(first + 1, first + 5):
                                other = (
                                    image.crop(
                                        (0, row * 32, image.width, (row + 1) * 32)
                                    )
                                    .getchannel("A")
                                    .tobytes()
                                )
                                differences = sum(
                                    a != b for a, b in zip(reference, other)
                                )
                                if differences:
                                    hair_alpha_differences.append(
                                        {
                                            "file": lookup[(action, direction, layer)],
                                            "reference_row": first,
                                            "row": row,
                                            "different_alpha_pixels": differences,
                                        }
                                    )

    font, small = ImageFont.load_default(size=17), ImageFont.load_default(size=12)
    options = Image.new("RGB", (1000, 1690), BG)
    draw = ImageDraw.Draw(options)
    draw.text(
        (18, 12),
        "Bumblebee source inventory | front idle, frame 0 only",
        fill=INK,
        font=font,
    )
    draw.text(
        (18, 40),
        "Each numbered tile is one uncombined 32x32 source cell at 2x. Numbers are zero-based rows.",
        fill=INK,
        font=small,
    )
    for index, (layer, rows) in enumerate(COUNTS.items()):
        left, top = 18 + index % 3 * 328, 78 + index // 3 * 790
        draw.rectangle((left, top, left + 312, top + 760), fill=PANEL)
        draw.text((left + 8, top + 8), f"{layer}: {rows} rows", fill=INK, font=font)
        source = images[lookup[("Idle", "down", layer)]]
        for row in range(rows):
            x, y = left + 8 + row % 4 * 76, top + 38 + row // 4 * 88
            cell = source.crop((0, row * 32, 32, row * 32 + 32))
            cell = cell.resize((64, 64), Image.Resampling.NEAREST)
            checkerboard(options, x, y, 64)
            options.paste(cell, (x, y), cell)
            draw.text((x + 24, y + 66), str(row), fill=INK, font=small)
    # This sheet inventories source frames; composing outfits is Phase 3.
    directions = Image.new("RGB", (1020, 555), BG)
    draw = ImageDraw.Draw(directions)
    draw.text(
        (18, 12),
        "Body row 0 | all core frames at 1x, first frame also at 2x",
        fill=INK,
        font=font,
    )
    draw.text(
        (18, 39),
        "Separate files map Right / Back / Left / Front to right / up / left / down. No retiming applied.",
        fill=INK,
        font=small,
    )
    for row, action in enumerate(CORE):
        top = 75 + row * 153
        draw.text((18, top), action, fill=INK, font=font)
        for col, direction in enumerate(DIRECTIONS.values()):
            left = 105 + col * 225
            draw.text((left, top), direction, fill=INK, font=small)
            source = images[lookup[(action, direction, "body")]]
            strip = source.crop((0, 0, source.width, 32))
            directions.paste(strip, (left, top + 28), strip)
            enlarged = source.crop((0, 0, 32, 32)).resize(
                (64, 64), Image.Resampling.NEAREST
            )
            directions.paste(enlarged, (left, top + 65), enlarged)
    artifacts = {
        "source-options.png": image_bytes(options),
        "core-directions.png": image_bytes(directions),
        "License_CC0.txt": notice,
    }
    inventory = {
        "source": SOURCE,
        "checked_on": "2026-11-05",
        "pillow": pillow_version,
        "archive": {
            "original_filename": "32x32 Customizable Character Pack.zip",
            "sha256": sha(raw),
            "bytes": len(raw),
            "zip_entries": len(members),
            "uncompressed_bytes": sum(m.file_size for m in members),
        },
        "notice": {"member": PREFIX + "License_CC0.txt", "sha256": sha(notice)},
        "frame_size": [32, 32],
        "direction_map": DIRECTIONS,
        "source_row_counts": COUNTS,
        "source_fps": None,
        "core_body_palettes_share_alpha": body_palettes_share_alpha,
        "core_hair_palette_alpha_differences": hair_alpha_differences,
        "png_count": len(entries),
        "source_rgba_bytes_estimate": sum(
            r["size"][0] * r["size"][1] * 4 for r in entries.values()
        ),
        "files": entries,
        "review_outputs": {
            name: {"sha256": sha(data), "bytes": len(data)}
            for name, data in artifacts.items()
        },
    }
    artifacts["inventory.json"] = (json.dumps(inventory, indent=2) + "\n").encode(
        "utf-8"
    )
    return artifacts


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
    if not args.check:
        OUT.mkdir(parents=True, exist_ok=True)
    for name, data in artifacts.items():
        target = OUT / name
        if args.check:
            if not target.is_file() or target.read_bytes() != data:
                raise SystemExit(f"Missing or changed audit artifact: {target}")
        else:
            target.write_bytes(data)
    print(
        f"{'Verified' if args.check else 'Wrote'} {len(artifacts)} candidate audit artifacts; game assets untouched."
    )


if __name__ == "__main__":
    main()

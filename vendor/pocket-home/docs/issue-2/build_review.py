"""Build Phase 1 review pictures, not production game assets.

From the repository root: python docs/issue-2/build_review.py
Add --expanded for the additional coin-shop review boards.
Requires Pillow and the original ZIPs listed in manifest.json under
art/raw/issue-2-research/. No downloads, servers or database access.
"""

import argparse
import hashlib
import json
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
RAW = ROOT / "art/raw/issue-2-research"
SCALE = 3


def read_image(source, member):
    if source["archive"] is None:
        data = (ROOT / member).read_bytes()
    else:
        path = RAW / source["archive"]
        if not path.is_file():
            raise ValueError(
                f"Missing {path}; obtain the free original pack listed in manifest.json"
            )
        if hashlib.sha256(path.read_bytes()).hexdigest() != source["sha256"]:
            raise ValueError(f"Source archive changed: {path}")
        with ZipFile(path) as archive:
            data = archive.read(member)
    expected = source.get("files_sha256", {}).get(member)
    if expected and hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"Source image changed: {member}")
    return Image.open(BytesIO(data)).convert("RGBA")


def crop_image(manifest, sprite, key):
    image = read_image(manifest["sources"][sprite["source"]], sprite["file"])
    sx, sy, w, h = sprite["crop"]
    if (
        min(sx, sy) < 0
        or min(w, h) <= 0
        or sx + w > image.width
        or sy + h > image.height
    ):
        raise ValueError(f"Crop outside source: {key}")
    crop = image.crop((sx, sy, sx + w, sy + h))
    if not crop.getchannel("A").getbbox():
        raise ValueError(f"Empty sprite: {key}")
    return crop


def item_image(manifest, item):
    """Review a baked counter/appliance as one piece, with no tabletop system."""
    if "layers" not in item:
        return crop_image(manifest, item, item["key"])
    width, height = item["canvas"]
    if min(width, height) <= 0:
        raise ValueError(f"Invalid review canvas: {item['key']}")
    image = Image.new("RGBA", (width, height))
    for layer in item["layers"]:
        crop = crop_image(manifest, layer, item["key"])
        x, y = layer["at"]
        if min(x, y) < 0 or x + crop.width > width or y + crop.height > height:
            raise ValueError(f"Layer outside review canvas: {item['key']}")
        image.alpha_composite(crop, (x, y))
    return image


def font(size):
    return ImageFont.load_default(size=size)


def contact_sheet(manifest, output="contact-sheet.png"):
    groups = manifest["groups"]
    image_height = manifest.get("image_height", 170)
    row_height = image_height + 70
    rows = sum((len(g["items"]) + 3) // 4 for g in groups)
    footer = manifest.get("review_credits", [])
    height = 105 + rows * row_height + len(groups) * 44 + 40 + 20 * len(footer)
    sheet = Image.new("RGB", (1120, height), "#f3eee4")
    draw = ImageDraw.Draw(sheet)
    draw.text(
        (24, 16),
        manifest.get("review_title", "Issue #2: Phase 1 artwork review"),
        font=font(26),
        fill="#292637",
    )
    draw.text(
        (24, 52),
        manifest.get(
            "review_subtitle",
            "All sprites at 3x nearest-neighbour scale. Prices and footprints are proposals.",
        ),
        font=font(16),
        fill="#514b62",
    )
    draw.text(
        (24, 76),
        manifest.get(
            "review_note", "Review only: these new items are not yet in the game."
        ),
        font=font(16),
        fill="#514b62",
    )
    y = 105
    count = 0
    for group in groups:
        draw.text((24, y + 8), group["title"], font=font(21), fill="#292637")
        y += 44
        for index, item in enumerate(group["items"]):
            x = 24 + (index % 4) * 274
            top = y + (index // 4) * row_height
            draw.rounded_rectangle(
                (x, top, x + 260, top + image_height + 55), radius=6, fill="#e6decd"
            )
            crop = item_image(manifest, item)
            w, h = crop.size
            crop = crop.resize((w * SCALE, h * SCALE), Image.Resampling.NEAREST)
            if crop.height > image_height or crop.width > 240:
                raise ValueError(f"Sprite does not fit its review card: {item['key']}")
            sheet.paste(
                crop,
                (x + (260 - crop.width) // 2, top + image_height - crop.height),
                crop,
            )
            draw.text(
                (x + 10, top + image_height + 5),
                item["label"],
                font=font(16),
                fill="#292637",
            )
            draw.text(
                (x + 10, top + image_height + 28),
                item["note"],
                font=font(13),
                fill="#514b62",
            )
            count += 1
        y += ((len(group["items"]) + 3) // 4) * row_height
    for line in footer:
        draw.text((24, y + 16), line, font=font(12), fill="#514b62")
        y += 20
    sheet.save(HERE / output, optimize=True)
    return count


def theme_sheet(manifest):
    source = manifest["sources"]["existing"]
    image = read_image(source, "frontend/public/assets/limezu/room_builder.png")
    sheet = Image.new("RGB", (1120, 420), "#f3eee4")
    draw = ImageDraw.Draw(sheet)
    draw.text(
        (24, 16), "Suggested floor and wall pairings", font=font(26), fill="#292637"
    )
    draw.text(
        (24, 54),
        "Existing tiles; review swatches, not screenshots or saved per-room themes.",
        font=font(16),
        fill="#514b62",
    )
    for index, pairing in enumerate(manifest["theme_pairings"]):
        preview = Image.new("RGBA", (80, 80))
        for y in range(5):
            for x in range(5):
                if y < 3:
                    col = 5 if y == 1 else 8
                    row = pairing["wall_row"] + (1 if y == 2 else 0)
                else:
                    col = 11 + x % 3
                    row = pairing["floor_row"] + y % 2
                tile = image.crop((col * 16, row * 16, col * 16 + 16, row * 16 + 16))
                preview.paste(tile, (x * 16, y * 16))
        preview = preview.resize((240, 240), Image.Resampling.NEAREST)
        left = 24 + index * 274
        sheet.paste(preview, (left, 92), preview)
        draw.text((left, 344), pairing["room"], font=font(20), fill="#292637")
        draw.text((left, 372), pairing["wall_name"], font=font(14), fill="#514b62")
        draw.text((left, 393), pairing["floor_name"], font=font(14), fill="#514b62")
    sheet.save(HERE / "theme-pairings.png", optimize=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expanded", action="store_true")
    args = parser.parse_args()
    manifest = json.loads((HERE / "manifest.json").read_text(encoding="utf-8"))
    for name, expected in manifest["committed_asset_sha256"].items():
        if hashlib.sha256((ROOT / name).read_bytes()).hexdigest() != expected:
            raise ValueError(f"Committed reference image changed: {name}")
    if args.expanded:
        expanded = json.loads((HERE / "expanded.json").read_text(encoding="utf-8"))
        count = 0
        for group in expanded["groups"]:
            review = {
                **manifest,
                "groups": [group],
                "image_height": 240,
                "review_title": group["review_title"],
                "review_subtitle": "Free source artwork. Optional coin purchases; prices and footprints are proposals.",
                "review_note": "All sprites at 3x. Pick by ID (for example K01). These are not starter grants.",
                "review_credits": expanded.get("review_credits", []),
            }
            count += contact_sheet(review, group["output"])
        print(
            f"Validated {count} additional crops; wrote {len(expanded['groups'])} review boards"
        )
        return
    count = contact_sheet(manifest)
    theme_sheet(manifest)
    print(
        f"Validated {count} non-empty sprite crops; wrote contact-sheet.png and theme-pairings.png"
    )


if __name__ == "__main__":
    main()

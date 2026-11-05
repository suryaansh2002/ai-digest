"""Reproduce a native-art contact sheet; never changes production sprites/catalogue.

Uses the already-downloaded ignored pack, Pillow 12.3.0 and the cached licence.
From repo root: python docs/issue-3/build_facing_review.py [--check]
"""

import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from zipfile import ZipFile

from PIL import Image, ImageDraw, ImageFont, __version__


ROOT = Path(__file__).resolve().parents[2]
REVIEW = Path(__file__).resolve().parent


def render() -> bytes:
    if __version__ != "12.3.0":
        raise ValueError("Review tooling uses Pillow 12.3.0; production art exporter stays on 13.0.0")
    manifest = json.loads((REVIEW / "facing-candidates.json").read_text(encoding="utf-8"))
    source = manifest["source"]
    archive = ROOT / "art/raw/issue-2-research" / source["archive"]
    if sha256(archive.read_bytes()).hexdigest() != source["archive_sha256"]:
        raise ValueError("Source archive fingerprint changed")
    if not (ROOT / source["permission_record"]).is_file():
        raise ValueError("Missing source permission record")
    with ZipFile(archive) as pack:
        sheet = Image.open(BytesIO(pack.read(source["file"]))).convert("RGBA")
    prepared = json.loads((ROOT / "frontend/src/game/roomArt.generated.json").read_text())
    recipe = json.loads((ROOT / "frontend/art/room-furniture.json").read_text())
    original = {item["key"]: item for item in recipe["items"]}
    atlas = Image.open(ROOT / "frontend/public/assets/rooms/furniture.png").convert("RGBA")
    out = Image.new("RGB", (1000, 650), "#f3eadb")
    draw = ImageDraw.Draw(out)
    font = ImageFont.load_default(size=15)
    title_font = ImageFont.load_default(size=20)
    draw.text((20, 14), "Issue #3: native sofa views - proposed starter set", font=title_font, fill="#302d3c")
    draw.text((20, 44), "Bitglow LRK v1.1 | no rotated or mirrored bitmap | same owned item", font=font, fill="#514954")
    for row, item in enumerate(manifest["items"]):
        base = next(view for view in item["views"] if view["rotation"] == 0)
        if base["crop"] != original[item["key"]]["crop"]:
            raise ValueError("Base crop differs from the existing production recipe")
        frame = prepared["frames"][item["key"]]
        x, y, w, h = base["crop"]
        actual = atlas.crop((frame["x"], frame["y"], frame["x"] + frame["w"], frame["y"] + frame["h"]))
        if sheet.crop((x, y, x + w, y + h)).tobytes() != actual.tobytes():
            raise ValueError("Base pixels differ from the committed atlas")
        top = 90 + row * 270
        draw.text((20, top), f'{item["name"]} ({item["key"]})', font=font, fill="#302d3c")
        if [v["rotation"] for v in item["views"]] != [0, 90, 180, 270]:
            raise ValueError("Expected four ordered native views")
        for col, view in enumerate(item["views"]):
            left = 20 + col * 245
            x, y, w, h = view["crop"]
            if min(x, y) < 0 or min(w, h) <= 0 or x + w > sheet.width or y + h > sheet.height:
                raise ValueError("Native crop is out of bounds")
            fp = item["base_footprint"][::-1] if view["rotation"] in (90, 270) else item["base_footprint"]
            if [w, h] != [n * 16 for n in fp]:
                raise ValueError("Sofa native view and tile footprint disagree")
            draw.text((left, top + 28), f'{view["rotation"]} deg | footprint {fp[0]} x {fp[1]}', font=font, fill="#302d3c")
            draw.text((left, top + 49), f'crop: {x}, {y}, {w}, {h}', font=font, fill="#514954")
            crop = sheet.crop((x, y, x + w, y + h)).resize((w * 3, h * 3), Image.Resampling.NEAREST)
            out.paste(crop, (left + 25, top + 83), crop)
    draw.text((20, 628), "Source permission: docs/issue-2/licenses/bitglow.txt | crops enlarged 3x for review only", font=font, fill="#514954")
    result = BytesIO()
    out.save(result, format="PNG")
    return result.getvalue()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    target = REVIEW / "sofa-facing-review.png"
    data = render()
    if args.check:
        if not target.is_file() or target.read_bytes() != data:
            raise ValueError("Review sheet is stale; rebuild it")
        print("Native facing review is reproducible; source hash and both production base crops match")
    else:
        target.write_bytes(data)
        print(target.relative_to(ROOT))


if __name__ == "__main__":
    main()

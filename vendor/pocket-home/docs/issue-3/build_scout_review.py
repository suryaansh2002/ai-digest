"""Build the additional native-facing contact sheet from pinned existing packs.

Review tooling only; Pillow 12.3.0. No artwork is transformed into another angle.
"""

import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from zipfile import ZipFile

from PIL import Image, ImageDraw, ImageFont, __version__

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent


def render() -> bytes:
    if __version__ != "12.3.0":
        raise ValueError("Use the existing Pillow 12.3.0 review environment")
    manifest = json.loads((HERE / "scout-facing-candidates.json").read_text())
    recipe = json.loads((ROOT / "frontend/art/room-furniture.json").read_text())
    original = {item["key"]: item for item in recipe["items"]}
    metadata = json.loads((ROOT / "frontend/src/game/roomArt.generated.json").read_text())
    atlas = Image.open(ROOT / "frontend/public/assets/rooms/furniture.png").convert("RGBA")
    sheets = {}
    for item in manifest["items"]:
        identity = (item["source"], item["file"])
        if identity in sheets:
            continue
        source = manifest["sources"][item["source"]]
        if not (ROOT / source["permission_record"]).is_file():
            raise ValueError("Missing permission record")
        if source.get("location") == "repository":
            data = (ROOT / source["file"]).read_bytes()
            if sha256(data).hexdigest() != source["sha256"]:
                raise ValueError("Original sheet fingerprint changed")
        else:
            pack = ROOT / "art/raw/issue-2-research" / source["archive"]
            if sha256(pack.read_bytes()).hexdigest() != source["sha256"]:
                raise ValueError("Source archive fingerprint changed")
            with ZipFile(pack) as archive:
                data = archive.read(item["file"])
        sheets[identity] = Image.open(BytesIO(data)).convert("RGBA")
    rows = (len(manifest["items"]) + 2) // 3
    out = Image.new("RGB", (1120, 100 + rows * 270 + 50), "#f3eadb")
    draw = ImageDraw.Draw(out)
    font = ImageFont.load_default(size=14)
    tiny = ImageFont.load_default(size=10)
    draw.text((16, 16), f"Additional native views: {len(manifest['items'])} existing furniture types", fill="#302d3c", font=ImageFont.load_default(size=24))
    draw.text((16, 52), "Scouting candidates, not yet registered | angles identify native drawings | Flip still mirrors the selected drawing", fill="#514954", font=font)
    for index, item in enumerate(manifest["items"]):
        left = 14 + index % 3 * 370
        top = 100 + index // 3 * 270
        draw.rounded_rectangle((left, top, left + 356, top + 256), radius=8, fill="#fff9ef", outline="#aa9c9e")
        draw.text((left + 10, top + 8), item["name"], fill="#302d3c", font=font)
        fp = item["base_footprint"]
        draw.text((left + 10, top + 31), f'{item["key"]} | base {fp["w"]}x{fp["h"]}', fill="#514954", font=tiny)
        sheet = sheets[(item["source"], item["file"])]
        cursor = left + 10
        for view in item["views"]:
            x, y, w, h = view["crop"]
            if min(x, y) < 0 or min(w, h) <= 0 or x + w > sheet.width or y + h > sheet.height:
                raise ValueError(f'Out-of-bounds crop: {item["key"]}')
            crop = sheet.crop((x, y, x + w, y + h))
            if crop.getbbox() is None:
                raise ValueError("Empty native view")
            if view["rotation"] == 0 and item["key"] in original:
                if view["crop"] != original[item["key"]]["crop"]:
                    raise ValueError("Existing base crop changed")
                frame = metadata["frames"][item["key"]]
                base = atlas.crop((frame["x"], frame["y"], frame["x"] + frame["w"], frame["y"] + frame["h"]))
                if crop.size != base.size or crop.tobytes() != base.tobytes():
                    raise ValueError("Current production pixels changed")
            draw.text((cursor, top + 54), f'{view["rotation"]} deg', fill="#302d3c", font=tiny)
            draw.text((cursor, top + 69), f'{x},{y},{w},{h}', fill="#514954", font=tiny)
            preview = crop.resize((w * 3, h * 3), Image.Resampling.NEAREST)
            out.paste(preview, (cursor, top + 92), preview)
            cursor += max(w * 3, 54) + 14
        draw.text((left + 10, top + 238), "LimeZu (existing non-commercial terms)" if item["source"] == "existing" else "Bitglow LRK v1.1 (existing project licence)", fill="#514954", font=tiny)
    draw.text((16, out.height - 32), "Sources, exact crops and limitations: docs/issue-3/scout-facing-candidates.json | no new shop entries or price changes", fill="#514954", font=font)
    data = BytesIO()
    out.save(data, format="PNG")
    return data.getvalue()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    target = HERE / "scout-facing-review.png"
    data = render()
    if args.check:
        if not target.is_file() or target.read_bytes() != data:
            raise ValueError("Scouting review is stale")
        print("Candidate source hashes, base pixels and review image verified")
    else:
        target.write_bytes(data)
        print(target.relative_to(ROOT))


if __name__ == "__main__":
    main()

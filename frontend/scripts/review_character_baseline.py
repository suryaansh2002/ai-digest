"""Build issue #5's offline review from existing art; never write game assets.

Run from the repository root using the pinned art environment (Pillow 13.0.0):
  art/raw/.venv-art/Scripts/python.exe frontend/scripts/review_character_baseline.py
Add --check to compare without writing. Raw archives remain ignored.
"""

import argparse
import hashlib
import io
import json
import zipfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from PIL import __version__ as pillow_version

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs/issue-5"
ARCHIVE_HASH = "1e38aae8896ec14764a5484a6d6a90a5026c233560ee97865dc8751053fba7f0"
CHARACTERS = (
    ("char_01", "Luke", "GuyBlonde", "Alex"),
    ("char_02", "Max", "GuyBrunette", "Bob"),
    ("char_03", "Chloe", "GirlBlonde", "Amelia"),
    ("char_04", "Ella", "GirlBrunette", "Amelia"),
)
DIRECTIONS = ("right", "up", "left", "down")
INK, BACKGROUND, PANEL, GUIDE = "#3A2E4F", "#F3EEFF", "#FFFFFF", "#E8527A"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def png_bytes(image):
    output = io.BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


def describe(data):
    with Image.open(io.BytesIO(data)) as source:
        image = source.convert("RGBA")
        return {
            "sha256": digest(data),
            "bytes": len(data),
            "size": list(image.size),
            "source_mode": source.mode,
            "alpha_bbox": image.getchannel("A").getbbox(),
        }


def build(archive):
    if pillow_version != "13.0.0":
        raise ValueError("Use the existing art environment with Pillow 13.0.0")
    archive_bytes = archive.read_bytes()
    if digest(archive_bytes) != ARCHIVE_HASH:
        raise ValueError("Archive differs from the reviewed Modern Interiors Free v2.2")
    with zipfile.ZipFile(io.BytesIO(archive_bytes)) as pack:
        licence = pack.read("Modern tiles_Free/LICENSE.txt")
        recorded = (ROOT / "docs/issue-2/licenses/limezu-free.txt").read_text(
            encoding="utf-8"
        )
        if licence.decode("utf-8").replace("\r\n", "\n").strip() != recorded.strip():
            raise ValueError(
                "Archive licence differs from the existing permission record"
            )
        source_files = {
            name: describe(pack.read(name))
            for name in sorted(pack.namelist())
            if "/Characters_free/" in name and name.endswith(".png")
        }

    font = ImageFont.load_default(size=16)
    small = ImageFont.load_default(size=12)
    contact = Image.new("RGB", (1000, 784), BACKGROUND)
    draw = ImageDraw.Draw(contact)
    draw.text(
        (20, 14), "Current characters | issue #5 Phase 1 baseline", fill=INK, font=font
    )
    draw.text(
        (20, 40),
        "Existing art only. Each direction: native 1x + picker 3x. Pink line = frame bottom.",
        fill=INK,
        font=small,
    )
    draw.text(
        (20, 60),
        "Room zoom varies with the canvas. 3x is the Settings icon scale, not an iPhone screenshot.",
        fill=INK,
        font=small,
    )
    strips = Image.new("RGB", (1040, 930), BACKGROUND)
    strip_draw = ImageDraw.Draw(strips)
    strip_draw.text(
        (20, 12),
        "All 192 shipped frames | each six-frame direction at 2x inspection scale",
        fill=INK,
        font=font,
    )
    strip_draw.text(
        (20, 37),
        "Direction order: right / up / left / down. Idle = 6 fps; run = 12 fps.",
        fill=INK,
        font=small,
    )
    images, output_files = {}, {}
    for row, (key, name, file, base) in enumerate(CHARACTERS):
        top = 92 + row * 170
        draw.rounded_rectangle((12, top, 987, top + 159), radius=8, fill=PANEL)
        draw.text((24, top + 10), f"{name} | {key}", fill=INK, font=font)
        draw.text((24, top + 36), f"Source: {base}", fill=INK, font=small)
        draw.text((24, top + 58), "Idle frame 0", fill=INK, font=small)
        for anim_i, kind in enumerate(("idle_anim", "run")):
            relative = f"frontend/public/assets/limezu/characters/{file}_{kind}.png"
            data = (ROOT / relative).read_bytes()
            with Image.open(io.BytesIO(data)) as source:
                image = source.convert("RGBA")
            if image.size != (384, 32):
                raise ValueError(f"Unexpected sheet layout: {relative}")
            images[(key, kind)] = image
            frame_boxes = []
            for index in range(24):
                box = (
                    image.crop((index * 16, 0, (index + 1) * 16, 32))
                    .getchannel("A")
                    .getbbox()
                )
                if box is None:
                    raise ValueError(f"Empty frame: {relative} #{index}")
                frame_boxes.append(box)
            output_files[relative] = {
                **describe(data),
                "frame_alpha_bboxes": frame_boxes,
            }
            sy = 65 + (row * 2 + anim_i) * 106
            strip_draw.text((20, sy), f"{name}: {kind}", fill=INK, font=small)
            for direction_i, direction in enumerate(DIRECTIONS):
                sx = 210 + direction_i * 204
                strip = image.crop((direction_i * 96, 0, (direction_i + 1) * 96, 32))
                strips.paste(
                    strip.resize((192, 64), Image.Resampling.NEAREST),
                    (sx, sy + 17),
                    strip.resize((192, 64), Image.Resampling.NEAREST),
                )
                strip_draw.text((sx, sy), direction, fill=INK, font=small)
                if anim_i == 0:
                    x = 235 + direction_i * 185
                    draw.text((x, top + 10), direction, fill=INK, font=small)
                    frame = image.crop((direction_i * 96, 0, direction_i * 96 + 16, 32))
                    contact.paste(frame, (x, top + 111), frame)
                    enlarged = frame.resize((48, 96), Image.Resampling.NEAREST)
                    contact.paste(enlarged, (x + 42, top + 47), enlarged)
                    draw.line((x - 4, top + 144, x + 98, top + 144), fill=GUIDE)
                    draw.text((x, top + 146), "1x       3x", fill=INK, font=small)

    # A local animation reference, not a capture of the running Phaser renderer.
    frames = []
    for tick in range(12):
        frame = Image.new("RGB", (900, 660), BACKGROUND)
        painter = ImageDraw.Draw(frame)
        painter.text(
            (20, 12),
            "Current idle / run | 3x reference, all four directions",
            fill=INK,
            font=font,
        )
        painter.text(
            (20, 36),
            "Offline sheet playback; no game server. Idle 6 fps, run 12 fps (rounded GIF timing).",
            fill=INK,
            font=small,
        )
        for row, (key, name, _, _) in enumerate(CHARACTERS):
            y = 82 + row * 140
            painter.text((20, y + 20), name, fill=INK, font=font)
            for direction_i, direction in enumerate(DIRECTIONS):
                x = 150 + direction_i * 180
                painter.text((x, y - 10), direction, fill=INK, font=small)
                for kind_i, kind in enumerate(("idle_anim", "run")):
                    index = direction_i * 6 + (tick // 2 if kind_i == 0 else tick % 6)
                    sprite = images[(key, kind)].crop(
                        (index * 16, 0, index * 16 + 16, 32)
                    )
                    sprite = sprite.resize((48, 96), Image.Resampling.NEAREST)
                    frame.paste(sprite, (x + kind_i * 68, y + 10), sprite)
                    painter.text(
                        (x + kind_i * 68, y + 110),
                        "idle" if kind_i == 0 else "run",
                        fill=INK,
                        font=small,
                    )
        frames.append(frame)
    animated = io.BytesIO()
    frames[0].save(
        animated,
        format="GIF",
        save_all=True,
        append_images=frames[1:],
        duration=[80, 90, 80] * 4,
        loop=0,
        optimize=False,
    )
    artifacts = {
        "baseline-characters.png": png_bytes(contact),
        "baseline-frames.png": png_bytes(strips),
        "baseline-motion.gif": animated.getvalue(),
    }
    manifest = {
        "purpose": "Issue #5 Phase 1 inventory; no production changes or new asset adoption",
        "pillow": pillow_version,
        "archive_sha256": digest(archive_bytes),
        "licence_sha256": digest(licence),
        "permission_record": "docs/issue-2/licenses/limezu-free.txt",
        "source_pngs": source_files,
        "shipped_pngs": output_files,
        "review_outputs": {
            name: {"sha256": digest(data), "bytes": len(data)}
            for name, data in artifacts.items()
        },
    }
    artifacts["baseline-inventory.json"] = (
        json.dumps(manifest, indent=2) + "\n"
    ).encode("utf-8")
    return artifacts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--archive",
        type=Path,
        default=ROOT / "art/raw/issue-2-research/limezu-free-v2.2.zip",
    )
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    artifacts = build(args.archive)
    if not args.check:
        OUT.mkdir(parents=True, exist_ok=True)
    for name, data in artifacts.items():
        path = OUT / name
        if args.check:
            if not path.is_file() or path.read_bytes() != data:
                raise SystemExit(f"Review artifact differs or is missing: {path}")
        else:
            path.write_bytes(data)
    print(
        f"{'Verified' if args.check else 'Wrote'} {len(artifacts)} review artifacts; game assets untouched."
    )


if __name__ == "__main__":
    main()

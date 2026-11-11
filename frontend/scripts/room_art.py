"""Export approved room artwork without downloading or extracting packs."""

import hashlib
import json
import os
import tempfile
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

from PIL import Image
from PIL import __version__ as pillow_version


def digest(data):
    return hashlib.sha256(data).hexdigest()


def child_path(root, name):
    root = root.resolve()
    path = (root / name).resolve()
    if Path(name).is_absolute() or not path.is_relative_to(root):
        raise ValueError(f"Path must stay inside its source directory: {name}")
    return path


class SourceImages:
    def __init__(self, sources, raw_dir, repo):
        self.sources = sources
        self.raw_dir = raw_dir
        self.repo = repo
        self.verified = {}
        self.images = {}

    def read(self, source_id, member):
        if source_id not in self.sources:
            raise ValueError(f"Unknown source: {source_id}")
        source = self.sources[source_id]
        if source_id not in self.verified:
            root = self.repo if source.get("location") == "repository" else self.raw_dir
            filename = source.get("archive", source.get("file"))
            path = child_path(root, filename)
            if not path.is_file():
                raise ValueError(
                    f"Missing source {filename}. Obtain the free original from {source['url']} "
                    f"and place it in {root}. See frontend/art/README.md."
                )
            data = path.read_bytes()
            if digest(data) != source["sha256"]:
                raise ValueError(f"Source fingerprint mismatch: {filename}")
            self.verified[source_id] = data
        key = (source_id, member)
        if key not in self.images:
            data = self.verified[source_id]
            if "archive" in source:
                with ZipFile(BytesIO(data)) as archive:
                    try:
                        data = archive.read(member)
                    except KeyError as error:
                        raise ValueError(
                            f"Missing PNG in {source_id}: {member}"
                        ) from error
            elif member != source["file"]:
                raise ValueError(f"Unpinned source image: {member}")
            with Image.open(BytesIO(data)) as image:
                if image.format != "PNG":
                    raise ValueError(f"Expected PNG source: {member}")
                self.images[key] = image.convert("RGBA")
        return self.images[key]


def rectangle(values, label):
    if len(values) != 4 or any(type(n) is not int for n in values):
        raise ValueError(f"Invalid crop: {label}")
    x, y, width, height = values
    if min(x, y) < 0 or min(width, height) <= 0:
        raise ValueError(f"Invalid crop: {label}")
    return x, y, width, height


def crop_sprite(images, sprite, key):
    image = images.read(sprite["source"], sprite["file"])
    x, y, width, height = rectangle(sprite["crop"], key)
    if x + width > image.width or y + height > image.height:
        raise ValueError(f"Crop outside PNG: {key}")
    crop = image.crop((x, y, x + width, y + height))
    if crop.getchannel("A").getbbox() is None:
        raise ValueError(f"Empty sprite: {key}")
    return crop


def turn_item(image, item):
    """Optional clockwise quarter turns, exact for 90-degree multiples (no resampling, no new pixels).

    Only for pieces whose picture stays true when turned (flat rugs, mats and plan-view seating); see
    docs/ASSETS.md. Everything else must use a genuine native view.
    """
    if "rotate" not in item:
        return image
    if item["rotate"] not in (90, 180, 270):
        raise ValueError(f"Invalid rotation: {item['key']}")
    return image.rotate(-item["rotate"], resample=Image.NEAREST, expand=True)


def render_item(images, item):
    return turn_item(draw_item(images, item), item)


def draw_item(images, item):
    if "layers" not in item:
        return crop_sprite(images, item, item["key"])
    size = item["canvas"]
    if len(size) != 2 or any(type(n) is not int or n <= 0 for n in size):
        raise ValueError(f"Invalid canvas: {item['key']}")
    if not item["layers"]:
        raise ValueError(f"Empty composition: {item['key']}")
    image = Image.new("RGBA", tuple(size))
    for layer in item["layers"]:
        crop = crop_sprite(images, layer, item["key"])
        position = layer["at"]
        if len(position) != 2 or any(type(n) is not int or n < 0 for n in position):
            raise ValueError(f"Invalid layer position: {item['key']}")
        x, y = position
        if x + crop.width > image.width or y + crop.height > image.height:
            raise ValueError(f"Layer outside canvas: {item['key']}")
        image.alpha_composite(crop, (x, y))
    return image


def pack_images(images, width, padding):
    if type(width) is not int or width < 16 or type(padding) is not int or padding < 1:
        raise ValueError(
            "Atlas width and transparent padding must be positive integers"
        )
    x = y = padding
    row_height = 0
    placements = {}
    for key, image in sorted(images.items()):
        if image.width + 2 * padding > width:
            raise ValueError(f"Sprite wider than atlas: {key}")
        if x + image.width + padding > width:
            x = padding
            y += row_height + 2 * padding
            row_height = 0
        placements[key] = (x, y, image.width, image.height)
        x += image.width + 2 * padding
        row_height = max(row_height, image.height)
    height = ((y + row_height + padding + 15) // 16) * 16
    atlas = Image.new("RGBA", (width, height))
    for key, (x, y, _, _) in placements.items():
        # An alpha mask here would apply alpha twice and darken translucent edges.
        atlas.paste(images[key], (x, y))
    return atlas, placements


def prepare_art(recipe, raw_dir, repo, sheet_key="room_furniture"):
    outputs_for_sheet = {
        "room_furniture": ("furniture.png", "roomArt.generated.json", "NOTICE.txt"),
        "furniture_facings": (
            "facings.png",
            "furnitureFacings.generated.json",
            "FACINGS_NOTICE.txt",
        ),
    }
    if sheet_key not in outputs_for_sheet:
        raise ValueError(f"Unknown output sheet: {sheet_key}")
    png_name, metadata_name, notice_name = outputs_for_sheet[sheet_key]
    if recipe.get("schema_version") != 1:
        raise ValueError("Unsupported room-art recipe version")
    if pillow_version != recipe["pillow_version"]:
        raise ValueError(
            "Use the pinned Pillow version in scripts/requirements-art.txt"
        )
    images = SourceImages(recipe["sources"], raw_dir, repo)
    frames = {}
    packed = {}
    seen_pixels = set()
    for item in recipe["items"]:
        key = item["key"]
        if key in frames:
            raise ValueError(f"Duplicate item key: {key}")
        image = render_item(images, item)
        fingerprint = (image.size, digest(image.tobytes()))
        if fingerprint in seen_pixels:
            raise ValueError(f"Duplicate selected artwork: {key}")
        seen_pixels.add(fingerprint)
        if item.get("existing_sheet"):
            if "layers" in item or item["existing_sheet"] != "interiors":
                raise ValueError(f"Invalid existing-sheet reference: {key}")
            x, y, w, h = item["crop"]
            frames[key] = {"sheet": "interiors", "x": x, "y": y, "w": w, "h": h}
        else:
            frames[key] = None
            packed[key] = image
    if not packed:
        raise ValueError("No new artwork to export")
    atlas, positions = pack_images(packed, recipe["atlas_width"], recipe["padding"])
    for key, (x, y, w, h) in positions.items():
        frames[key] = {"sheet": sheet_key, "x": x, "y": y, "w": w, "h": h}
    credits = recipe["credits"]
    notices = ["Pocket Home room artwork: sources and permissions\n"]
    for credit in credits:
        path = child_path(repo, credit["notice_file"])
        data = path.read_bytes()
        if digest(data) != credit["notice_sha256"]:
            raise ValueError(
                f"Notice changed; review its recipe fingerprint: {path.name}"
            )
        notices.append(f"\n{credit['author']} — {credit['source_url']}\n")
        if path.suffix == ".txt":
            notices.append(data.decode("utf-8").strip() + "\n")
        else:
            notices.extend(
                [
                    credit["title"] + "\n",
                    credit["permission_summary"] + "\n",
                    "Changes: " + credit["changes"] + "\n",
                ]
            )
            if credit.get("license_url"):
                notices.append("Licence: " + credit["license_url"] + "\n")
        notices.extend(url + "\n" for url in credit.get("additional_sources", []))
    output = BytesIO()
    atlas.save(output, format="PNG", compress_level=9, optimize=False)
    png = output.getvalue()
    metadata = {
        "schema_version": 1,
        "sheet": {
            "key": sheet_key,
            "url": f"/assets/rooms/{png_name}",
            "width": atlas.width,
            "height": atlas.height,
            "sha256": digest(png),
        },
        "frames": dict(sorted(frames.items())),
        "credits": credits,
        "changes": "Native crops and atlas layout; K13-K15 appliance/counter compositions. No rescaling or recolouring."
        if sheet_key == "room_furniture"
        else "Native approved furniture-facing crops and atlas layout. No rescaling, recolouring or bitmap rotation.",
    }
    return {
        png_name: png,
        metadata_name: (
            json.dumps(metadata, indent=2, ensure_ascii=False) + "\n"
        ).encode(),
        notice_name: "\n".join(notices).encode(),
    }


def write_outputs(outputs, paths, check=False):
    """Validate/build everything before touching an output; stage replacements."""
    if check:
        stale = [
            name
            for name, data in outputs.items()
            if not paths[name].is_file() or paths[name].read_bytes() != data
        ]
        if stale:
            raise ValueError("Generated artwork is stale: " + ", ".join(stale))
        return
    staged = []
    try:
        for name, data in outputs.items():
            target = paths[name]
            target.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(
                dir=target.parent, prefix=".room-art-", delete=False
            ) as handle:
                staged.append((Path(handle.name), target))
                handle.write(data)
        for temporary, target in staged:
            os.replace(temporary, target)
    finally:
        for temporary, _ in staged:
            temporary.unlink(missing_ok=True)

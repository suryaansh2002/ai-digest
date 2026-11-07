"""Validation and pixel operations for the isolated Bumblebee research proof."""

import re

from PIL import Image, ImageChops

DIRECTIONS = ["right", "up", "left", "down"]
LAYER_ORDER = ["body", "eyes", "bottoms", "shoes", "tops", "hair"]
MAX_LOOKS = 8  # The contact sheet and motion board each have eight sample slots.


def exact_keys(value, keys, label):
    if type(value) is not dict or set(value) != set(keys):
        raise ValueError(f"Invalid {label} fields")


def validate_recipe(recipe, row_counts):
    exact_keys(
        recipe,
        (
            "schemaVersion",
            "directions",
            "layerOrder",
            "frameWidth",
            "frameHeight",
            "framesPerDirection",
            "auditionFps",
            "looks",
            "outfitCheck",
            "personCheck",
        ),
        "recipe",
    )
    for field, expected in (
        ("schemaVersion", 1),
        ("frameWidth", 32),
        ("frameHeight", 32),
        ("framesPerDirection", 4),
    ):
        if type(recipe[field]) is not int or recipe[field] != expected:
            raise ValueError(f"Unsupported {field}")
    if recipe["directions"] != DIRECTIONS or recipe["layerOrder"] != LAYER_ORDER:
        raise ValueError("Unsupported direction or layer order")
    exact_keys(recipe["auditionFps"], ("idle", "run"), "audition timing")
    if any(
        type(recipe["auditionFps"][key]) is not int
        or recipe["auditionFps"][key] != expected
        for key, expected in (("idle", 4), ("run", 8))
    ):
        raise ValueError("Unexpected audition timing")
    looks = recipe["looks"]
    if type(looks) is not list or not 1 <= len(looks) <= MAX_LOOKS:
        raise ValueError(f"Review set must have at most {MAX_LOOKS} samples")
    by_id = {}
    for look in looks:
        exact_keys(look, ("id", "name", "person", "outfit"), "sample")
        key, name = look["id"], look["name"]
        if (
            type(key) is not str
            or not re.fullmatch(r"[a-z][a-z0-9-]{0,40}", key)
            or key in by_id
        ):
            raise ValueError("Invalid or duplicate sample ID")
        if (
            type(name) is not str
            or not name.strip()
            or len(name) > 60
            or any(ord(c) < 32 or ord(c) == 127 for c in name)
        ):
            raise ValueError("Invalid sample label")
        exact_keys(look["person"], ("skin", "hair", "eyes"), "person")
        exact_keys(look["outfit"], ("tops", "bottoms", "shoes"), "outfit")
        for field, row in {**look["person"], **look["outfit"]}.items():
            limit = row_counts["body" if field == "skin" else field]
            if type(row) is not int or not 0 <= row < limit:
                raise ValueError(f"Invalid source row for {field}")
        by_id[key] = look
    for field, fixed, changed in (
        ("outfitCheck", "person", "outfit"),
        ("personCheck", "outfit", "person"),
    ):
        group = recipe[field]
        if (
            type(group) is not list
            or len(group) < 2
            or any(type(key) is not str for key in group)
            or len(set(group)) != len(group)
            or not set(group) <= by_id.keys()
        ):
            raise ValueError("Invalid independence comparison group")
        first = by_id[group[0]]
        if any(by_id[key][fixed] != first[fixed] for key in group):
            raise ValueError(f"{field} must preserve {fixed} choices")
        if not any(by_id[key][changed] != first[changed] for key in group):
            raise ValueError(f"{field} needs genuinely different {changed} choices")


def crop_variant(image, row):
    if image.mode != "RGBA" or image.width != 128 or image.height % 32:
        raise ValueError("Expected four RGBA frames on a 32x32 source grid")
    if type(row) is not int or not 0 <= row < image.height // 32:
        raise ValueError("Source row outside the image")
    strip = image.crop((0, row * 32, 128, (row + 1) * 32))
    if any(
        strip.crop((f * 32, 0, f * 32 + 32, 32)).getchannel("A").getbbox() is None
        for f in range(4)
    ):
        raise ValueError("Unexpected empty core source frame")
    return strip


def compose_layers(layers, order=LAYER_ORDER):
    if len(set(order)) != len(order) or set(layers) != set(order) or not layers:
        raise ValueError("Missing, duplicate or unknown composition layer")
    size = layers[order[0]].size
    if any(image.mode != "RGBA" or image.size != size for image in layers.values()):
        raise ValueError("Composition layers must share RGBA dimensions")
    composite = Image.new("RGBA", size)
    for layer in order:
        composite.alpha_composite(layers[layer])
    return composite


def assert_changes_within(before, after, masks):
    if before.mode != "RGBA" or after.mode != "RGBA" or before.size != after.size:
        raise ValueError("Comparison images must share RGBA dimensions")
    allowed = Image.new("L", before.size)
    for mask in masks:
        if mask.mode != "L" or mask.size != before.size:
            raise ValueError("Region masks must match image dimensions")
        allowed = ImageChops.lighter(allowed, mask)
    channels = ImageChops.difference(before, after).split()
    changed = channels[0]
    for channel in channels[1:]:
        changed = ImageChops.lighter(changed, channel)
    allowed = allowed.point([0] + [255] * 255)
    if ImageChops.multiply(changed, ImageChops.invert(allowed)).getbbox() is not None:
        raise ValueError("An edit changed pixels outside its layers")

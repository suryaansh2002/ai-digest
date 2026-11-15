"""Native-pixel pose recipes for the two existing families; no image rescaling."""

from PIL import Image, ImageDraw


def colour_at(image, x, y):
    """Keep native palette colours even when a directional foot misses the sample pixel."""
    if image.getpixel((x, y))[3]:
        return image.getpixel((x, y))
    candidates = [
        (abs(px - x) + abs(py - y), image.getpixel((px, py)))
        for py in range(image.height)
        for px in range(image.width)
        if image.getpixel((px, py))[3]
    ]
    if not candidates:
        raise ValueError("Cannot sample an empty source layer")
    return min(candidates, key=lambda pair: pair[0])[1]


def normalise(image, origin, target):
    result = Image.new("RGBA", (48, 48))
    result.alpha_composite(image, (target[0] - origin[0], target[1] - origin[1]))
    return result


def seated_bumblebee(reference, direction, tick):
    """Retain hair/face/upper clothing, redraw folded garment and bent legs."""
    image = Image.new("RGBA", (32, 32))
    image.alpha_composite(reference.crop((0, 0, 32, 23)), (0, 0))
    draw = ImageDraw.Draw(image)
    shirt, shadow = colour_at(reference, 16, 22), colour_at(reference, 16, 29)
    shoe = colour_at(reference, 11, 31)
    if direction in ["up", "down"]:
        draw.rectangle((10, 23, 21, 25), fill=shirt)
        draw.line((11, 24 + tick, 20, 24 + tick), fill=shadow)
        for x in [10, 18]:
            draw.rectangle((x, 25, x + 3, 27), fill=shadow)
            draw.rectangle((x, 28, x + 4, 29), fill=shoe)
    else:
        right = direction == "right"
        lo, hi = (14, 24) if right else (7, 17)
        knee = hi - 2 if right else lo
        draw.rectangle((lo, 23, hi, 25), fill=shirt)
        draw.line((lo, 24 + tick, hi, 24 + tick), fill=shadow)
        draw.rectangle((knee, 25, knee + 2, 28), fill=shadow)
        draw.rectangle((knee - 1, 29, knee + 4, 30), fill=shoe)
    return normalise(image, [16, 23], [24, 28])


def sleeping_bumblebee(layers, compact, tick):
    """Head assembled without the eyes layer, with closed eyes and a new lying body."""
    source = Image.new("RGBA", (32, 32))
    for name in ["body", "bottoms", "shoes", "tops", "hair"]:
        source.alpha_composite(layers[name])
    head = source.crop((0, 0, 32, 18))
    eyes = ImageDraw.Draw(head)
    eyelid = colour_at(source, 11, 31)
    # Eyes use exact face coordinates; the transparent source head preserves its hair.
    for x in [12, 18]:
        for px in range(x, x + 3):
            for py in range(12, 15):
                if head.getpixel((px, py))[:3] == (33, 43, 48):
                    eyes.point((px, py), fill=layers["body"].getpixel((16, 15)))
        eyes.line((x, 13, x + 2, 13), fill=eyelid)
    image = Image.new("RGBA", (48, 48))
    image.alpha_composite(head, (8, 2))
    draw = ImageDraw.Draw(image)
    skin = layers["body"].getpixel((16, 15))
    shirt = layers["tops"].getpixel((16, 22))
    shadow = colour_at(source, 16, 29)
    shoe = colour_at(source, 11, 31)
    end = 25 if compact else 36
    draw.polygon(
        [(19, 20), (28, 20), (30, 23), (28, end - 3), (19, end - 3), (17, 23)],
        fill=shadow,
    )
    draw.polygon(
        [(20, 20), (27, 20), (28, 23), (27, end - 5), (20, end - 5), (19, 23)],
        fill=shirt,
    )
    draw.line((21, 23 + tick, 26, 23 + tick), fill=shadow)
    draw.line((18, 23, 20, end - 5), fill=skin, width=2)
    draw.line((29, 23, 27, end - 5), fill=skin, width=2)
    for x in [20, 25]:
        draw.rectangle((x, end - 3, x + 3, end), fill=shoe)
    return image


def crouch(reference, family, depth):
    """New in-between anatomy: head/torso lower while knees bend and feet stay planted."""
    width = reference.width
    cutoff = 27 if family == "limezu" else 24
    top = Image.new("RGBA", (48, 48))
    left = 24 - width // 2
    top.alpha_composite(reference.crop((0, 0, width, cutoff)), (left, 8 + depth))
    draw = ImageDraw.Draw(top)
    trousers = colour_at(reference, width // 2 - 3, 28)
    shadow = colour_at(reference, width // 2 - 3, 30)
    shoe = colour_at(reference, width // 2 - 3, 31)
    hips = cutoff + 8 + depth - 1
    for side in [-1, 1]:
        x = 24 + side * 4
        draw.line((x, hips, x + side * 2, 38), fill=trousers, width=3)
        draw.line((x + side * 2, 38, x, 40), fill=shadow, width=2)
        draw.line((x - 1, 40, x + 2, 40), fill=shoe, width=2)
    return top


def recline(lying):
    """A braced, partly reclined intermediate; no rotation of a standing bitmap."""
    result = Image.new("RGBA", (48, 48))
    result.alpha_composite(lying.crop((0, 0, 48, 22)), (2, 1))
    result.alpha_composite(lying.crop((0, 22, 48, 48)), (0, 22))
    return result

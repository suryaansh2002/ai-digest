"""Package approved, already-composed #5 sheets; never recompose or rescale art."""

import argparse
import hashlib
import json
from pathlib import Path

from PIL import Image

FRONTEND = Path(__file__).resolve().parents[1]
MANIFEST = FRONTEND / "art/character-presets.json"
SOURCE = FRONTEND / "art/wardrobe-spike/generated"
DESTINATION = FRONTEND / "public/assets/characters/bumblebee/v1"
REGISTRY = FRONTEND / "src/game/characterPresets.generated.json"


def outputs():
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    result = {}
    registry = {}
    for preset in manifest["presets"]:
        registry[preset["key"]] = {
            "name": preset["name"],
            "file": preset["id"],
            "family": "bumblebee",
        }
        for action in preset["actions"].values():
            source = SOURCE / action["file"]
            data = source.read_bytes()
            if hashlib.sha256(data).hexdigest() != action["sha256"]:
                raise ValueError(f"Prepared source changed: {source.name}")
            with Image.open(source) as image:
                if image.mode != "RGBA" or image.size != (512, 32):
                    raise ValueError(f"Invalid native sheet: {source.name}")
                for frame in range(16):
                    bounds = image.crop((frame * 32, 0, (frame + 1) * 32, 32)).getbbox()
                    if bounds != tuple(action["frameBounds"][frame]):
                        raise ValueError(f"Frame bounds changed: {source.name}/{frame}")
            result[DESTINATION / action["file"]] = data
    result[REGISTRY] = (json.dumps(registry, indent=2) + "\n").encode()
    notice = (
        "Pocket Home character presets: Ari, Bea, Kai and Noor.\n"
        f"Creator: {manifest['creator']}\nSource: {manifest['sourceUrl']}\n"
        "License: CC0 1.0 Universal.\n"
        "https://creativecommons.org/publicdomain/zero/1.0/\n"
        "Prepared in issue #5; selected sheets copied without pixel changes.\n"
        "Source layers: body, eyes, bottoms, shoes, tops, hair. Native 32x32 cells.\n"
        f"Research source commit: {manifest['sourceCommit']}\n"
        f"Source archive SHA-256: {manifest['archiveSha256']}\n"
        f"Composition recipe SHA-256: {manifest['recipeSha256']}\n"
        "Exact selected rows, frame bounds and file hashes: frontend/art/character-presets.json.\n\n"
    ).encode() + (FRONTEND / manifest["notice"]).read_bytes()
    result[DESTINATION / "NOTICE.txt"] = notice
    return result


def package(check=False):
    for path, expected in outputs().items():
        if check:
            if not path.is_file() or path.read_bytes() != expected:
                raise ValueError(f"Stale packaged character asset: {path}")
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(expected)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    package(parser.parse_args().check)

"""Optional research import; ordinary builds use the committed PCM WAV inputs.

No downloads or processes. Uses the existing numpy/soundfile environment to
decode two pinned, ignored Kenney OGG archives into mono 24 kHz PCM16 review data.
"""

from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import wave
from zipfile import ZipFile

import numpy as np
import soundfile as sf


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
selection = json.loads((HERE / "kenney-scout.json").read_text())
existing = json.loads((HERE / "sources.json").read_text())
files = []
for row in existing["files"]:
    if row["file"].startswith("kenney-"):
        continue
    files.append({
        **row,
        "author": "Aj_",
        "source_url": "https://opengameart.org/content/birdcricketfrog-and-mosquito-sounds",
        "license": "CC0-1.0",
        "archive_sha256": "9f815b60c16f9ef8052d4c6f5bd86c4f0ce56541b05400347f7032cd06947523",
        "changes": "Original source WAV unchanged; preview generator balances/resamples it.",
    })
for source_key, source in selection["sources"].items():
    pack = ROOT / "art/raw/issue-3-research/audio" / source["archive"]
    if sha256(pack.read_bytes()).hexdigest() != source["sha256"]:
        raise ValueError("Research archive changed")
    with ZipFile(pack) as archive:
        licence = archive.read(source["license_member"]).decode("utf-8-sig").replace("\r", "")
        licence = "\n".join(line.rstrip() for line in licence.splitlines()).strip() + "\n"
        if "CC0" not in licence:
            raise ValueError("Missing embedded CC0 grant")
        (HERE / f"kenney-{source_key}-LICENSE.txt").write_text(licence, encoding="utf-8")
        for clip in selection["clips"]:
            if clip["source"] != source_key:
                continue
            original = archive.read(clip["member"])
            pcm, rate = sf.read(BytesIO(original), dtype="float32", always_2d=True)
            if len(pcm) / rate > 2 or not np.isfinite(pcm).all():
                raise ValueError("Clip outside finite/short review constraints")
            mono = pcm.mean(axis=1)
            target_length = round(len(mono) * 24000 / rate)
            resampled = np.interp(np.arange(target_length) * rate / 24000, np.arange(len(mono)), mono)
            frames = np.rint(np.clip(resampled, -1, 1) * 32767).astype("<i2").tobytes()
            out = BytesIO()
            with wave.open(out, "wb") as wav:
                wav.setnchannels(1)
                wav.setsampwidth(2)
                wav.setframerate(24000)
                wav.writeframes(frames)
            data = out.getvalue()
            (HERE / clip["file"]).write_bytes(data)
            files.append({
                "file": clip["file"], "author": "Kenney", "license": "CC0-1.0",
                "source_url": source["source_url"], "creator_url": source["creator_url"],
                "archive_sha256": source["sha256"], "archive_member": clip["member"],
                "original_ogg_sha256": sha256(original).hexdigest(),
                "sha256": sha256(data).hexdigest(),
                "changes": "OGG decoded; stereo averaged to mono; linearly resampled to 24 kHz PCM16. No trimming or gain changes before preview balancing.",
            })
manifest = {
    "schema_version": 2, "authors": ["Aj_", "Kenney"], "license": "CC0-1.0",
    "license_url": "https://creativecommons.org/publicdomain/zero/1.0/",
    "checked": "2026-11-04", "files": files,
    "conversion_environment": {"soundfile": sf.__version__, "libsndfile": sf.__libsndfile_version__, "numpy": np.__version__},
    "scope": "Research/audition inputs only, not production assets",
}
(HERE / "sources.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
print(f"Imported {len(selection['clips'])} Kenney review clips; no dependencies installed, no playback")

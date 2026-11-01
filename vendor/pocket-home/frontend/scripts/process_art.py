"""Copies the sprite sheets the game uses from art/raw/ (git-ignored) into public/assets/.
Run from frontend/:  python3 -I scripts/process_art.py
LimeZu free pack licence: non-commercial only (see docs/ASSETS.md)."""
import shutil
from pathlib import Path

RAW = Path(__file__).resolve().parents[2] / "art/raw/limezu-modern-interiors-free/Modern tiles_Free"
OUT = Path(__file__).resolve().parents[1] / "public/assets/limezu"
(OUT / "characters").mkdir(parents=True, exist_ok=True)

shutil.copy(RAW / "Interiors_free/16x16/Room_Builder_free_16x16.png", OUT / "room_builder.png")
shutil.copy(RAW / "Interiors_free/16x16/Interiors_free_16x16.png", OUT / "interiors.png")
print("copied to", OUT, "(characters are built by scripts/make_characters.py)")

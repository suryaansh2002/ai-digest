"""Internationalization for autoapply's response strings. Ported unchanged
from the forked AutoApply's core/i18n.py — pure, committed-file reads (locale
JSON under autoapply/locales/), nothing here depends on local user state, so
no Mongo/GridFS migration was needed.
"""
from __future__ import annotations

import json
import logging
import re
from pathlib import Path

logger = logging.getLogger(__name__)

_strings: dict = {}
_locale: str = "en"
_locales_dir: Path = Path(__file__).resolve().parent / "locales"


def _load_locale(locale: str) -> dict[str, object]:
    path = _locales_dir / f"{locale}.json"
    if not path.exists():
        logger.warning("Locale file not found: %s", path)
        return {}
    try:
        result: dict[str, object] = json.loads(path.read_text(encoding="utf-8"))
        return result
    except (json.JSONDecodeError, OSError) as e:
        logger.warning("Failed to load locale %s: %s", locale, e)
        return {}


def set_locale(locale: str) -> None:
    """Switch the active locale. Falls back to 'en' if not found."""
    global _strings, _locale
    strings = _load_locale(locale)
    if strings:
        _strings = strings
        _locale = locale
    elif locale != "en":
        logger.warning("Locale '%s' not found, falling back to 'en'", locale)
        _strings = _load_locale("en")
        _locale = "en"


def get_locale() -> str:
    return _locale


def get_available_locales() -> list[str]:
    if not _locales_dir.exists():
        return []
    return sorted(p.stem for p in _locales_dir.glob("*.json"))


def t(key: str, **params: object) -> str:
    """Translate a dot-notation key, with optional {placeholder} interpolation.
    Falls back to the key itself if the translation is not found."""
    parts = key.split(".")
    val: object = _strings
    for p in parts:
        if isinstance(val, dict) and p in val:
            val = val[p]
        else:
            return key
    if not isinstance(val, str):
        return key
    if not params:
        return val
    return re.sub(
        r"\{(\w+)\}",
        lambda m: str(params[m.group(1)]) if m.group(1) in params else m.group(0),
        val,
    )


set_locale("en")

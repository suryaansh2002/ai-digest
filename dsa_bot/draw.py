"""Daily draw algorithm — pure, no I/O (easy to unit test).

Sheet priority (instructions §"Daily draw algorithm"):
  * Recommend from **sheet 1 only** until every sheet-1 question is done; then sheet 2.
  * The POTD's question is removed from the pool first (dedupe — never shown twice).
  * Sample ``count`` (default 2). If, after POTD dedupe, fewer than ``count`` sheet-1
    questions remain, take what's left of sheet 1 and **top up** the remainder from sheet 2.
  * If the whole pool is empty, return ``[]`` (caller sends POTD-only / "cleared" note).

Inputs are the user's still-open (not-completed) question ids, already split by sheet.
"""
from __future__ import annotations

import random
from typing import Hashable, Sequence


def current_sheet(sheet1_open_count: int) -> int:
    """Which sheet the user is currently being drawn from (for /progress)."""
    return 1 if sheet1_open_count > 0 else 2


def choose_daily(
    sheet1_open_ids: Sequence[Hashable],
    sheet2_open_ids: Sequence[Hashable],
    potd_qid: Hashable | None = None,
    count: int = 2,
    rng: random.Random | None = None,
) -> list[Hashable]:
    """Return up to ``count`` question ids to recommend today.

    ``sheet*_open_ids`` are bank question ids NOT yet completed by the user.
    ``potd_qid`` is the POTD's bank id (or ``None`` if the POTD isn't in the bank);
    it is excluded from the draw so it never appears as one of the random picks.
    """
    r = rng or random
    s1 = [q for q in sheet1_open_ids if q != potd_qid]
    s2 = [q for q in sheet2_open_ids if q != potd_qid]

    if s1:  # sheet-1 mode: drain sheet 1 first, top up from sheet 2 if short
        chosen = r.sample(s1, min(count, len(s1)))
        if len(chosen) < count and s2:
            need = count - len(chosen)
            chosen += r.sample(s2, min(need, len(s2)))
        return chosen

    # sheet-1 cleared (or only POTD remained) -> draw entirely from sheet 2
    return r.sample(s2, min(count, len(s2)))

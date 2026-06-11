"""Unit tests for the selection/ranking math — the pure functions that decide
what ships in a digest. No network, no DB. Cheap insurance against silently
shipping a bad digest (NEXT_STEPS §4)."""
from datetime import datetime, timedelta, timezone

from app.digest import pipeline as P
from app.digest import pipeline_business as B

NOW = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)


def _item(**kw):
    base = {"source": "Test", "llm_score": 50, "published": None}
    base.update(kw)
    return base


# --- markdown -> telegram html ----------------------------------------------
def test_md_to_tg_html_converts_bold_bullets_and_escapes():
    out = P._md_to_tg_html("* **OLMo 3** — a 12B model & a <tag>\n- second bullet")
    assert "<b>OLMo 3</b>" in out                    # **bold** -> <b>
    assert "• <b>OLMo 3</b>" in out                  # leading * bullet -> •
    assert "• second bullet" in out                  # leading - bullet -> •
    assert "&amp;" in out and "&lt;tag&gt;" in out    # HTML-escaped (parse_mode=HTML safe)
    assert "**" not in out and "<tag>" not in out     # no raw markdown / unescaped tag leaks


# --- _source_group ----------------------------------------------------------
def test_source_group_collapses_arxiv_and_medium():
    assert P._source_group("arXiv cs.AI") == "arXiv"
    assert P._source_group("arXiv cs.LG") == "arXiv"
    assert P._source_group("Medium #llm") == "Medium"
    assert P._source_group("OpenAI") == "OpenAI"
    assert P._source_group("") == ""


# --- _cap_fill (diversity cap) ----------------------------------------------
def test_cap_fill_caps_per_group():
    items = [_item(source="arXiv cs.AI", _id=i) for i in range(5)]
    chosen, leftover, counts = P._cap_fill(items, n=10, cap=3)
    assert len(chosen) == 3          # all collapse to one "arXiv" group, capped at 3
    assert len(leftover) == 2
    assert counts == {"arXiv": 3}


def test_cap_fill_distinct_sources_all_chosen():
    items = [_item(source=f"Src{i}") for i in range(5)]
    chosen, leftover, _ = P._cap_fill(items, n=10, cap=3)
    assert len(chosen) == 5 and leftover == []


def test_cap_fill_respects_n_limit():
    items = [_item(source=f"Src{i}") for i in range(5)]
    chosen, leftover, _ = P._cap_fill(items, n=3, cap=3)
    assert len(chosen) == 3 and len(leftover) == 2


def test_cap_fill_seeds_counts():
    items = [_item(source="OpenAI") for _ in range(3)]
    chosen, leftover, _ = P._cap_fill(items, n=10, cap=3, counts={"OpenAI": 3})
    assert chosen == [] and len(leftover) == 3   # group budget already exhausted


def test_cap_fill_cap_zero_disables():
    items = [_item(source="arXiv cs.AI") for _ in range(8)]
    chosen, leftover, _ = P._cap_fill(items, n=10, cap=0)
    assert len(chosen) == 8 and leftover == []


# --- _rank_score (additive: relevance + source weight + recency) ------------
def test_rank_score_unweighted_no_recency(monkeypatch):
    monkeypatch.setattr(P.settings, "source_weights", [])
    it = _item(llm_score=70, source="Nobody", published=None)
    assert P._rank_score(it, NOW) == 70


def test_rank_score_adds_source_weight(monkeypatch):
    monkeypatch.setattr(P.settings, "source_weights", [{"match": ["Lab"], "weight": 10}])
    it = _item(llm_score=70, source="Cool Lab", published=None)
    assert P._rank_score(it, NOW) == 80


def test_rank_score_adds_recency_boost(monkeypatch):
    monkeypatch.setattr(P.settings, "source_weights", [])
    monkeypatch.setattr(P.settings, "recency_boost_max", 5)
    monkeypatch.setattr(P.settings, "lookback_hours", 72)
    fresh = _item(llm_score=70, published=NOW)           # age 0 -> full boost
    assert P._rank_score(fresh, NOW) == 75
    half = _item(llm_score=70, published=NOW - timedelta(hours=36))  # halfway -> ~2.5
    assert abs(P._rank_score(half, NOW) - 72.5) < 1e-6


# --- _dedupe_clusters (collapse same-story to best representative) -----------
def test_dedupe_clusters_keeps_best_and_inherits_score(monkeypatch):
    monkeypatch.setattr(P.settings, "source_weights", [])
    items = [
        _item(llm_score=90, rank_score=90, source="A"),   # 0: highest rank_score -> rep
        _item(llm_score=50, rank_score=50, source="B"),   # 1: untouched
        _item(llm_score=95, rank_score=80, source="C"),   # 2: best quality, dropped
    ]
    kept, dropped = P._dedupe_clusters(items, [[0, 2]], NOW)
    assert dropped == 1
    assert len(kept) == 2
    rep = items[0]
    assert rep["llm_score"] == 95                          # survivor inherits best quality
    assert items[2] not in kept                            # weaker representative dropped


def test_dedupe_clusters_ignores_singletons():
    items = [_item(llm_score=80, rank_score=80), _item(llm_score=70, rank_score=70)]
    kept, dropped = P._dedupe_clusters(items, [[0]], NOW)
    assert dropped == 0 and len(kept) == 2


# --- business two-tier selection (_select) ----------------------------------
def _bitem(score, source, cat):
    return {"llm_score": score, "source": source, "category": cat}


def test_select_strong_always_weak_pads_when_scarce():
    # 3 strong (< MIN_STRONG=5) -> weak is allowed to pad toward TOP_N.
    strong = [_bitem(90, f"S{i}", f"Cat{i}") for i in range(3)]
    weak = [_bitem(72, f"W{i}", f"WCat{i}") for i in range(2)]
    chosen = B._select(strong, weak)
    assert len(chosen) == 5
    for s in strong:
        assert s in chosen
    for w in weak:
        assert w in chosen


def test_select_enough_strong_excludes_weak():
    # 5 strong (== MIN_STRONG) -> weak must NOT pad.
    strong = [_bitem(90, f"S{i}", f"Cat{i}") for i in range(5)]
    weak = [_bitem(72, f"W{i}", f"WCat{i}") for i in range(2)]
    chosen = B._select(strong, weak)
    assert len(chosen) == 5
    for w in weak:
        assert w not in chosen


def test_select_source_cap_hard_for_weak_padding():
    # 1 strong, 5 weak all from the same source -> weak source cap stays HARD at 3.
    strong = [_bitem(90, "SrcA", "Cat0")]
    weak = [_bitem(72, "SrcB", f"WCat{i}") for i in range(5)]
    chosen = B._select(strong, weak)
    assert len(chosen) == 4                                # 1 strong + 3 capped weak
    assert sum(1 for it in chosen if it["source"] == "SrcB") == 3


def test_select_source_cap_relaxes_for_strong():
    # 5 strong all from one source -> cap relaxes so strong content isn't discarded.
    strong = [_bitem(90, "SrcA", f"Cat{i}") for i in range(5)]
    chosen = B._select(strong, [])
    assert len(chosen) == 5
    assert all(it in chosen for it in strong)


# --- business _brank_score (additive, like tech) ----------------------------
def test_brank_score_additive():
    it = _bitem(70, "Nobody", "Launch")
    it["published"] = None
    assert B._brank_score(it, NOW) == 70                   # no weight match, no recency
    it2 = _bitem(70, "Stratechery", "Analysis")
    it2["published"] = None
    assert B._brank_score(it2, NOW) == 82                  # Stratechery weight +12

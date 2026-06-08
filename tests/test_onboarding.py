"""Hermetic tests for the onboarding FSM's pure helpers (no DB, no network). The full
state-machine flow is verified by the dev-DB simulation, not here."""
from app.bot import onboarding as O


def test_plan_business_has_five_questions():
    plan = O._plan(["business"])
    assert len(plan) == 5
    assert all(ed == "business" for ed, _ in plan)


def test_plan_both_concatenates_editions():
    plan = O._plan(["business", "tech"])
    eds = [ed for ed, _ in plan]
    assert eds[:5] == ["business"] * 5      # business questions first
    assert "tech" in eds
    assert len(plan) == 8                    # 5 business + 3 tech


def test_question_kb_single_has_option_callbacks_no_done():
    q = {"type": "single", "max_select": None,
         "options": [{"key": "a", "label": "A"}, {"key": "b", "label": "B"}]}
    flat = [b for row in O._question_kb(q, [])["inline_keyboard"] for b in row]
    assert any(b["callback_data"] == "onb:opt:a" for b in flat)
    assert not any(b["callback_data"] == "onb:done" for b in flat)


def test_question_kb_multi_marks_selected_and_has_done():
    q = {"type": "multi", "max_select": 2,
         "options": [{"key": "a", "label": "A"}, {"key": "b", "label": "B"}]}
    flat = [b for row in O._question_kb(q, ["a"])["inline_keyboard"] for b in row]
    assert any(b["text"].startswith("✅") and b["callback_data"] == "onb:tog:a" for b in flat)
    assert any(b["callback_data"] == "onb:done" for b in flat)


def test_question_kb_optional_has_skip():
    q = {"type": "single_optional", "max_select": None, "options": [{"key": "a", "label": "A"}]}
    flat = [b for row in O._question_kb(q, [])["inline_keyboard"] for b in row]
    assert any(b["callback_data"] == "onb:skip" for b in flat)


def test_editions_kb_offers_both():
    cbs = {b["callback_data"] for row in O._editions_kb()["inline_keyboard"] for b in row}
    assert cbs == {"onb:ed:tech", "onb:ed:business", "onb:ed:both"}

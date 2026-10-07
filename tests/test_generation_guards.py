"""Guards on cover-letter generation (autoapply/ai_engine.py), added
2026-09-26 after a real run generated from an EMPTY experience directory: the
output was placeholder text ("Please provide your detailed work
experience..."), and a cover letter fabricated a project and an "18%"
improvement that appear nowhere in the owner's resume. These tests pin down
that nothing like that can be produced silently again.

Since 2026-10-06 the resume itself is never generated (the owner's PDF is
sent as-is), so the only LLM output is the cover letter, written from the
job description. invoke_llm is mocked throughout — no network.
"""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import patch

import pytest

from autoapply import ai_engine
from autoapply.ai_engine import (
    GenerationRejected,
    ungrounded_numbers,
    unsupported_years_claims,
    validate_cover_letter,
)

EXPERIENCE = """Senior AI Engineer | ST Engineering, R&D Division May 2026 – Present | Singapore
● Working on securing AI guardrails to ensure safe, reliable behavior of production AI systems.
Full Stack Developer | Moneyflo Mar 2023 – Jul 2024 | Remote
● Implemented an AI assistant using OpenAI's GPT-4o model, increasing time spent using the product by 25%.
Research Intern | IIT Kharagpur Jun 2023 – Aug 2023
● Fine-tuned a pre-trained U-Net model on 300 ultrasound images, achieving 99.2% accuracy.
Masters of Computing, AI | National University of Singapore Aug 2024 – Dec 2025 ● GPA: 4.63 / 5.0
""" * 2  # comfortably above MIN_EXPERIENCE_CHARS

JOB_DESCRIPTION = ("Unravel Carbon needs an ML engineer to harden the reliability of our "
                   "emission-estimation models in production.")

GOOD_COVER = (
    "At Moneyflo I built an AI assistant on GPT-4o that increased time spent in the product "
    "by 25%, and at IIT Kharagpur I fine-tuned a U-Net to 99.2% accuracy on medical images. "
    "Today I work on AI guardrails for production systems at ST Engineering's R&D division, "
    "which maps directly to the reliability focus in your role description."
)


# ---------------------------------------------------------------------------
# Number grounding — the check that would have caught the fabricated "18%"
# ---------------------------------------------------------------------------

def test_fabricated_percentage_is_flagged():
    assert ungrounded_numbers("improved emission estimation by 18 %", EXPERIENCE) == ["18"]


def test_numbers_from_the_source_are_allowed():
    assert ungrounded_numbers("reached 99.2% accuracy on 300 images, +25%", EXPERIENCE) == []


def test_years_and_small_counts_are_exempt():
    assert ungrounded_numbers("three papers since 2019, led 4 engineers", EXPERIENCE) == []


def test_thousands_separators_normalise():
    assert ungrounded_numbers("served 2,000 users", "served 2000 users") == []


# ---------------------------------------------------------------------------
# Cover letter validator
# ---------------------------------------------------------------------------

def test_valid_cover_letter_passes():
    assert validate_cover_letter(GOOD_COVER, EXPERIENCE) == []


def test_cover_letter_with_invented_metric_is_rejected():
    bad = GOOD_COVER + " I also improved emission-factor estimation by 18 % in production."
    assert any("18" in p for p in validate_cover_letter(bad, EXPERIENCE))


def test_cover_letter_with_placeholder_text_is_rejected():
    """Verbatim shape of what the empty-experience run actually produced."""
    bad = GOOD_COVER + " (Please provide your detailed work experience so I can tailor this.)"
    assert any("placeholder" in p for p in validate_cover_letter(bad, EXPERIENCE))


def test_too_short_cover_letter_is_rejected():
    assert any("too short" in p for p in validate_cover_letter("Hire me.", EXPERIENCE))


# ---------------------------------------------------------------------------
# generate_cover_letter end to end (LLM mocked)
# ---------------------------------------------------------------------------

def _job():
    raw = SimpleNamespace(company="Unravel Carbon", description=JOB_DESCRIPTION)
    return SimpleNamespace(id="job-1", raw=raw)


def _profile():
    return SimpleNamespace(
        full_name="Jane Doe", email="candidate@example.com",
        phone_full="+6591234567", location="Singapore", linkedin_url=None,
        portfolio_url=None, bio="AI engineer.",
    )


def _dirs(tmp_path, experience: str | None):
    exp = tmp_path / "experiences"
    exp.mkdir()
    if experience is not None:
        (exp / "resume.txt").write_text(experience)
    return exp, tmp_path / "cover_letters"


def test_refuses_to_generate_without_experience(tmp_path):
    """The actual 2026-09-26 failure: empty experiences/ dir. Must refuse
    outright — and must not even call the LLM."""
    exp, cl = _dirs(tmp_path, experience=None)
    with patch.object(ai_engine, "invoke_llm") as llm:
        with pytest.raises(GenerationRejected, match="No usable experience"):
            ai_engine.generate_cover_letter(_job(), _profile(), exp, cl, llm_config=object())
    llm.assert_not_called()


CLEAN_CHECK = '{"unsupported": []}'


def _is_fact_check(prompt: str) -> bool:
    return "claims the applicant can't back up" in prompt


def test_only_the_cover_letter_is_written_from_the_jd_and_the_resume_text(tmp_path):
    """One cover letter per job (plus its fact check). Its prompt carries the
    job description (what the letter is customised to) and the experience
    files (what it may claim) — and no resume is produced."""
    exp, cl = _dirs(tmp_path, EXPERIENCE)
    prompts = []

    def fake_llm(prompt, cfg):
        prompts.append(prompt)
        return CLEAN_CHECK if _is_fact_check(prompt) else GOOD_COVER

    with patch.object(ai_engine, "invoke_llm", side_effect=fake_llm):
        cl_path = ai_engine.generate_cover_letter(_job(), _profile(), exp, cl, llm_config=object())

    assert len(prompts) == 2 and _is_fact_check(prompts[1])
    assert EXPERIENCE in prompts[1] and GOOD_COVER in prompts[1]
    assert JOB_DESCRIPTION in prompts[0] and EXPERIENCE in prompts[0]
    assert "cover letter" in prompts[0].lower() and "resume writer" not in prompts[0].lower()
    assert cl_path.read_text() == GOOD_COVER
    assert not list(tmp_path.rglob("*.pdf")) and not list(tmp_path.rglob("*.md"))
    assert not hasattr(ai_engine, "generate_documents") and not hasattr(ai_engine, "RESUME_PROMPT")


def test_rejected_cover_letter_is_retried_with_reasons_then_accepted(tmp_path):
    exp, cl = _dirs(tmp_path, EXPERIENCE)
    prompts = []

    def fake_llm(prompt, cfg):
        if _is_fact_check(prompt):
            return CLEAN_CHECK
        prompts.append(prompt)
        if len(prompts) == 1:
            return GOOD_COVER + " I improved emission-factor estimation by 18 % in production."
        return GOOD_COVER

    with patch.object(ai_engine, "invoke_llm", side_effect=fake_llm):
        cl_path = ai_engine.generate_cover_letter(_job(), _profile(), exp, cl, llm_config=object())

    assert "PREVIOUS ATTEMPT WAS REJECTED" in prompts[1] and "18" in prompts[1]
    assert cl_path.read_text() == GOOD_COVER


def test_fabricating_cover_letter_is_rejected_twice_and_nothing_is_written(tmp_path):
    """No cover letter is better than a fabricated one: the caller then sends
    the application with the resume alone (or the configured template)."""
    exp, cl = _dirs(tmp_path, EXPERIENCE)
    fabricated = GOOD_COVER + " I improved emission-factor estimation by 18 % in production."

    with patch.object(ai_engine, "invoke_llm", return_value=fabricated):
        with pytest.raises(GenerationRejected, match="Cover letter rejected"):
            ai_engine.generate_cover_letter(_job(), _profile(), exp, cl, llm_config=object())
    assert not cl.exists() or not list(cl.glob("*.txt"))


def test_generation_requests_low_temperature():
    captured = {}

    def fake_post(url, headers=None, json=None, timeout=None, params=None):
        captured["json"] = json
        return SimpleNamespace(status_code=200, json=lambda: {"choices": [{"message": {"content": "ok"}}]})

    cfg = SimpleNamespace(provider="groq", api_key="sk-x", model="")
    with patch.object(ai_engine.requests, "post", side_effect=fake_post):
        ai_engine.invoke_llm("hi", cfg)
    assert captured["json"]["temperature"] == ai_engine.GENERATION_TEMPERATURE


# ---------------------------------------------------------------------------
# Years-of-experience claims — grounded in EXPERIENCE only, never the JD
# ---------------------------------------------------------------------------

def test_years_claim_copied_from_the_jd_is_rejected():
    """Observed live: the first grounded run's output said "2+ years" —
    nothing in the resume states years of experience. The general number
    check can't catch this when the JD itself mentions the number."""
    assert unsupported_years_claims("AI engineer with 5+ years of experience", EXPERIENCE) == ["5+ years"]

    prompt_with_jd = EXPERIENCE + "\nJOB DESCRIPTION: 5+ years of Python required."
    letter = GOOD_COVER + " I bring 5+ years of exactly this work."
    problems = validate_cover_letter(letter, prompt_with_jd, EXPERIENCE)
    assert any("years of experience" in p for p in problems)


def test_years_claim_stated_in_experience_is_allowed():
    experience = EXPERIENCE + "\n● 4 years building production ML systems."
    assert unsupported_years_claims("brings 4 years of production ML", experience) == []


# ---------------------------------------------------------------------------
# The LLM fact check (live 2026-10-07: a letter claimed "monitoring hooks for
# model drift" and "mentored junior engineers", none of it in the resume, and
# the number/placeholder checks passed it)
# ---------------------------------------------------------------------------

def test_a_flagged_claim_is_cut_out_when_the_rest_still_passes(tmp_path):
    """Trimming only removes text, so the letter can't gain a claim; it's
    re-checked before it's kept. No regeneration needed."""
    exp, cl = _dirs(tmp_path, EXPERIENCE)
    padded = GOOD_COVER + " I have mentored junior engineers on experiment tracking."
    letters, checks = [], []

    def fake_llm(prompt, cfg):
        if _is_fact_check(prompt):
            checks.append(prompt)
            return ('{"unsupported": ["mentored junior engineers on experiment tracking"]}'
                    if "mentored" in prompt else CLEAN_CHECK)
        letters.append(prompt)
        return padded

    with patch.object(ai_engine, "invoke_llm", side_effect=fake_llm):
        cl_path = ai_engine.generate_cover_letter(_job(), _profile(), exp, cl, llm_config=object())

    assert len(letters) == 1 and len(checks) == 2           # one letter, checked before and after
    assert "mentored" not in cl_path.read_text() and cl_path.read_text() == GOOD_COVER.strip()


def test_when_trimming_leaves_too_little_the_letter_is_regenerated_with_the_claims_named(tmp_path):
    exp, cl = _dirs(tmp_path, EXPERIENCE)
    padded = "I have mentored junior engineers and owned model monitoring at scale. " * 6
    letters = []

    def fake_llm(prompt, cfg):
        if _is_fact_check(prompt):
            return ('{"unsupported": ["mentored junior engineers and owned model monitoring at scale"]}'
                    if "mentored" in prompt.split("COVER LETTER:")[-1] else CLEAN_CHECK)
        letters.append(prompt)
        return padded if len(letters) == 1 else GOOD_COVER

    with patch.object(ai_engine, "invoke_llm", side_effect=fake_llm):
        cl_path = ai_engine.generate_cover_letter(_job(), _profile(), exp, cl, llm_config=object())

    assert len(letters) == 2 and "PREVIOUS ATTEMPT WAS REJECTED" in letters[1]
    assert "mentored junior engineers" in letters[1] and cl_path.read_text() == GOOD_COVER


def test_without_claims_drops_only_the_matching_sentences():
    letter = ("I built a RAG system with Pinecone. I mentored junior engineers on testing.\n\n"
              "At Acme I worked on guardrails. I also led a team of five.")
    out = ai_engine.without_claims(letter, ["mentored junior engineers on testing", "led a team of five"])
    assert out == "I built a RAG system with Pinecone.\n\nAt Acme I worked on guardrails."


def test_a_letter_that_keeps_inventing_claims_is_rejected(tmp_path):
    exp, cl = _dirs(tmp_path, EXPERIENCE)

    def fake_llm(prompt, cfg):
        if _is_fact_check(prompt):
            return 'Here you go: {"unsupported": ["monitoring hooks for model drift"]}'
        return GOOD_COVER

    with patch.object(ai_engine, "invoke_llm", side_effect=fake_llm):
        with pytest.raises(GenerationRejected, match="model drift"):
            ai_engine.generate_cover_letter(_job(), _profile(), exp, cl, llm_config=object())


def test_an_unreadable_fact_check_fails_closed(tmp_path):
    exp, cl = _dirs(tmp_path, EXPERIENCE)

    def fake_llm(prompt, cfg):
        return "Looks fine to me!" if _is_fact_check(prompt) else GOOD_COVER

    with patch.object(ai_engine, "invoke_llm", side_effect=fake_llm):
        with pytest.raises(GenerationRejected, match="couldn't be read"):
            ai_engine.generate_cover_letter(_job(), _profile(), exp, cl, llm_config=object())


def test_the_fact_check_only_runs_once_the_mechanical_checks_pass(tmp_path):
    exp, cl = _dirs(tmp_path, EXPERIENCE)
    calls = []

    def fake_llm(prompt, cfg):
        calls.append("check" if _is_fact_check(prompt) else "letter")
        return GOOD_COVER + " It cut costs by 37 %."      # invented number: fails mechanically

    with patch.object(ai_engine, "invoke_llm", side_effect=fake_llm):
        with pytest.raises(GenerationRejected):
            ai_engine.generate_cover_letter(_job(), _profile(), exp, cl, llm_config=object())
    assert calls == ["letter", "letter"]

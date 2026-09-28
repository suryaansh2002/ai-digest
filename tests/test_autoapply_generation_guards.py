"""Guards on resume/cover-letter generation (autoapply/ai_engine.py), added
2026-09-26 after a real run generated from an EMPTY experience directory: the
resumes were a bare name plus placeholder text ("Please provide your detailed
work experience..."), and a cover letter fabricated a project and an "18%"
improvement that appear nowhere in the owner's resume. These tests pin down
that nothing like that can be produced silently again. invoke_llm is mocked
throughout — no network.
"""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import patch

import pytest

from autoapply import ai_engine
from autoapply.ai_engine import (
    GenerationRejected,
    ungrounded_numbers,
    validate_cover_letter,
    validate_resume,
)

EXPERIENCE = """Senior AI Engineer | ST Engineering, R&D Division May 2026 – Present | Singapore
● Working on securing AI guardrails to ensure safe, reliable behavior of production AI systems.
Full Stack Developer | Moneyflo Mar 2023 – Jul 2024 | Remote
● Implemented an AI assistant using OpenAI's GPT-4o model, increasing time spent using the product by 25%.
Research Intern | IIT Kharagpur Jun 2023 – Aug 2023
● Fine-tuned a pre-trained U-Net model on 300 ultrasound images, achieving 99.2% accuracy.
Masters of Computing, AI | National University of Singapore Aug 2024 – Dec 2025 ● GPA: 4.63 / 5.0
""" * 2  # comfortably above MIN_EXPERIENCE_CHARS

GOOD_RESUME = """# Suryaansh Rathinam
suryaansh2002@gmail.com | +6582782863 | Singapore

## Summary
AI engineer building production LLM systems.

## Experience
### Senior AI Engineer — ST Engineering (2026 - Present)
- Securing AI guardrails for production AI systems
### Full Stack Developer — Moneyflo (2023 - 2024)
- Built a GPT-4o assistant that increased product time-in-use by 25%
### Research Intern — IIT Kharagpur (2023)
- Fine-tuned U-Net on 300 ultrasound images to 99.2% accuracy
"""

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
# Resume / cover letter validators
# ---------------------------------------------------------------------------

def test_valid_resume_passes():
    # In real use the validator's source is the FULL prompt, whose APPLICANT
    # block carries the phone number the contact line repeats.
    prompt_like_source = EXPERIENCE + "\nPhone: +6582782863"
    assert validate_resume(GOOD_RESUME, prompt_like_source) == []


def test_resume_with_placeholder_text_is_rejected():
    """Verbatim shape of what the empty-experience run actually produced."""
    bad = ("**Suryaansh Rathinam**\n\n**Experience**\n"
           "*(Please provide your detailed work experience so I can tailor this section.)*")
    problems = validate_resume(bad, EXPERIENCE)
    assert any("placeholder" in p for p in problems)
    assert any("Experience" in p for p in problems)
    assert any("bullet" in p for p in problems)


def test_resume_with_invented_metric_is_rejected():
    bad = GOOD_RESUME + "- Cut inference cost by 43%\n"
    assert any("43" in p for p in validate_resume(bad, EXPERIENCE))


def test_valid_cover_letter_passes():
    assert validate_cover_letter(GOOD_COVER, EXPERIENCE) == []


def test_cover_letter_with_invented_metric_is_rejected():
    bad = GOOD_COVER + " I also improved emission-factor estimation by 18 % in production."
    assert any("18" in p for p in validate_cover_letter(bad, EXPERIENCE))


# ---------------------------------------------------------------------------
# generate_documents end to end (LLM mocked)
# ---------------------------------------------------------------------------

def _job():
    raw = SimpleNamespace(company="Unravel Carbon", description="We need an ML engineer.")
    return SimpleNamespace(id="job-1", raw=raw)


def _profile():
    return SimpleNamespace(
        full_name="Suryaansh Rathinam", email="suryaansh2002@gmail.com",
        phone_full="+6582782863", location="Singapore", linkedin_url=None,
        portfolio_url=None, bio="AI engineer.",
    )


def _dirs(tmp_path, experience: str | None):
    exp = tmp_path / "experiences"
    exp.mkdir()
    if experience is not None:
        (exp / "resume.txt").write_text(experience)
    return exp, tmp_path / "resumes", tmp_path / "cover_letters"


def test_refuses_to_generate_without_experience(tmp_path):
    """The actual 2026-09-26 failure: empty experiences/ dir. Must refuse
    outright — and must not even call the LLM."""
    exp, res, cl = _dirs(tmp_path, experience=None)
    with patch.object(ai_engine, "invoke_llm") as llm:
        with pytest.raises(GenerationRejected, match="No usable experience"):
            ai_engine.generate_documents(_job(), _profile(), exp, res, cl, llm_config=object())
    llm.assert_not_called()


def test_rejected_resume_is_retried_with_reasons_then_accepted(tmp_path):
    exp, res, cl = _dirs(tmp_path, EXPERIENCE)
    prompts = []

    def fake_llm(prompt, cfg):
        prompts.append(prompt)
        if len(prompts) == 1:
            return "# Suryaansh\n(Please provide your experience)"  # rejected
        if len(prompts) == 2:
            return GOOD_RESUME
        return GOOD_COVER

    with patch.object(ai_engine, "invoke_llm", side_effect=fake_llm):
        resume_pdf, cl_path, meta = ai_engine.generate_documents(
            _job(), _profile(), exp, res, cl, llm_config=object(),
        )

    assert resume_pdf.exists()
    assert "PREVIOUS ATTEMPT WAS REJECTED" in prompts[1]
    assert cl_path is not None and cl_path.read_text() == GOOD_COVER


def test_resume_rejected_twice_raises(tmp_path):
    exp, res, cl = _dirs(tmp_path, EXPERIENCE)
    with patch.object(ai_engine, "invoke_llm", return_value="# Name\nnothing here"):
        with pytest.raises(GenerationRejected, match="Resume rejected"):
            ai_engine.generate_documents(_job(), _profile(), exp, res, cl, llm_config=object())
    assert not list(res.glob("*.pdf"))  # nothing written for a rejected resume


def test_fabricating_cover_letter_is_dropped_not_sent(tmp_path):
    """No cover letter is better than a fabricated one: the resume still goes
    through, the cover letter comes back as None."""
    exp, res, cl = _dirs(tmp_path, EXPERIENCE)
    fabricated = GOOD_COVER + " I improved emission-factor estimation by 18 % in production."
    responses = iter([GOOD_RESUME, fabricated, fabricated])

    with patch.object(ai_engine, "invoke_llm", side_effect=lambda p, c: next(responses)):
        resume_pdf, cl_path, _ = ai_engine.generate_documents(
            _job(), _profile(), exp, res, cl, llm_config=object(),
        )

    assert resume_pdf.exists()
    assert cl_path is None
    assert not list(cl.glob("*.txt"))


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
    """Observed live: the first grounded run's summary said "2+ years" —
    nothing in the resume states years of experience. The general number
    check can't catch this when the JD itself mentions the number."""
    from autoapply.ai_engine import unsupported_years_claims
    assert unsupported_years_claims("AI engineer with 5+ years of experience", EXPERIENCE) == ["5+ years"]

    prompt_with_jd = EXPERIENCE + "\nJOB DESCRIPTION: 5+ years of Python required."
    resume = GOOD_RESUME.replace("AI engineer building", "AI engineer with 5+ years building")
    problems = validate_resume(resume, prompt_with_jd + "\nPhone: +6582782863", EXPERIENCE)
    assert any("years of experience" in p for p in problems)


def test_years_claim_stated_in_experience_is_allowed():
    from autoapply.ai_engine import unsupported_years_claims
    experience = EXPERIENCE + "\n● 4 years building production ML systems."
    assert unsupported_years_claims("brings 4 years of production ML", experience) == []

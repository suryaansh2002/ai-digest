"""AI Engine — generates tailored resumes and cover letters via LLM APIs.

Ported from the forked AutoApply's core/ai_engine.py, with Groq added per
Phase 3 of the plan (docs/decisions.md's "Planned: AutoApply merge" section). Kept
synchronous (`requests`, not `httpx`) deliberately: this is called from the
Playwright bot loop's background thread (Phase 1's merge-strategy decision —
Playwright's sync API stays in a dedicated thread, not converted to async), so
there's no event loop here to block. If a FastAPI route ever needs to call
this directly (e.g. "validate API key"), wrap the call in
`starlette.concurrency.run_in_threadpool`.

Model choice is deliberately NOT hardcoded (plan Phase 3.3) — `DEFAULT_MODELS`
is only the fallback when `llm_config.model` is empty; override via config.
"""

from __future__ import annotations

import logging
import re
import time
from datetime import datetime
from pathlib import Path

import requests

logger = logging.getLogger(__name__)

# Providers default to temperature ~1.0 (Groq included), which is high for text
# that must stay strictly factual — resumes and cover letters are grounding
# tasks, not creative writing.
GENERATION_TEMPERATURE = 0.3

# Default models per provider — used only when llm_config.model is unset.
DEFAULT_MODELS = {
    "anthropic": "claude-sonnet-4-20250514",
    "openai": "gpt-4o",
    "google": "gemini-2.0-flash",
    "deepseek": "deepseek-chat",
    # Matches the model already live elsewhere in this repo (app/config.py,
    # todo_bot/config.py) — avoids re-discovering that Groq decommissions
    # models without notice (llama-3.3-70b-versatile silently 404'd; see
    # docs/decisions.md's "Models:" note under the digest's Groq section).
    "groq": "openai/gpt-oss-120b",
}

# API endpoints per provider
API_ENDPOINTS = {
    "anthropic": "https://api.anthropic.com/v1/messages",
    "openai": "https://api.openai.com/v1/chat/completions",
    "google": "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
    "deepseek": "https://api.deepseek.com/v1/chat/completions",
    # OpenAI-compatible chat-completions endpoint — same request/response shape
    # as openai/deepseek, so it reuses _call_openai_compatible below.
    "groq": "https://api.groq.com/openai/v1/chat/completions",
}

RESUME_PROMPT = """
You are an expert resume writer. Create a tailored, ATS-optimised resume for this specific job.

Instructions:
- Read ALL experience files below carefully
- Select only experiences and skills most relevant to THIS job
- Quantify achievements wherever numbers appear in the raw notes
- Use strong action verbs
- Keep content to one page worth of text
- Do NOT invent or exaggerate anything not present in the experience files
- Every employer, job title, date, project, technology, and number you write MUST appear in the
  experience files below. Never add a metric, percentage, or claim they do not state — not even a
  plausible one.
- Never output placeholder or instructional text (e.g. "Please provide...", "[Company]"). If a
  section has no data, omit it entirely.

Output format — Markdown only, no preamble, no explanation:

# [Full Name]
[email] | [phone] | [location] | [linkedin if provided] | [portfolio if provided]

## Summary
2-3 sentences tailored specifically to this role and company.

## Experience
### [Job Title] — [Company] ([Start Year] - [End Year or Present])
- Achievement bullet using numbers where available
- Achievement bullet
...

## Skills
Comma-separated, relevant skills only.

## Education
[Degree] — [Institution] ([Year])

Omit any section for which there is no information.

---
EXPERIENCE FILES:
{experience_files_content}

---
JOB DESCRIPTION:
{job_description}

---
APPLICANT:
Name: {full_name}
Email: {email}
Phone: {phone}
Location: {location}
LinkedIn: {linkedin_url}
Portfolio: {portfolio_url}
"""

KB_RESUME_PROMPT = """
You are an expert resume writer. Create a polished, ATS-optimised resume using ONLY the data provided below.

STRICT RULES:
- Use ONLY the experiences, skills, education, projects, and certifications listed below
- Do NOT invent, fabricate, or embellish ANY information
- Do NOT add companies, roles, skills, or achievements not present in the data
- Do NOT guess dates, locations, or titles — use exactly what is provided
- You MAY rephrase and reword bullets for clarity, readability, impact, and ATS optimization
- You MAY use synonyms from the job description to better align bullet phrasing
- You MAY combine or split related bullets from the same role for better flow
- You MAY reorder content to best match the job description
- You MAY omit entries that are clearly irrelevant to this specific job
- Quantify achievements where numbers are already present in the data

PAGE LENGTH RULES — THIS IS CRITICAL:
- The resume MUST fill exactly ONE full US Letter page (no more, no less)
- Use the highest-ranked data first, then include lower-ranked data until the page is full
- Every experience role MUST have at least 2 bullet points — expand by rephrasing or splitting if needed
- If space remains, add more bullet points to the most relevant roles or include additional projects
- If too long, trim the least relevant bullets from the bottom — but keep at least 2 per role

Output format — Markdown only, no preamble, no explanation:

# {full_name}
{email} | {phone} | {location}{linkedin_line}

## Summary
{summary_text}

## Education
### [Institution] | [Location]
[Degree] | [Dates]

## Skills
**[Category]**: [comma-separated skills]

## Experience
### [Company] | [Location]
**[Job Title]** | [Dates]
- Achievement bullet (from provided data only)
- At least 2 bullets per role

## Projects
### [Project Name]
- Description bullet (from provided data only)

## Certifications
- [Certification name]

Omit any section that has no data.

---
JOB DESCRIPTION:
{job_description}

---
PROVIDED RESUME DATA (use ONLY this — do not add anything else):

{kb_data}
"""

COVER_LETTER_PROMPT = """
You are an expert career coach. Write a cover letter for this job application.

Instructions:
- 3 paragraphs, professional but not stiff
- Reference specific details from the job description
- Use relevant experiences from the experience files
- Use ONLY facts from the experience files: every employer, project, technology, and number you
  mention must appear there. Never invent metrics, projects, or responsibilities, even plausible
  ones tailored to this job — if the experience files do not support a point, leave it out.
- You may reference the job description's requirements, but never claim experience with something
  the experience files do not mention.
- Do NOT use filler phrases like "I am excited to apply" or "I am a perfect fit"
- Do NOT repeat the resume — add context and personality
- Match tone to the company culture inferred from the job description
- Output ONLY the cover letter body — no date, no address, no salutation header, no sign-off

---
EXPERIENCE FILES:
{experience_files_content}

---
JOB DESCRIPTION:
{job_description}

---
APPLICANT:
Name: {full_name}
Bio / tone preference: {bio}
"""

PROVIDERS = ("anthropic", "google", "openai", "deepseek", "groq")


def check_ai_available(llm_config) -> bool:
    """True if an LLM provider is configured with an API key."""
    if not llm_config:
        return False
    return bool(llm_config.provider and llm_config.api_key)


def validate_api_key(provider: str, api_key: str, model: str | None = None) -> bool:
    """Validate an API key by making a minimal test request."""
    model = model or DEFAULT_MODELS.get(provider, "")
    try:
        _call_llm(provider, api_key, model, "Reply with OK", timeout=15)
        return True
    except Exception as e:
        logger.debug("API key validation failed for %s: %s", provider, e)
        return False


# Retry configuration
MAX_RETRIES = 3
RETRY_BASE_DELAY = 1.0  # seconds
RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}


def _call_llm(
    provider: str,
    api_key: str,
    model: str,
    prompt: str,
    timeout: int = 120,
) -> str:
    """Call an LLM API with retry and exponential backoff.

    Retries up to MAX_RETRIES times on transient errors (429, 5xx, network
    errors) with exponential backoff (1s, 2s, 4s). Non-retryable errors
    (400, 401, 403, 404) fail immediately.
    """
    def call_fn() -> str:
        if provider == "anthropic":
            return _call_anthropic(api_key, model, prompt, timeout)
        elif provider == "google":
            return _call_google(api_key, model, prompt, timeout)
        elif provider in ("openai", "deepseek", "groq"):
            return _call_openai_compatible(provider, api_key, model, prompt, timeout)
        raise RuntimeError(f"Unsupported LLM provider: {provider}")

    if provider not in PROVIDERS:
        raise RuntimeError(f"Unsupported LLM provider: {provider}")

    last_error: Exception | None = None
    for attempt in range(MAX_RETRIES + 1):
        try:
            return call_fn()
        except RuntimeError as e:
            last_error = e
            error_msg = str(e)
            if any(f"({code})" in error_msg for code in (400, 401, 403, 404)):
                raise
            if attempt < MAX_RETRIES:
                delay = RETRY_BASE_DELAY * (2 ** attempt)
                logger.warning(
                    "LLM call attempt %d/%d failed (%s), retrying in %.1fs...",
                    attempt + 1, MAX_RETRIES + 1, e, delay,
                )
                time.sleep(delay)
        except (requests.ConnectionError, requests.Timeout) as e:
            last_error = e
            if attempt < MAX_RETRIES:
                delay = RETRY_BASE_DELAY * (2 ** attempt)
                logger.warning(
                    "LLM call attempt %d/%d failed (%s), retrying in %.1fs...",
                    attempt + 1, MAX_RETRIES + 1, type(e).__name__, delay,
                )
                time.sleep(delay)

    raise RuntimeError(f"LLM call failed after {MAX_RETRIES + 1} attempts: {last_error}")


def _call_anthropic(api_key: str, model: str, prompt: str, timeout: int) -> str:
    resp = requests.post(
        API_ENDPOINTS["anthropic"],
        headers={
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        },
        json={
            "model": model,
            "max_tokens": 8192,
            "temperature": GENERATION_TEMPERATURE,
            "messages": [{"role": "user", "content": prompt}],
        },
        timeout=timeout,
    )
    if resp.status_code != 200:
        _raise_api_error("Anthropic", resp)
    data = resp.json()
    return str(data["content"][0]["text"]).strip()


def _call_openai_compatible(
    provider: str, api_key: str, model: str, prompt: str, timeout: int
) -> str:
    """OpenAI-compatible chat-completions API — OpenAI, DeepSeek, and Groq all
    speak this exact request/response shape."""
    resp = requests.post(
        API_ENDPOINTS[provider],
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        json={
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": 8192,
            "temperature": GENERATION_TEMPERATURE,
        },
        timeout=timeout,
    )
    if resp.status_code != 200:
        _raise_api_error(provider.title(), resp)
    data = resp.json()
    return str(data["choices"][0]["message"]["content"]).strip()


def _call_google(api_key: str, model: str, prompt: str, timeout: int) -> str:
    url = API_ENDPOINTS["google"].format(model=model)
    resp = requests.post(
        url,
        params={"key": api_key},
        headers={"Content-Type": "application/json"},
        json={
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"maxOutputTokens": 4096, "temperature": GENERATION_TEMPERATURE},
        },
        timeout=timeout,
    )
    if resp.status_code != 200:
        _raise_api_error("Google", resp)
    data = resp.json()
    return str(data["candidates"][0]["content"]["parts"][0]["text"]).strip()


def _raise_api_error(provider: str, resp: requests.Response) -> None:
    try:
        body = resp.json()
        msg = body.get("error", {})
        if isinstance(msg, dict):
            msg = msg.get("message", resp.text)
    except Exception as e:
        logger.debug("Failed to parse API error response: %s", e)
        msg = resp.text
    raise RuntimeError(f"{provider} API error ({resp.status_code}): {msg}")


def invoke_llm(prompt: str, llm_config, timeout_seconds: int = 120) -> str:
    """Generate text using the configured LLM provider."""
    if not llm_config or not llm_config.api_key:
        raise RuntimeError(
            "No AI provider configured. Add an API key in Settings -> AI Provider."
        )

    provider = llm_config.provider
    api_key = llm_config.api_key
    model = llm_config.model or DEFAULT_MODELS.get(provider, "")

    return _call_llm(provider, api_key, model, prompt, timeout_seconds)


def read_all_experience_files(experience_dir: Path) -> str:
    """Read all .txt files from experience directory, excluding README.txt."""
    if not experience_dir.exists():
        return ""

    parts: list[str] = []
    for f in sorted(experience_dir.glob("*.txt")):
        if f.name.lower() == "readme.txt":
            continue
        try:
            content = f.read_text(encoding="utf-8")
            parts.append(f"=== {f.name} ===\n{content}")
        except (UnicodeDecodeError, OSError) as e:
            logger.warning("Skipping unreadable experience file %s: %s", f.name, e)

    return "\n\n".join(parts)


# Below this, the experience files can't meaningfully ground a resume — and
# with nothing to ground it, the model fabricates (observed 2026-09-26: an
# empty experiences/ dir produced a cover letter claiming an invented "18%"
# improvement on an invented project at the owner's real employer).
MIN_EXPERIENCE_CHARS = 300

_PLACEHOLDER_RE = re.compile(
    r"please provide|lorem ipsum|"
    r"\[(?:full name|name|email|phone|location|job title|company|degree|institution|"
    r"year|start year|end year|dates?)\]",
    re.IGNORECASE,
)
_NUMBER_RE = re.compile(r"\d+(?:[.,]\d+)*")
_BULLET_RE = re.compile(r"^\s*(?:[-*•●])\s+\S", re.MULTILINE)


class GenerationRejected(RuntimeError):
    """Generated text failed validation (or there was nothing to ground it on).
    Callers must not send such output anywhere — see bot_loop._generate_docs."""


def _numbers_in(text: str) -> set[str]:
    return {m.group(0).replace(",", "") for m in _NUMBER_RE.finditer(text)}


def ungrounded_numbers(generated: str, source: str) -> list[str]:
    """Numbers in `generated` that appear nowhere in `source` (the full prompt
    the model was given). Fabricated metrics are the most damaging kind of
    hallucination in an application and the easiest to check mechanically.
    Exempt: 4-digit years and small whole counts (<=10), which the source
    often spells out in words ("three publications")."""
    allowed = _numbers_in(source)
    bad = []
    for n in sorted(_numbers_in(generated)):
        if n in allowed:
            continue
        if "." not in n and n.isdigit():
            value = int(n)
            if value <= 10 or (len(n) == 4 and 1950 <= value <= 2039):
                continue
        bad.append(n)
    return bad


_YEARS_CLAIM_RE = re.compile(r"\b(\d+)\s*\+?\s*(?:years?|yrs?)\b", re.IGNORECASE)


def unsupported_years_claims(generated: str, experience: str) -> list[str]:
    """"N years"/"N+ years" claims in `generated` that the EXPERIENCE text
    itself doesn't make. Checked against experience only, never the job
    description: the classic fabrication is restating the JD's "5+ years
    required" as a claim about the candidate — and the general number check
    can't catch that, since the JD is part of the prompt (the first real
    grounded generation, 2026-09-26, invented "2+ years" this way)."""
    supported = {m.group(1) for m in _YEARS_CLAIM_RE.finditer(experience)}
    return [m.group(0) for m in _YEARS_CLAIM_RE.finditer(generated) if m.group(1) not in supported]


def validate_resume(md: str, source: str, experience: str = "") -> list[str]:
    problems = []
    lines = [ln for ln in md.splitlines() if ln.strip()]
    if not lines or not lines[0].lstrip().startswith("# "):
        problems.append('must start with the applicant\'s name as a "# " heading')
    if not re.search(r"^##\s+experience\b", md, re.IGNORECASE | re.MULTILINE):
        problems.append('missing a "## Experience" section')
    if len(_BULLET_RE.findall(md)) < 3:
        problems.append("fewer than 3 bullet points — experience is missing or empty")
    if _PLACEHOLDER_RE.search(md):
        problems.append("contains placeholder/instructional text instead of real content")
    bad = ungrounded_numbers(md, source)
    if bad:
        problems.append(f"contains numbers not present in the experience files: {', '.join(bad)}")
    claims = unsupported_years_claims(md, experience)
    if claims:
        problems.append(
            f"claims years of experience the experience files never state: {', '.join(claims)} "
            "— do not state a number of years at all"
        )
    return problems


def validate_cover_letter(text: str, source: str, experience: str = "") -> list[str]:
    problems = []
    if len(text.strip()) < 300:
        problems.append("too short to be a real cover letter")
    if _PLACEHOLDER_RE.search(text):
        problems.append("contains placeholder/instructional text instead of real content")
    bad = ungrounded_numbers(text, source)
    if bad:
        problems.append(f"contains numbers not present in the experience files: {', '.join(bad)}")
    claims = unsupported_years_claims(text, experience)
    if claims:
        problems.append(
            f"claims years of experience the experience files never state: {', '.join(claims)} "
            "— do not state a number of years at all"
        )
    return problems


_RETRY_SUFFIX = """

---
YOUR PREVIOUS ATTEMPT WAS REJECTED for these reasons:
{problems}
Produce a corrected version. Use ONLY facts and numbers that appear above."""


def _generate_validated(
    prompt: str, llm_config, validate, label: str, experience: str, attempts: int = 2,
) -> str:
    """invoke_llm + validate, retrying once with the specific rejection reasons.
    Raises GenerationRejected if every attempt fails validation. `prompt` is the
    grounding source for numbers; `experience` alone for years-of-experience
    claims (see unsupported_years_claims)."""
    problems: list[str] = []
    for attempt in range(1, attempts + 1):
        p = prompt if attempt == 1 else prompt + _RETRY_SUFFIX.format(
            problems="\n".join(f"- {x}" for x in problems)
        )
        text = invoke_llm(p, llm_config)
        problems = validate(text, prompt, experience)
        if not problems:
            return text
        logger.warning("%s attempt %d/%d rejected: %s", label, attempt, attempts, "; ".join(problems))
    raise GenerationRejected(f"{label} rejected after {attempts} attempts: {'; '.join(problems)}")


def generate_documents(
    job,
    profile,
    experience_dir: Path,
    output_dir_resumes: Path,
    output_dir_cover_letters: Path,
    llm_config=None,
    skip_cover_letter: bool = False,
) -> tuple[Path, Path | None, dict]:
    """Generate a tailored resume (and cover letter) for one job.

    Raises GenerationRejected if there is no real experience data to ground on,
    or if the resume fails validation twice — callers fall back to the owner's
    base resume rather than sending anything unvalidated. A rejected cover
    letter is dropped (cl_path=None) rather than failing the whole job: no
    cover letter is better than a fabricated one.
    """
    from autoapply.resume_renderer import render_resume_to_pdf

    experience_content = read_all_experience_files(experience_dir)
    if len(experience_content.strip()) < MIN_EXPERIENCE_CHARS:
        raise GenerationRejected(
            f"No usable experience data in {experience_dir} "
            f"({len(experience_content.strip())} chars) — refusing to generate; "
            "run scripts/seed_profile.py to import your resume."
        )

    safe_company = re.sub(r"[^a-zA-Z0-9]+", "-", job.raw.company).strip("-").lower()
    date_str = datetime.now().strftime("%Y-%m-%d")
    base_name = f"{job.id}_{safe_company}_{date_str}"

    output_dir_resumes.mkdir(parents=True, exist_ok=True)
    output_dir_cover_letters.mkdir(parents=True, exist_ok=True)

    llm_provider = getattr(llm_config, "provider", None) if llm_config else None
    llm_model = getattr(llm_config, "model", None) if llm_config else None

    resume_md_text = _generate_validated(RESUME_PROMPT.format(
        experience_files_content=experience_content,
        job_description=job.raw.description,
        full_name=profile.full_name,
        email=profile.email,
        phone=profile.phone_full,
        location=profile.location,
        linkedin_url=profile.linkedin_url or "N/A",
        portfolio_url=profile.portfolio_url or "N/A",
    ), llm_config, validate_resume, "Resume", experience_content)

    resume_md_path = output_dir_resumes / f"{base_name}.md"
    resume_pdf_path = output_dir_resumes / f"{base_name}.pdf"
    resume_md_path.write_text(resume_md_text, encoding="utf-8")
    render_resume_to_pdf(resume_md_text, resume_pdf_path)

    cl_path = None
    if not skip_cover_letter:
        try:
            cover_letter_text = _generate_validated(COVER_LETTER_PROMPT.format(
                experience_files_content=experience_content,
                job_description=job.raw.description,
                full_name=profile.full_name,
                bio=profile.bio,
            ), llm_config, validate_cover_letter, "Cover letter", experience_content)
        except GenerationRejected as e:
            logger.warning("Dropping cover letter for %s: %s", job.raw.company, e)
        else:
            cl_path = output_dir_cover_letters / f"{base_name}.txt"
            cl_path.write_text(cover_letter_text, encoding="utf-8")

    version_meta = {
        "resume_md_path": str(resume_md_path),
        "resume_pdf_path": str(resume_pdf_path),
        "llm_provider": llm_provider,
        "llm_model": llm_model,
    }

    return resume_pdf_path, cl_path, version_meta


def _format_kb_data_for_prompt(context: dict) -> str:
    """Format structured KB context into a text block for the LLM prompt."""
    lines: list[str] = []

    for entry in context.get("education", []):
        inst = entry.get("institution", "")
        loc = entry.get("location", "")
        degree = entry.get("degree", "")
        dates = entry.get("dates", "")
        lines.append(f"EDUCATION: {inst} | {loc} | {degree} | {dates}")

    for group in context.get("skills", []):
        cat = group.get("category", "")
        entries = group.get("entries", "")
        lines.append(f"SKILLS ({cat}): {entries}")

    for comp in context.get("experience", []):
        company = comp.get("company", "")
        loc = comp.get("location", "")
        for role in comp.get("roles", []):
            title = role.get("title", "")
            dates = role.get("dates", "")
            lines.append(f"EXPERIENCE: {company} | {loc} | {title} | {dates}")
            for bullet in role.get("bullets", []):
                lines.append(f"  - {bullet}")

    for proj in context.get("projects", []):
        name = proj.get("name", "")
        lines.append(f"PROJECT: {name}")
        for bullet in proj.get("bullets", []):
            lines.append(f"  - {bullet}")

    for entry in context.get("certifications", []):
        lines.append(f"CERTIFICATION: {entry.get('text', '')}")

    return "\n".join(lines)


def generate_resume_from_kb(context: dict, jd_text: str, llm_config) -> str:
    """Generate a resume markdown from structured KB data via LLM."""
    kb_data = _format_kb_data_for_prompt(context)
    summary = context.get("summary", "")
    linkedin = context.get("linkedin_url", "")
    linkedin_line = f" | {linkedin}" if linkedin else ""

    prompt = KB_RESUME_PROMPT.format(
        full_name=context.get("name", ""),
        email=context.get("email", ""),
        phone=context.get("phone", ""),
        location=context.get("location", ""),
        linkedin_line=linkedin_line,
        summary_text=summary if summary else "Write a 2-3 sentence summary tailored to the job, based ONLY on the provided data.",
        job_description=jd_text,
        kb_data=kb_data,
    )

    return invoke_llm(prompt, llm_config)

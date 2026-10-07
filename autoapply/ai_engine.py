"""AI Engine — writes a cover letter per job via LLM APIs.

The resume is never rewritten: the owner's real PDF is sent as-is (see
docs/decisions.md, "Base resume as-is; only the cover letter is written per
job"). The cover letter is written from the job description, grounded in the
resume's text (the experience files), and validated before it's used.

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

import json
import logging
import re
import time
from datetime import datetime
from pathlib import Path

import requests

logger = logging.getLogger(__name__)

# Providers default to temperature ~1.0 (Groq included), which is high for text
# that must stay strictly factual — a cover letter is a grounding task, not
# creative writing.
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

COVER_LETTER_PROMPT = """
You are an expert career coach. Write a cover letter for this job application.

Instructions:
- 2-3 paragraphs, professional but not stiff. Two fully supported paragraphs beat three with
  padding
- Reference specific details from the job description: the role, the team's focus, and the
  requirements this applicant actually meets
- Use relevant experiences from the experience files (the applicant's real resume)
- Use ONLY facts from the experience files: every employer, project, technology, and number you
  mention must appear there. Never invent metrics, projects, or responsibilities, even plausible
  ones tailored to this job — if the experience files do not support a point, leave it out.
- You may reference the job description's requirements, but never claim experience with something
  the experience files do not mention.
- Keep each role as the experience files describe it: "working on" stays "working on", never
  "lead" or "own"; a project is described with the tools listed for THAT project.
- No claims about working style, collaboration, mentoring, leadership or engineering practices
  (monitoring, testing, versioning, compliance…) unless the experience files state them. Don't
  pad the letter with what the job wants to hear: an unsupported claim gets the letter rejected.
- Do NOT use filler phrases like "I am excited to apply" or "I am a perfect fit"
- Do NOT repeat the resume (it's attached as-is) — add context and personality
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


# Below this, the experience files can't meaningfully ground a cover letter —
# and with nothing to ground it, the model fabricates (observed 2026-09-26: an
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


class GenerationRejected(RuntimeError):
    """Generated text failed validation (or there was nothing to ground it on).
    Callers must not send such output anywhere — see bot_loop._prepare_docs."""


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


FACT_CHECK_PROMPT = """
You are checking a cover letter for claims the applicant can't back up.

List every statement in the COVER LETTER about the applicant (experience, responsibilities, skills,
tools, achievements, working style such as mentoring or collaborating with other teams) that the
RESUME does not support. A claim is supported only if the resume states it, or something clearly
equivalent. Before flagging anything, search the WHOLE resume for it, including the skills list
and the projects section:
- a tool or technology named anywhere in the resume (a skills list counts) supports a claim of
  having used it;
- a project or role listed in the resume supports a claim of having built or done it, as described
  there;
- a fair paraphrase or summary of something the resume says is supported.
Flag invented responsibilities, practices, achievements, seniority (e.g. "led" where the resume
says "worked on") and working-style claims (mentoring, collaborating with named teams) that the
resume doesn't state. Statements about the job, the company or the applicant's interest in the role
are not claims about the applicant: ignore them.

Reply with JSON only, no prose: {{"unsupported": ["<short quote from the letter>", ...]}}
Use an empty list when everything is supported.

---
RESUME:
{experience}

---
COVER LETTER:
{letter}
"""


def unsupported_claims(letter: str, experience: str, llm_config) -> list[str]:
    """Claims in `letter` about the applicant that the resume text doesn't
    support, according to a second LLM pass. The mechanical checks catch
    invented numbers; this catches invented responsibilities and practices
    (live 2026-10-07: "monitoring hooks for model drift", "mentored junior
    engineers", none of it in the resume). Fails closed: an unreadable answer
    counts as a rejection, so an unchecked letter is never sent."""
    raw = invoke_llm(FACT_CHECK_PROMPT.format(experience=experience, letter=letter), llm_config)
    match = re.search(r"\{.*\}", raw or "", re.S)
    try:
        items = json.loads(match.group(0))["unsupported"] if match else None
        if not isinstance(items, list):
            raise ValueError("no list")
    except Exception:
        logger.warning("Cover-letter fact check returned something unreadable: %.200s", raw)
        return ["(the fact check couldn't be read, so the letter is unverified)"]
    return [str(x).strip()[:160] for x in items if str(x).strip()]


def _tokens(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower()))


def without_claims(letter: str, claims: list[str]) -> str:
    """`letter` minus every sentence that contains one of `claims` (the fact
    check quotes them). Only ever REMOVES text, so it can't add a new claim.
    A sentence matches when most of a claim's words are in it."""
    claim_tokens = [t for t in (_tokens(c) for c in claims) if t]
    kept_paragraphs = []
    for paragraph in letter.split("\n"):
        sentences = re.split(r"(?<=[.!?])\s+", paragraph.strip())
        kept = [s for s in sentences
                if s and not any(len(ct & _tokens(s)) >= 0.8 * len(ct) for ct in claim_tokens)]
        kept_paragraphs.append(" ".join(kept))
    return re.sub(r"\n{3,}", "\n\n", "\n".join(kept_paragraphs)).strip()


def _write_checked_cover_letter(prompt: str, llm_config, experience: str, attempts: int = 2) -> str:
    """Generate, then: the mechanical checks (validate_cover_letter), then the
    LLM fact check (unsupported_claims). Flagged claims are first cut out
    (without_claims) — accepted only if the trimmed letter passes every check
    again; otherwise one retry naming the problems. Raises GenerationRejected
    when nothing passes: no cover letter beats an unchecked one."""
    problems: list[str] = []
    for attempt in range(1, attempts + 1):
        p = prompt if attempt == 1 else prompt + _RETRY_SUFFIX.format(
            problems="\n".join(f"- {x}" for x in problems))
        text = invoke_llm(p, llm_config)
        problems = validate_cover_letter(text, prompt, experience)
        if not problems:
            claims = unsupported_claims(text, experience, llm_config)
            if not claims:
                return text
            trimmed = without_claims(text, claims)
            if (trimmed != text.strip() and not validate_cover_letter(trimmed, prompt, experience)
                    and not unsupported_claims(trimmed, experience, llm_config)):
                logger.info("Cover letter kept without %d unsupported claim(s)", len(claims))
                return trimmed
            problems = ["makes claims the experience files don't support: "
                        + "; ".join(f'"{c}"' for c in claims)
                        + " — remove them. Say less rather than add anything not in the experience files."]
        logger.warning("Cover letter attempt %d/%d rejected: %s", attempt, attempts, "; ".join(problems))
    raise GenerationRejected(f"Cover letter rejected after {attempts} attempts: {'; '.join(problems)}")


_RETRY_SUFFIX = """

---
YOUR PREVIOUS ATTEMPT WAS REJECTED for these reasons:
{problems}
Produce a corrected version. Use ONLY facts and numbers that appear above."""


def generate_cover_letter(
    job,
    profile,
    experience_dir: Path,
    output_dir: Path,
    llm_config=None,
) -> Path:
    """Write a cover letter for one job from its description, grounded in the
    experience files (the owner's resume text). The resume itself is never
    generated here: the owner's real PDF is sent as-is.

    Returns the path of the saved cover letter. Raises GenerationRejected if
    there is no real experience data to ground on, or if the letter fails
    validation twice — callers then send no cover letter (or the configured
    template) rather than anything unvalidated: no cover letter is better
    than a fabricated one.
    """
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

    cover_letter_text = _write_checked_cover_letter(COVER_LETTER_PROMPT.format(
        experience_files_content=experience_content,
        job_description=job.raw.description,
        full_name=profile.full_name,
        bio=profile.bio,
    ), llm_config, experience_content)

    output_dir.mkdir(parents=True, exist_ok=True)
    cl_path = output_dir / f"{base_name}.txt"
    cl_path.write_text(cover_letter_text, encoding="utf-8")
    return cl_path

"""Base classes for job application automation. Ported from the forked
AutoApply's bot/apply/base.py, with two safety changes (2026-09-28):

- **One final-submit hook** (`_final_submit`) that every applier's last click
  goes through. In dry-run mode it stops there instead (form filled, nothing
  sent) — how each platform is verified against live forms without sending
  real applications (scripts/dry_run.py).
- **No retry after the Submit click.** `apply()` retried any non-success up to
  twice, and "clicked Submit, saw no confirmation" counted as non-success — so
  an application that DID go through could be submitted up to three times.
  After the click, the outcome is success (confirmation seen), a form error,
  or `submit_clicked` (unconfirmed: needs a human look) — never a retry.
"""
from __future__ import annotations

import logging
import random
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from autoapply.config import UserProfile
    from autoapply.filter import ScoredJob

logger = logging.getLogger(__name__)

CAPTCHA_SELECTORS = (
    "iframe[src*='recaptcha']",
    "iframe[src*='hcaptcha']",
    "iframe[src*='captcha-delivery.com']",       # DataDome
    "iframe[src*='challenges.cloudflare.com']",  # Turnstile
    "iframe[src*='captcha']",
    "#captcha",
)

MAX_RETRIES = 2
RETRY_DELAYS = [3, 8]


@dataclass
class ApplyResult:
    """Result of an application attempt."""

    success: bool
    error_message: str | None = None
    captcha_detected: bool = False
    manual_required: bool = False
    login_required: bool = False
    login_domain: str | None = None
    login_portal_type: str | None = None
    attempts: int = 1
    dry_run: bool = False          # stopped before the final Submit on purpose
    submit_clicked: bool = False   # final Submit was clicked (never retry)
    # Required screening questions with no saved answer, as {"text", "kind",
    # "options"} — never guessed; asked in Telegram (autoapply/screening.py).
    needs_answers: list[dict] | None = None
    closed: bool = False           # the posting no longer accepts applications


class BaseApplier(ABC):
    """Abstract base for platform-specific job appliers."""

    ELEMENT_TIMEOUT: int = 5000
    NAV_TIMEOUT: int = 30000

    def __init__(self, page, dry_run: bool = False) -> None:
        self.page = page
        self.dry_run = dry_run
        self._submit_clicked = False

    @abstractmethod
    def _do_apply(
        self,
        job: "ScoredJob",
        resume_pdf_path: Path | None,
        cover_letter_text: str,
        profile: "UserProfile",
    ) -> ApplyResult:
        """Core application logic — implemented by each applier."""
        ...

    def apply(
        self,
        job: "ScoredJob",
        resume_pdf_path: Path | None,
        cover_letter_text: str,
        profile: "UserProfile",
    ) -> ApplyResult:
        """Submit a job application with automatic retry on transient failures.
        Does NOT retry on CAPTCHA, manual_required, or form validation errors."""
        last_result = None
        platform = self.__class__.__name__.replace("Applier", "")

        for attempt in range(1, MAX_RETRIES + 2):
            self._submit_clicked = False
            try:
                result = self._do_apply(job, resume_pdf_path, cover_letter_text, profile)
                result.attempts = attempt
                result.submit_clicked = result.submit_clicked or self._submit_clicked

                if (result.success or result.captcha_detected or result.manual_required
                        or result.login_required or result.dry_run or result.submit_clicked
                        or result.needs_answers or result.closed):
                    return result

                last_result = result

                if result.error_message and any(
                    kw in (result.error_message or "").lower()
                    for kw in ("form error", "validation", "required field")
                ):
                    return result

            except Exception as e:
                logger.warning(
                    "%s: attempt %d/%d failed: %s",
                    platform, attempt, MAX_RETRIES + 1, e,
                )
                if self._submit_clicked:
                    return ApplyResult(
                        success=False, submit_clicked=True, attempts=attempt,
                        error_message=f"Error after clicking Submit ({e}) — may have been "
                                      "submitted; check before retrying",
                    )
                last_result = ApplyResult(
                    success=False, error_message=str(e), attempts=attempt,
                )

            if attempt <= MAX_RETRIES:
                delay = RETRY_DELAYS[attempt - 1] if attempt - 1 < len(RETRY_DELAYS) else 8
                logger.info(
                    "%s: retrying in %ds (attempt %d/%d)",
                    platform, delay, attempt + 1, MAX_RETRIES + 1,
                )
                time.sleep(delay)

        return last_result or ApplyResult(
            success=False, error_message="All retry attempts exhausted",
        )

    # ------------------------------------------------------------------
    # Final submit + confirmation (see module docstring)
    # ------------------------------------------------------------------

    def _final_submit(self, element) -> ApplyResult | None:
        """Click the application's FINAL submit control — or, in dry-run
        mode, stop right before it. Returns an ApplyResult to return as-is
        (dry run), or None once the real click has happened."""
        if self.dry_run:
            logger.info("%s: DRY RUN — form filled, NOT clicking Submit",
                        self.__class__.__name__)
            return ApplyResult(
                success=False, dry_run=True,
                error_message="Dry run: form filled, stopped before the final Submit",
            )
        # Flag BEFORE the click: a click can dispatch the submit and THEN raise
        # (navigation, target closed) — that must count as clicked, or apply()
        # would retry and submit twice.
        self._submit_clicked = True
        element.click()
        return None

    def _wait_for_confirmation(self, text_markers, url_markers=(), timeout_ms: int = 15000) -> bool:
        """True once the page shows one of `text_markers` (case-insensitive,
        whitespace-normalised body text) or its URL contains one of
        `url_markers`.

        Only a TIMEOUT means "not confirmed". Any other error — typically the
        page re-rendering/navigating right after Submit, which destroys the
        context being waited in — retries for the remaining time. Before
        2026-10-02 every error counted as "not confirmed": LinkedIn's
        "Your application was sent to <Company>!" was on screen for MS Capital
        and Hays, yet both were reported unconfirmed."""
        deadline = time.monotonic() + timeout_ms / 1000
        script = """([texts, urls]) => {
            const t = document.body ? document.body.innerText.toLowerCase().replace(/\\s+/g, ' ') : '';
            return texts.some(m => t.includes(m)) || urls.some(u => location.href.includes(u));
        }"""
        arg = [[m.lower() for m in text_markers], list(url_markers)]
        while True:
            remaining = int((deadline - time.monotonic()) * 1000)
            if remaining <= 0:
                return False
            try:
                self.page.wait_for_function(script, arg=arg, timeout=remaining)
                return True
            except Exception as e:
                if type(e).__name__ == "TimeoutError":
                    return False
                logger.debug("Confirmation check interrupted (%s) — retrying", e)
                time.sleep(0.5)

    def _after_submit(self, platform: str, confirmed: bool, form_error: str | None = None) -> ApplyResult:
        """The only three outcomes once Submit has been clicked."""
        if confirmed:
            return ApplyResult(success=True, submit_clicked=True)
        if form_error:
            return ApplyResult(
                success=False, submit_clicked=True,
                error_message=f"{platform} form error: {form_error}",
            )
        return ApplyResult(
            success=False, submit_clicked=True,
            error_message=f"Clicked Submit on {platform} but saw no confirmation — "
                          "check before retrying",
        )

    def _human_type(self, locator, text: str) -> None:
        for char in text:
            locator.type(char)
            time.sleep(random.uniform(0.03, 0.08))

    def _random_pause(self, min_s: float = 0.5, max_s: float = 2.0) -> None:
        time.sleep(random.uniform(min_s, max_s))

    def _detect_captcha(self) -> bool:
        """A CAPTCHA a person would have to solve: a VISIBLE challenge frame
        (reCAPTCHA, hCaptcha, DataDome, Cloudflare Turnstile) or #captcha.

        NOT the invisible reCAPTCHA badge ("This site is protected by
        reCAPTCHA"), which Indeed Apply puts on every form: the original
        flagged any reCAPTCHA iframe or [data-sitekey] on the page, so every
        Indeed application would have been aborted as a CAPTCHA (2026-10-02)."""
        for selector in CAPTCHA_SELECTORS:
            try:
                elements = self.page.query_selector_all(selector)
            except Exception:
                continue
            for el in elements:
                try:
                    if not el.is_visible():
                        continue
                    src = (el.get_attribute("src") or "").lower()
                    if "size=invisible" in src:
                        continue
                    if el.evaluate("e => !!e.closest('.grecaptcha-badge')"):
                        continue
                    box = el.bounding_box()
                    if box and (box["width"] < 40 or box["height"] < 40):
                        continue  # a badge or a tracking pixel, not a challenge
                    return True
                except Exception:
                    continue
        return False

    def _safe_goto(self, url: str, **kwargs) -> None:
        kwargs.setdefault("wait_until", "domcontentloaded")
        kwargs.setdefault("timeout", self.NAV_TIMEOUT)
        self.page.goto(url, **kwargs)

    def _wait_and_query(self, selector: str, timeout: int | None = None) -> Any:
        timeout = timeout or self.ELEMENT_TIMEOUT
        try:
            self.page.wait_for_selector(selector, timeout=timeout, state="visible")
            return self.page.query_selector(selector)
        except Exception:
            return None

    def _safe_fill(self, selector: str, value: str, clear_first: bool = True) -> bool:
        if not value:
            return False
        el = self.page.query_selector(selector)
        if not el or not el.is_visible():
            return False
        if clear_first:
            current = el.input_value()
            if current and current == value:
                return False
            if current:
                el.fill("")
        if not el.input_value():
            self._human_type(el, value)
            self._random_pause(0.2, 0.5)
            return True
        return False

    def _safe_upload(self, resume_path: Path, selectors: str | list[str]) -> bool:
        if isinstance(selectors, str):
            selectors = [selectors]
        for selector in selectors:
            file_input = self.page.query_selector(selector)
            if file_input:
                try:
                    file_input.set_input_files(str(resume_path))
                    self._random_pause(1, 2)
                    logger.debug("Resume uploaded via %s", selector)
                    return True
                except Exception as e:
                    logger.warning("Resume upload failed via %s: %s", selector, e)
        return False

    def _safe_click(self, selector: str, timeout: int | None = None) -> bool:
        el = self._wait_and_query(selector, timeout=timeout or 3000)
        if el and el.is_visible():
            el.click()
            return True
        return False

"""Lever ATS application automation. Ported unchanged from the forked
AutoApply's bot/apply/lever.py (import paths only).

Lever application pages live at ``jobs.lever.co/{company}/{id}/apply`` and
present a single-page form with personal info, resume upload, cover letter
textarea, and optional custom questions."""
from __future__ import annotations

import logging

from autoapply.apply.base import ApplyResult, BaseApplier

logger = logging.getLogger(__name__)

# Lever's post-submit page is jobs.lever.co/<co>/<id>/thanks.
CONFIRMATION_TEXT = ("application submitted", "thanks for applying", "thank you for applying")


class LeverApplier(BaseApplier):
    """Automate Lever job application submissions."""

    def _do_apply(
        self, job, resume_pdf_path, cover_letter_text, profile
    ) -> ApplyResult:
        apply_url = job.raw.apply_url
        if "/apply" not in apply_url:
            apply_url = apply_url.rstrip("/") + "/apply"

        logger.info("Lever: applying to %s at %s", job.raw.title, job.raw.company)
        self._safe_goto(apply_url)
        self._random_pause(1, 3)

        if self._detect_captcha():
            return ApplyResult(
                success=False, captcha_detected=True,
                error_message="CAPTCHA detected",
            )

        form = self._wait_and_query(
            "form.application-form, "
            "form[action*='apply'], "
            ".application-form, "
            "form.postings-form",
            timeout=8000,
        )
        if not form:
            return ApplyResult(
                success=False, manual_required=True,
                error_message="Lever application form not found",
            )

        self._fill_form_fields(profile)

        if resume_pdf_path:
            self._safe_upload(resume_pdf_path, [
                "input[type='file'][name='resume']",
                "input[type='file'][name*='resume']",
                "input[type='file']",
            ])

        self._fill_cover_letter(cover_letter_text)
        self._random_pause(0.5, 1)

        submit_btn = self._wait_and_query(
            "button.postings-btn[type='submit'], "
            "button[type='submit'], "
            "button.postings-btn-submit, "
            "input[type='submit']",
            timeout=5000,
        )

        if not submit_btn:
            return ApplyResult(
                success=False, manual_required=True,
                error_message="Submit button not found on Lever form",
            )

        stopped = self._final_submit(submit_btn)
        if stopped:
            return stopped
        self._random_pause(2, 4)

        if self._wait_for_confirmation(CONFIRMATION_TEXT, ("/thanks",)):
            return self._after_submit("Lever", True)
        error_el = self.page.query_selector(".application-error, .error-message, .form-error")
        form_error = error_el.inner_text()[:200] if error_el and error_el.is_visible() else None
        return self._after_submit("Lever", False, form_error)

    def _fill_form_fields(self, profile) -> None:
        field_map = {
            "input[name='name']": profile.full_name,
            "input[name='email']": profile.email,
            "input[name='phone']": profile.phone_full,
        }

        for selector, value in field_map.items():
            self._safe_fill(selector, value)

        if profile.linkedin_url:
            self._safe_fill(
                "input[name='urls[LinkedIn]'], input[name*='linkedin'], input[placeholder*='LinkedIn']",
                profile.linkedin_url,
            )

        if profile.portfolio_url:
            self._safe_fill(
                "input[name='urls[Portfolio]'], input[name='urls[Other]'], "
                "input[name*='website'], input[placeholder*='Website']",
                profile.portfolio_url,
            )

    def _fill_cover_letter(self, text: str) -> None:
        if not text:
            return
        textarea = self.page.query_selector(
            "textarea[name='comments'], "
            "textarea[name*='cover'], "
            "textarea.application-answer-alternative"
        )
        if textarea and textarea.is_visible() and not textarea.input_value():
            textarea.fill(text)
            self._random_pause(0.5, 1)

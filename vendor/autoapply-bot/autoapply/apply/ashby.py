"""Ashby ATS application automation. Ported unchanged from the forked
AutoApply's bot/apply/ashby.py (import paths only).

Ashby is used by OpenAI, YC startups, and other tech companies. Application
pages live at ``jobs.ashbyhq.com/{company}/application/{id}`` and present a
single-page form with personal info, resume upload, cover letter, and custom
questions."""
from __future__ import annotations

import logging

from autoapply.apply.base import ApplyResult, BaseApplier

logger = logging.getLogger(__name__)

CONFIRMATION_TEXT = (
    "your application has been submitted",
    "application submitted",
    "thank you for applying",
    "thanks for applying",
)


class AshbyApplier(BaseApplier):
    """Automate Ashby job application submissions."""

    def _do_apply(
        self, job, resume_pdf_path, cover_letter_text, profile
    ) -> ApplyResult:
        logger.info("Ashby: applying to %s at %s", job.raw.title, job.raw.company)
        self._safe_goto(job.raw.apply_url)
        self._random_pause(1, 3)

        if self._detect_captcha():
            return ApplyResult(
                success=False, captcha_detected=True,
                error_message="CAPTCHA detected",
            )

        self._safe_click(
            'a:has-text("Apply for this job"), '
            'button:has-text("Apply for this job"), '
            'a:has-text("Apply"), '
            'button:has-text("Apply")',
            timeout=3000,
        )
        self._random_pause(1, 2)

        self._fill_form_fields(profile)

        if resume_pdf_path:
            self._safe_upload(resume_pdf_path, [
                'input[type="file"][name*="resume"]',
                'input[type="file"][accept*="pdf"]',
                'input[type="file"]',
            ])

        self._fill_cover_letter(cover_letter_text)
        self._answer_custom_questions(profile)
        self._random_pause(0.5, 1)

        submit_btn = self._wait_and_query(
            'button[type="submit"]:has-text("Submit"), '
            'button[type="submit"]:has-text("Apply"), '
            'button[type="submit"]',
            timeout=5000,
        )

        if not submit_btn:
            return ApplyResult(
                success=False, manual_required=True,
                error_message="Submit button not found on Ashby form",
            )

        stopped = self._final_submit(submit_btn)
        if stopped:
            return stopped
        self._random_pause(2, 4)

        # The original fell through to success=True even with NO confirmation.
        if self._wait_for_confirmation(CONFIRMATION_TEXT):
            return self._after_submit("Ashby", True)
        error_el = self.page.query_selector('[role="alert"], .error-message, .form-error')
        form_error = error_el.inner_text()[:200] if error_el and error_el.is_visible() else None
        return self._after_submit("Ashby", False, form_error)

    def _fill_form_fields(self, profile) -> None:
        field_map = {
            'input[name="name"], input[name*="Name"]:not([name*="last"])': profile.full_name,
            'input[name*="firstName"], input[name*="first_name"]': profile.first_name,
            'input[name*="lastName"], input[name*="last_name"]': profile.last_name,
            'input[name="email"], input[name*="email"], input[type="email"]': profile.email,
            'input[name="phone"], input[name*="phone"], input[type="tel"]': profile.phone_full,
        }

        for selector, value in field_map.items():
            self._safe_fill(selector, value)

        if profile.linkedin_url:
            self._safe_fill(
                'input[name*="linkedin"], input[name*="LinkedIn"], '
                'input[placeholder*="LinkedIn"], input[placeholder*="linkedin"]',
                profile.linkedin_url,
            )

        if profile.portfolio_url:
            self._safe_fill(
                'input[name*="website"], input[name*="portfolio"], '
                'input[placeholder*="Website"], input[placeholder*="Portfolio"]',
                profile.portfolio_url,
            )

        self._safe_fill(
            'input[name*="location"], input[name*="Location"], '
            'input[placeholder*="location"]',
            profile.location,
        )

    def _fill_cover_letter(self, text: str) -> None:
        if not text:
            return

        page = self.page

        textarea = page.query_selector(
            'textarea[name*="cover"], '
            'textarea[name*="Cover"], '
            'textarea[name*="letter"], '
            'textarea[placeholder*="cover letter"], '
            'textarea[placeholder*="Cover Letter"]'
        )
        if textarea and textarea.is_visible() and not textarea.input_value():
            textarea.fill(text)
            self._random_pause(0.5, 1)
            return

        additional = page.query_selector(
            'textarea[name*="additional"], '
            'textarea[placeholder*="additional"], '
            'textarea[placeholder*="anything else"]'
        )
        if additional and additional.is_visible() and not additional.input_value():
            additional.fill(text)
            self._random_pause(0.5, 1)

    def _answer_custom_questions(self, profile) -> None:
        """Attempt to answer Ashby custom questions from screening_answers."""
        answers = profile.screening_answers
        if not answers:
            return

        page = self.page

        labels = page.query_selector_all("label")
        for label in labels:
            try:
                label_text = label.inner_text().strip().lower()
            except Exception as e:
                logger.debug("Ashby: failed to read label text: %s", e)
                continue

            for key, value in answers.items():
                if not value:
                    continue
                key_lower = key.replace("_", " ").lower()
                if key_lower in label_text or label_text in key_lower:
                    label_for = label.get_attribute("for")
                    if label_for:
                        inp = page.query_selector(f"#{label_for}")
                        if inp and inp.is_visible() and not inp.input_value():
                            tag = inp.evaluate("el => el.tagName.toLowerCase()")
                            if tag == "select":
                                inp.select_option(label=value)
                            elif tag == "textarea":
                                inp.fill(value)
                            else:
                                self._human_type(inp, value)
                            self._random_pause(0.3, 0.6)
                    break

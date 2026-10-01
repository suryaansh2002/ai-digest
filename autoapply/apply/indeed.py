"""Indeed Quick Apply automation. Ported from the forked AutoApply's
bot/apply/indeed.py. Since 2026-09-26 the searcher hands over the detail
pane's "Apply now" link — the smartapply.indeed.com form itself — as
apply_url (a direct /viewjob visit gets a Cloudflare page), so on that host
there's no apply button to click first. The multi-step form handling below is
still the original's and has NOT been verified against a live smartapply form
(doing so means submitting a real application); review mode is the guard."""
from __future__ import annotations

import logging
from urllib.parse import urlparse

from autoapply.apply.base import ApplyResult, BaseApplier

logger = logging.getLogger(__name__)

# What Indeed shows once an application has actually gone through. Clicking a
# "Submit" button is not proof of that (the original returned success on the
# click alone), so success now requires one of these.
SUBMITTED_TEXT_MARKERS = (
    "application has been submitted",
    "your application was sent",
    "application submitted",
)


def on_indeed_signin_page(page) -> bool:
    """Signed-out smartapply links land on "Sign In | Indeed Accounts" at the
    SAME smartapply URL (seen live 2026-09-26), which portal_auth's URL-based
    login-wall check can't see. Filling that page as if it were the
    application form would start an Indeed login with the owner's email."""
    try:
        if (urlparse(page.url).hostname or "") == "secure.indeed.com":
            return True
        title = page.title().lower()
    except Exception:
        return False
    return "sign in" in title and "indeed" in title


def _signin_required() -> ApplyResult:
    return ApplyResult(
        success=False, login_required=True,
        login_domain="indeed.com", login_portal_type="indeed",
        error_message="Indeed sign-in required",
    )


class IndeedApplier(BaseApplier):
    """Automate Indeed Quick Apply submissions."""

    def _do_apply(
        self, job, resume_pdf_path, cover_letter_text, profile
    ) -> ApplyResult:
        page = self.page

        logger.info("Indeed: applying to %s at %s", job.raw.title, job.raw.company)
        self._safe_goto(job.raw.apply_url)
        self._random_pause(1, 3)

        if self._detect_captcha():
            return ApplyResult(
                success=False, captcha_detected=True,
                error_message="CAPTCHA detected",
            )

        if on_indeed_signin_page(page):
            return _signin_required()
        if "smartapply.indeed.com" in page.url:
            return self._fill_steps(profile, resume_pdf_path)

        apply_btn = self._wait_and_query(
            "button#indeedApplyButton, "
            "button[id*='indeedApply'], "
            ".jobsearch-IndeedApplyButton-newDesign, "
            "button[aria-label*='Apply now']",
            timeout=8000,
        )

        if not apply_btn:
            if "indeed.com" not in page.url:
                return ApplyResult(
                    success=False, manual_required=True,
                    error_message="Redirected to external ATS",
                )
            return ApplyResult(
                success=False, manual_required=True,
                error_message="Apply button not found",
            )

        apply_btn.click()
        self._random_pause(2, 3)

        if "indeed.com" not in page.url:
            return ApplyResult(
                success=False, manual_required=True,
                error_message="Redirected to external ATS",
            )

        return self._fill_steps(profile, resume_pdf_path)

    def _fill_steps(self, profile, resume_pdf_path) -> ApplyResult:
        max_steps = 8
        for step in range(max_steps):
            if on_indeed_signin_page(self.page):
                return _signin_required()
            if self._detect_captcha():
                return ApplyResult(
                    success=False, captcha_detected=True,
                    error_message="CAPTCHA detected in application form",
                )

            self._fill_form_fields(profile)

            if resume_pdf_path:
                self._safe_upload(resume_pdf_path, [
                    "input[type='file'][name*='resume']",
                    "input[type='file']",
                ])

            submit_btn = self._wait_and_query(
                "button[aria-label*='Submit'], "
                "button.ia-continueButton[type='submit'], "
                "button[id*='submit']",
                timeout=2000,
            )
            if submit_btn and submit_btn.is_visible():
                stopped = self._final_submit(submit_btn)
                if stopped:
                    return stopped
                self._random_pause(2, 4)
                return self._after_submit(
                    "Indeed", self._wait_for_confirmation(SUBMITTED_TEXT_MARKERS, ("post-apply",)),
                )

            if self._safe_click(
                "button.ia-continueButton, "
                "button[aria-label*='Continue'], "
                "button[id*='continue']",
                timeout=2000,
            ):
                self._random_pause(1, 2)
            else:
                break

        return ApplyResult(
            success=False,
            error_message="Could not complete Indeed application — ran out of steps",
        )

    def _fill_form_fields(self, profile) -> None:
        field_map = {
            "input[name*='name'], input[id*='name']": profile.full_name,
            "input[name*='email'], input[id*='email']": profile.email,
            "input[name*='phone'], input[id*='phone']": profile.phone_full,
        }

        for selector, value in field_map.items():
            self._safe_fill(selector, value)

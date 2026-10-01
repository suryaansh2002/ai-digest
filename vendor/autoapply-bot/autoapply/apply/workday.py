"""Workday ATS application automation. Ported from the forked AutoApply's
bot/apply/workday.py (2026-09-28), with three deliberate changes:

- **Sign-in is handed to the owner, not automated.** Workday needs an account
  PER COMPANY (tenant). The original typed the owner's email and a stored
  password and clicked "create account"/"sign in" itself. Now the applier
  returns login_required at the sign-in step; the bot loop's login gate asks
  in Telegram, the owner signs in / creates the account in the bot's visible
  browser window, taps Done, and the loop retries (the session cookie then
  carries it past sign-in). Verified live against NVIDIA's tenant: Apply
  (`adventureButton`) -> "Apply Manually" (`applyManually`) -> a sign-in page
  (`signInContent`, "Sign in with email/Google/LinkedIn").
- **Submit only through the safety hook.** Workday's bottom "next" button
  (`bottom-navigation-next-button`) is "Save and Continue" on every step and
  "Submit" on the review page — the original clicked it until it ran out, i.e.
  submitted with a plain click (and would have in a dry run too). The label
  is now checked and a Submit goes through `_final_submit`.
- **Success needs Workday's confirmation** (see apply/base.py).

The per-step form filling (My Information / My Experience / questions /
disclosures) is still the original's and is UNVERIFIED past sign-in: that
needs a signed-in tenant account. Note that "Save and Continue" saves a
draft in the owner's account for that company even in a dry run.
"""
from __future__ import annotations

import logging
from urllib.parse import urlparse

from autoapply.apply.base import ApplyResult, BaseApplier

logger = logging.getLogger(__name__)

APPLY_BUTTON_SELECTORS = [
    '[data-automation-id="adventureButton"]',
    'a[data-automation-id="jobPostingApplyButton"]',
    'button[data-automation-id="jobPostingApplyButton"]',
]
SIGN_IN_SELECTORS = (
    '[data-automation-id="signInContent"], '
    '[data-automation-id="createAccountLink"], '
    '[data-automation-id="signIn-email"], '
    '[data-automation-id="SignInWithEmailButton"]'
)
NEXT_BUTTON = '[data-automation-id="bottom-navigation-next-button"]'
CONFIRMATION_TEXT = (
    "application submitted",
    "your application has been submitted",
    "thank you for applying",
    "thank you for your application",
)


class WorkdayApplier(BaseApplier):
    """Automate Workday job application submissions."""

    # Workday is a slow React SPA
    ELEMENT_TIMEOUT: int = 8000
    NAV_TIMEOUT: int = 45000

    def _do_apply(self, job, resume_pdf_path, cover_letter_text, profile) -> ApplyResult:
        logger.info("Workday: applying to %s at %s", job.raw.title, job.raw.company)
        self._safe_goto(job.raw.apply_url)
        self._random_pause(2, 4)

        if self._detect_captcha():
            return ApplyResult(success=False, captcha_detected=True, error_message="CAPTCHA detected")

        if not self._click_apply_button():
            return ApplyResult(success=False, manual_required=True,
                               error_message="Workday Apply button not found (closed posting?)")
        self._random_pause(2, 4)

        # The Apply menu: prefer "Apply Manually" — "Autofill with Resume"
        # re-parses the resume into fields we'd then have to verify.
        manual = self._wait_and_query('[data-automation-id="applyManually"]', timeout=5000)
        if manual:
            manual.click()
            self._random_pause(2, 4)

        if self._on_sign_in_page():
            return self._sign_in_required()

        for step in range(12):
            self._random_pause(1, 2)
            if self._detect_captcha():
                return ApplyResult(success=False, captcha_detected=True,
                                   error_message="CAPTCHA detected in application form")
            if self._on_sign_in_page():
                return self._sign_in_required()

            error_text = self._get_page_errors()
            if error_text and step > 0:
                return ApplyResult(success=False, error_message=f"Workday form error: {error_text}")

            self._fill_my_information(profile)
            self._fill_my_experience(resume_pdf_path)
            self._fill_application_questions(profile, cover_letter_text)
            self._fill_disclosures(profile)

            next_btn = self._wait_and_query(NEXT_BUTTON, timeout=5000)
            if not next_btn:
                break
            label = (next_btn.inner_text() or "").strip().lower()
            if "submit" in label:
                stopped = self._final_submit(next_btn)
                if stopped:
                    return stopped
                self._random_pause(3, 5)
                confirmed = self._wait_for_confirmation(CONFIRMATION_TEXT)
                return self._after_submit("Workday", confirmed, None if confirmed else self._get_page_errors())
            next_btn.click()  # "Save and Continue" — saves a draft, never submits
            self._random_pause(1, 3)

        return ApplyResult(success=False,
                           error_message="Could not complete Workday application — no Submit step reached")

    # ------------------------------------------------------------------

    def _on_sign_in_page(self) -> bool:
        el = self.page.query_selector(SIGN_IN_SELECTORS)
        return bool(el and el.is_visible())

    def _sign_in_required(self) -> ApplyResult:
        domain = urlparse(self.page.url).hostname or "workday"
        return ApplyResult(
            success=False, login_required=True, login_domain=domain, login_portal_type="workday",
            error_message=f"Workday account needed at {domain} — sign in or create one in the "
                          "bot's browser window",
        )

    def _click_apply_button(self) -> bool:
        for selector in APPLY_BUTTON_SELECTORS:
            btn = self._wait_and_query(selector, timeout=4000)
            if btn and btn.is_visible():
                btn.click()
                return True
        return False

    def _fill_my_information(self, profile) -> None:
        field_map = {
            '[data-automation-id="legalNameSection_firstName"]': profile.first_name,
            '[data-automation-id="legalNameSection_lastName"]': profile.last_name,
            '[data-automation-id="addressSection_addressLine1"]': profile.address_line1,
            '[data-automation-id="addressSection_city"]': profile.city,
            '[data-automation-id="addressSection_postalCode"]': profile.zip_code,
            '[data-automation-id="phone-number"]': profile.phone,
            '[data-automation-id="email"]': profile.email,
        }
        for selector, value in field_map.items():
            self._safe_fill(selector, value)
        if profile.country:
            self._select_dropdown("countryDropdown", profile.country)

    def _fill_my_experience(self, resume_pdf_path) -> None:
        if not resume_pdf_path:
            return
        self._safe_upload(resume_pdf_path, [
            '[data-automation-id="file-upload-input-ref"]',
            'input[type="file"][data-automation-id*="upload"]',
            'input[type="file"]',
        ])

    def _fill_application_questions(self, profile, cover_letter_text) -> None:
        # Only a textarea that is explicitly about a cover letter gets the
        # cover letter (the original filled the FIRST empty textarea, whatever
        # it asked).
        if cover_letter_text:
            ta = self.page.query_selector(
                'textarea[data-automation-id*="cover" i], textarea[aria-label*="cover letter" i]'
            )
            if ta and ta.is_visible() and not ta.input_value():
                ta.fill(cover_letter_text)
                self._random_pause(0.5, 1)
        self._answer_screening_questions(profile)

    def _answer_screening_questions(self, profile) -> None:
        answers = profile.screening_answers or {}
        question_map = {
            "authorized": answers.get("work_authorization", ""),
            "sponsorship": answers.get("visa_sponsorship", ""),
            "relocate": answers.get("willing_to_relocate", ""),
            "salary": answers.get("desired_salary", ""),
            "start date": answers.get("start_date", ""),
        }
        if not any(question_map.values()):
            return
        for label in self.page.query_selector_all("label"):
            try:
                label_text = label.inner_text().lower()
            except Exception:
                continue
            for keyword, answer in question_map.items():
                if not answer or keyword not in label_text:
                    continue
                label_for = label.get_attribute("for")
                if label_for:
                    inp = self.page.query_selector(f"#{label_for}")
                    if inp and inp.is_visible() and not inp.input_value():
                        self._human_type(inp, answer)
                        self._random_pause(0.3, 0.6)

    def _fill_disclosures(self, profile) -> None:
        answers = profile.screening_answers or {}
        for automation_id, key in (("gender", "gender"), ("ethnicity", "ethnicity"),
                                   ("veteranStatus", "veteran_status"), ("disability", "disability_status")):
            if answers.get(key):
                self._select_dropdown(automation_id, answers[key])

    def _get_page_errors(self) -> str | None:
        for selector in ('[data-automation-id="errorMessage"]', '[role="alert"]'):
            el = self.page.query_selector(selector)
            if el and el.is_visible():
                try:
                    return str(el.inner_text())[:200]
                except Exception:
                    return "Unknown error"
        return None

    def _select_dropdown(self, automation_id_part: str, value: str) -> None:
        page = self.page
        dropdown_btn = page.query_selector(
            f'button[data-automation-id*="{automation_id_part}"][aria-haspopup="listbox"], '
            f'[data-automation-id*="{automation_id_part}"] button[aria-haspopup="listbox"]'
        )
        if not dropdown_btn or not dropdown_btn.is_visible():
            return
        dropdown_btn.click()
        self._random_pause(0.5, 1)
        try:
            page.wait_for_selector('[role="listbox"]', timeout=3000)
        except Exception:
            return
        option = page.query_selector(f'[role="listbox"] [role="option"]:has-text("{value}")')
        if option and option.is_visible():
            option.click()
            self._random_pause(0.3, 0.6)

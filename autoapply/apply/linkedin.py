"""LinkedIn Easy Apply automation. Ported from the forked AutoApply's
bot/apply/linkedin.py; `resolve_apply_target` added 2026-09-26 (see below)."""
from __future__ import annotations

import logging
import re
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from autoapply.apply.base import ApplyResult, BaseApplier
from autoapply.screening import find_answer

logger = logging.getLogger(__name__)

# Verified against a live Easy Apply posting 2026-09-26: the control is
# <button aria-label="Easy Apply to this job">.
EASY_APPLY_SELECTOR = (
    "button.jobs-apply-button, "
    "button[aria-label*='Easy Apply'], "
    ".jobs-apply-button--top-card"
)
# Verified live the same day: non-Easy-Apply postings render
# <a aria-label="Apply on company website" href="https://www.linkedin.com/safety/go/?url=...">.
EXTERNAL_APPLY_SELECTOR = "a[aria-label*='Apply on company website']"
# The post-submit dialog: "Your application was sent to <Company>".
CONFIRMATION_TEXT = ("your application was sent", "application sent")
# What the job page itself shows once applied (verified 2026-10-02 on MS
# Capital's posting: "Application status" / "Application submitted").
JOB_PAGE_APPLIED_TEXT = ("application submitted",)


CLOSED_TEXT = ("no longer accepting applications",)


def posting_closed(page) -> bool:
    """LinkedIn shows "No longer accepting applications" on a closed posting
    (and no apply control) — reported as closed, not as "needs a manual
    application", which is what an old approval of a closed job used to say."""
    try:
        body = page.inner_text("body", timeout=3000).lower()
    except Exception:
        return False
    return any(t in body for t in CLOSED_TEXT)


def _unwrap_safety_redirect(href: str) -> str:
    """LinkedIn wraps outbound links as /safety/go/?url=<percent-encoded target>."""
    parsed = urlparse(href)
    if "/safety/go" in parsed.path:
        target = parse_qs(parsed.query).get("url", [""])[0]
        if target:
            return target
    return href


def resolve_apply_target(page, job_url: str) -> tuple[str, str]:
    """How does this LinkedIn posting actually take applications? Returns
    (kind, url) with kind one of:
      "easy_apply"          — LinkedIn's own flow; url is the job page
      "external"            — "Apply on company website"; url is the real
                              destination (Greenhouse/Lever/Ashby/Workday/...)
      "external_unresolved" — external, but no link to follow (JS-only button)
      "login_required"      — landed on a login wall; let the apply flow's
                              own login-gate handling deal with it
      "unknown"             — neither control found (closed posting, or the
                              page layout changed again)

    Why this exists: every LinkedIn result's apply_url is a linkedin.com URL,
    so it always dispatched to the Easy Apply applier — even when LinkedIn
    hands off to Greenhouse/Lever/Ashby, whose appliers were therefore
    unreachable. Inspection only: nothing on the page is clicked."""
    page.goto(job_url, wait_until="domcontentloaded", timeout=30000)
    if "login" in page.url or "authwall" in page.url:
        return "login_required", job_url
    try:
        page.wait_for_selector(
            f"{EASY_APPLY_SELECTOR}, {EXTERNAL_APPLY_SELECTOR}", timeout=8000, state="attached",
        )
    except Exception:
        return ("closed" if posting_closed(page) else "unknown"), job_url

    if page.query_selector(EASY_APPLY_SELECTOR):
        return "easy_apply", job_url
    link = page.query_selector(EXTERNAL_APPLY_SELECTOR)
    href = link.get_attribute("href") if link else None
    if href:
        return "external", _unwrap_safety_redirect(href)
    return "external_unresolved", job_url


# The Easy Apply dialog as of 2026-09-28 (verified live on MS Capital's AI
# Engineer posting): a native <dialog aria-labelledby="dialog-header">, fields
# identified ONLY by their visible labels ("Mobile phone number*", "Phone
# country code*", "Email address*") with generated React ids, and plain
# buttons ("Next", "Review", "Submit application") with no aria-label. The
# original selectors (input[name*='phone'], button[aria-label*='Next'])
# matched nothing — the dry run stopped on page 1 of 4, and LinkedIn's
# pre-filled phone number (not the owner's) would have been sent.
DIALOG_SELECTOR = "dialog[open], [role='dialog'][aria-modal='true']"
# A radio group's question: its <legend> if it has one, else the group's text
# minus the option labels and the "This field is required" error (live: MS
# Capital's sponsorship question has no <legend>).
# A form field's question text: its <label>, else aria-label, else the
# nearest preceding label-like text in its wrapper.
FIELD_LABEL_JS = r"""(e) => {
    const l = (e.labels && e.labels[0] && e.labels[0].innerText) || e.getAttribute('aria-label') || '';
    return l.replace(/\s+/g, ' ').trim();
}"""
QUESTION_TEXT_JS = r"""(fs) => {
    const lg = fs.querySelector('legend');
    const lbId = fs.getAttribute('aria-labelledby');
    const lb = lbId && document.getElementById(lbId);
    // Live 2026-09-28: no legend/labelledby — the question text is in the
    // fieldset's PARENT ("Will you ... sponsorship ...?* Yes No").
    let t = lg ? lg.innerText : lb ? lb.innerText : (fs.parentElement || fs).innerText;
    if (!lg && !lb) t = t.replace(fs.innerText, '');  // drop the options ("Yes No")
    for (const l of fs.querySelectorAll('label')) t = t.replace(l.innerText, '');
    t = t.replace(/this field is required/ig, '');
    return t.replace(/\s+/g, ' ').replace(/\*\s*$/, '').trim().slice(0, 120) || 'a multiple-choice question';
}"""
MAX_STEPS = 10


def _resume_upload_name(profile, company: str) -> str:
    """What the employer sees as the file name — distinct per company, since
    the account may already hold an older generic "<First>_<Last>_Resume.pdf"
    and the upload's selection is verified by name."""
    slug = re.sub(r"[^A-Za-z0-9]+", "_", company).strip("_")[:40] or "Resume"
    return f"{profile.first_name}_{profile.last_name}_Resume_{slug}.pdf"


class LinkedInApplier(BaseApplier):
    """Automate LinkedIn Easy Apply submissions."""

    def _do_apply(self, job, resume_pdf_path, cover_letter_text, profile) -> ApplyResult:
        logger.info("LinkedIn: applying to %s at %s", job.raw.title, job.raw.company)
        self._safe_goto(job.raw.apply_url)
        self._random_pause(1, 3)

        if self._detect_captcha():
            return ApplyResult(success=False, captcha_detected=True, error_message="CAPTCHA detected")

        easy_apply_btn = self._wait_and_query(EASY_APPLY_SELECTOR, timeout=8000)
        if not easy_apply_btn and posting_closed(self.page):
            return ApplyResult(success=False, closed=True,
                               error_message="Posting closed — LinkedIn no longer accepts applications")
        if not easy_apply_btn:
            return ApplyResult(
                success=False, manual_required=True,
                error_message="Easy Apply button not found — external application required",
            )
        easy_apply_btn.click()
        try:
            self.page.wait_for_selector(DIALOG_SELECTOR, timeout=10000, state="visible")
        except Exception:
            return ApplyResult(success=False, error_message="Easy Apply dialog didn't open")
        self._random_pause(1, 2)

        resume_uploaded = False
        for step in range(MAX_STEPS):
            dialog = self.page.locator(DIALOG_SELECTOR).first
            if self._detect_captcha():
                return ApplyResult(success=False, captcha_detected=True,
                                   error_message="CAPTCHA detected in application form")

            self._fill_contact(dialog, profile)
            if self._on_resume_step(dialog) and not resume_uploaded:
                # Never let LinkedIn's pre-selected OLD resume go out instead
                # of the one we upload (live: it pre-selects the newest of the
                # 15 resumes stored on the account).
                if not resume_pdf_path or not self._upload_resume(
                        dialog, resume_pdf_path, _resume_upload_name(profile, job.raw.company)):
                    return ApplyResult(
                        success=False,
                        error_message="Couldn't attach the resume on LinkedIn — stopped "
                                      "rather than send the account's old pre-selected one",
                    )
                resume_uploaded = True
            self._fill_cover_letter(dialog, cover_letter_text)
            self._answer_known_questions(dialog, profile)

            submit = dialog.get_by_role("button", name="Submit application")
            if submit.count():
                self._uncheck_follow_company(dialog)
                stopped = self._final_submit(submit.first)
                if stopped:
                    return stopped
                self._random_pause(2, 4)
                confirmed = self._wait_for_confirmation(CONFIRMATION_TEXT)
                self._close_post_submit_dialog()
                if not confirmed:
                    confirmed = self.confirm_on_job_page(job.raw.apply_url)
                return self._after_submit("LinkedIn", confirmed)

            advance = None
            for name in ("Review", "Next", "Continue"):
                btn = dialog.get_by_role("button", name=name, exact=True)
                if btn.count():
                    advance = btn.first
                    break
            if advance is None:
                return ApplyResult(success=False,
                                   error_message=f"Easy Apply: no Next/Review/Submit on step {step + 1}")

            before = self._progress(dialog)
            advance.click()
            self._random_pause(1.5, 2.5)
            if self._progress(self.page.locator(DIALOG_SELECTOR).first) == before:
                # LinkedIn stays on the page when a required answer is missing.
                unanswered = self._unanswered_required(self.page.locator(DIALOG_SELECTOR).first)
                return ApplyResult(
                    success=False,
                    needs_answers=unanswered or [{"text": "(an unlabelled required field)",
                                                  "kind": "text", "options": []}],
                    error_message="LinkedIn needs answers the bot doesn't have: "
                                  + "; ".join(q["text"] for q in unanswered) if unanswered
                                  else "LinkedIn needs an answer for an unlabelled required field",
                )

        return ApplyResult(success=False, error_message="Could not complete Easy Apply — ran out of steps")

    # ------------------------------------------------------------------

    def confirm_on_job_page(self, job_url: str, attempts: int = 2) -> bool:
        """Read-only fallback: reload the job page and look for LinkedIn's own
        "Application status: Application submitted" line. Tried twice: live
        (2026-10-07, #59) the one reload timed out after 30s and a submitted
        application was left "unconfirmed"."""
        for attempt in range(1, attempts + 1):
            try:
                self.page.goto(job_url, wait_until="domcontentloaded", timeout=45000)
                self._random_pause(3, 5)
                return self._wait_for_confirmation(JOB_PAGE_APPLIED_TEXT, timeout_ms=10000)
            except Exception as e:
                logger.warning("LinkedIn: couldn't re-check the job page (%d/%d): %s", attempt, attempts, e)
        return False

    def _progress(self, dialog) -> str:
        """The dialog's step marker ("1/4 pages", or the header text)."""
        try:
            return dialog.inner_text(timeout=3000)[:200]
        except Exception:
            return ""

    def _fill_contact(self, dialog, profile) -> None:
        # Country code first (a <select> of "Singapore (+65)" style labels), then
        # the NATIONAL number — the field is separate from the country code.
        code = (profile.phone_country_code or "").strip()
        country_select = dialog.get_by_label("Phone country code")
        if code and country_select.count():
            try:
                options = country_select.first.locator("option").all_inner_texts()
                wanted = next((o for o in options if o.strip().endswith(f"({code})")), None)
                if wanted and country_select.first.input_value() != wanted:
                    country_select.first.select_option(label=wanted)
            except Exception as e:
                logger.debug("LinkedIn: country code select failed: %s", e)

        phone = dialog.get_by_label("Mobile phone number")
        national = "".join(ch for ch in (profile.phone or "") if ch.isdigit())
        if national and phone.count():
            field = phone.first
            if field.input_value().replace(" ", "") != national:
                field.fill("")
                field.fill(national)
                self._random_pause(0.3, 0.6)

    def _on_resume_step(self, dialog) -> bool:
        return dialog.get_by_role("button", name="Upload resume").count() > 0

    def _upload_resume(self, dialog, resume_pdf_path, upload_name: str) -> bool:
        """Upload via the "Upload resume" button's file chooser (there is no
        file input until it's clicked), then CONFIRM the uploaded file is the
        selected one. Uploads are stored on the owner's LinkedIn account."""
        button = dialog.get_by_role("button", name="Upload resume")
        try:
            with self.page.expect_file_chooser(timeout=10000) as chooser:
                button.first.click()
            chooser.value.set_files({
                "name": upload_name,
                "mimeType": "application/pdf",
                "buffer": Path(resume_pdf_path).read_bytes(),
            })
            self.page.wait_for_function(
                """(name) => [...document.querySelectorAll('dialog [role=radio]')]
                    .some(r => r.getAttribute('aria-label') === name
                               && r.getAttribute('aria-checked') === 'true')""",
                arg=upload_name, timeout=30000,
            )
            self._random_pause(1, 2)
            return True
        except Exception as e:
            logger.warning("LinkedIn: resume upload/selection failed: %s", e)
            return False

    def _fill_cover_letter(self, dialog, text: str) -> None:
        if not text:
            return
        # A TEXT BOX named "Cover letter" only: on the review page "Cover
        # letter" also labels a read-only summary section, and get_by_label
        # matched that — input_value() then crashed the application (SHIELD,
        # 2026-10-02, before Submit).
        area = dialog.get_by_role("textbox", name=re.compile("cover letter", re.I))
        try:
            if area.count() and area.first.is_visible() and not area.first.input_value():
                area.first.fill(text)
                self._random_pause(0.5, 1)
        except Exception as e:
            logger.debug("LinkedIn: cover letter field not fillable: %s", e)

    def _answer_known_questions(self, dialog, profile) -> None:
        """Fill questions ONLY from the owner's saved answers (autoapply.
        screening.find_answer: exact question, then keyword, then exact
        profile fields like City/Country). Nothing is ever guessed — an
        unanswered required question stops the application and is asked in
        Telegram (see _unanswered_required)."""
        answers = profile.screening_answers or {}
        self._answer_choice_questions(dialog, answers, profile)
        for field in dialog.locator("input[type='text'], input[type='number'], input:not([type]), "
                                    "textarea, select").all():
            try:
                if not field.is_visible():
                    continue
                label = field.evaluate(FIELD_LABEL_JS) or ""
                if not label or "phone" in label.lower() or "email" in label.lower():
                    continue  # contact fields are _fill_contact's job
                answer = find_answer(label, answers, profile)
                if not answer:
                    continue
                tag = field.evaluate("e => e.tagName.toLowerCase()")
                if tag == "select":
                    if field.input_value() != answer:
                        field.select_option(label=str(answer))
                elif not field.input_value():
                    field.fill(str(answer))
                    self._random_pause(0.2, 0.5)
            except Exception as e:
                logger.debug("LinkedIn: couldn't answer a question: %s", e)

    def _unanswered_required(self, dialog) -> list[dict]:
        """Required questions still empty/invalid on the current step, as
        {"text", "kind", "options"} — kind is choice/select/number/text and
        options are the form's real choices (for Telegram buttons)."""
        try:
            return dialog.evaluate(r"""d => {
                const out = [], seen = new Set();
                const fieldLabel = FIELD_LABEL_JS;
                const push = (q) => { if (q.text && !seen.has(q.text)) { seen.add(q.text); out.push(q); } };
                for (const e of d.querySelectorAll('input, select, textarea')) {
                    if (e.type === 'radio' || e.type === 'checkbox' || e.type === 'file' || e.type === 'hidden') continue;
                    const req = e.required || e.getAttribute('aria-required') === 'true';
                    const invalid = e.getAttribute('aria-invalid') === 'true';
                    const empty = !e.value || /^select an option$/i.test(e.value);
                    if (!((req && empty) || invalid)) continue;
                    const text = fieldLabel(e).replace(/\*\s*$/, '').trim().slice(0, 200);
                    if (e.tagName === 'SELECT') {
                        const options = [...e.options].map(o => o.text.trim())
                            .filter(t => t && !/^select an option$/i.test(t));
                        push({text, kind: 'select', options});
                    } else {
                        const numeric = e.type === 'number' || /numeric/i.test(e.id || '') ||
                            /how many|years of|number of/i.test(text);
                        push({text, kind: numeric ? 'number' : 'text', options: []});
                    }
                }
                const questionText = QUESTION_TEXT_JS;
                for (const fs of d.querySelectorAll('fieldset')) {
                    const radios = [...fs.querySelectorAll('[role=radio]')];
                    const inputs = fs.querySelectorAll('input[type=radio]');
                    const picked = radios.some(r => r.getAttribute('aria-checked') === 'true') ||
                        [...inputs].some(r => r.checked);
                    if (!(radios.length || inputs.length) || picked) continue;
                    const options = radios.length ? radios.map(r => r.innerText.trim()).filter(Boolean)
                        : [...inputs].map(i => (i.labels && i.labels[0] ? i.labels[0].innerText.trim() : '')).filter(Boolean);
                    push({text: questionText(fs), kind: 'choice', options});
                }
                return out;
            }""".replace("QUESTION_TEXT_JS", QUESTION_TEXT_JS).replace("FIELD_LABEL_JS", FIELD_LABEL_JS))
        except Exception:
            return []

    def _answer_choice_questions(self, dialog, answers: dict, profile=None) -> None:
        """Yes/No style radio groups: find the saved answer for the question
        text, then pick the option whose visible text equals it."""
        for group in dialog.locator("fieldset").all():
            try:
                options = group.locator("[role='radio']")
                if not options.count():
                    continue
                if group.locator("[role='radio'][aria-checked='true'], input[type='radio']:checked").count():
                    continue
                answer = find_answer(group.evaluate(QUESTION_TEXT_JS), answers, profile)
                if answer:
                    # Live markup: each option is <div role="radio" aria-label=
                    # "<the QUESTION>"><input type=radio><p>Yes</p></div> — the
                    # accessible name is the question, so match the visible text.
                    option = options.filter(has_text=re.compile(rf"^\s*{re.escape(answer)}\s*$", re.I))
                    if option.count():
                        option.first.click()
                        self._random_pause(0.3, 0.6)
            except Exception as e:
                logger.debug("LinkedIn: couldn't answer a choice question: %s", e)

    def _uncheck_follow_company(self, dialog) -> None:
        """LinkedIn pre-ticks "Follow <company> to stay up to date"; untick it
        (the owner shouldn't end up following every company applied to).
        Live markup (2026-10-02): <div role="checkbox" aria-label="Follow
        Robert Walters to stay up to date…" aria-checked="true"> wrapping a
        hidden input with an EMPTY <label> — the first version read that
        label, matched nothing, and every application followed the company."""
        box = dialog.locator("[role='checkbox'][aria-checked='true']").filter(
            has_text=re.compile(r"^\s*follow\b", re.I))
        try:
            if box.count():
                box.first.click()
                self._random_pause(0.3, 0.6)
                if box.count():
                    logger.warning("LinkedIn: 'Follow company' is still ticked after clicking it")
        except Exception as e:
            logger.debug("LinkedIn: couldn't untick Follow: %s", e)

    def _close_post_submit_dialog(self) -> None:
        for name in ("Done", "Dismiss", "Close"):
            btn = self.page.get_by_role("button", name=name, exact=True)
            try:
                if btn.count():
                    btn.first.click()
                    return
            except Exception:
                continue

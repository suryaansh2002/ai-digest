"""Indeed Apply (smartapply.indeed.com) automation.

Rebuilt 2026-10-02 against the live form (a "Software Engineer, Agentic
Applications" posting, signed in, inspected read-only):

1. **CV step** (`…/resume-selection-module/resume-selection`): the account's
   stored resume is pre-selected (a radio card) and a file input uploads
   another. The tailored PDF is uploaded and must end up the selected card —
   otherwise the application stops rather than send the old resume (the
   same trap as LinkedIn's).
2. **Screener questions** (`…/questions-module/questions/N`): each question is
   `<fieldset name="q_<hash>">` whose `<legend>` holds the question text
   (with a "* required" suffix). Checkboxes = pick-several, radios = pick-one;
   free-text/number/select questions are plain `name="q_…"` controls. They're
   answered ONLY from the owner's saved answers (autoapply.screening); any
   required one left unanswered stops the application BEFORE Continue and is
   asked in Telegram (ApplyResult.needs_answers).
Some postings open with **contact info** and **location** steps first
(prefilled from the Indeed profile, nothing required): plain Continue.
After every Continue the URL changes a few seconds late (single-page app), so
the next step is awaited, not read immediately.

3. A **review** step with the final submit button, then Indeed's own
   confirmation ("Your application has been submitted", /post-apply).

The searcher hands over the detail pane's "Apply now" link — the smartapply
form itself — as apply_url (a direct /viewjob visit gets a Cloudflare page).
Every smartapply page carries Google's INVISIBLE reCAPTCHA badge, which is not
a challenge (BaseApplier._detect_captcha ignores it). Indeed only works in a
visible browser window (apply_mode "watch").
"""
from __future__ import annotations

import logging
import re
from pathlib import Path
from urllib.parse import urlparse

from autoapply.apply.base import ApplyResult, BaseApplier
from autoapply.screening import find_answer

logger = logging.getLogger(__name__)

SUBMITTED_TEXT_MARKERS = (
    "application has been submitted",
    "your application was sent",
    "application submitted",
)
CONFIRMATION_URL_MARKERS = ("post-apply",)
MAX_STEPS = 12
NEXT_STEP_TIMEOUT_MS = 15000
CONTINUE_BUTTON = re.compile(r"^\s*continue\s*$", re.I)
# The final button: "Submit your application" (also matches "Submit application").
SUBMIT_BUTTON = re.compile(r"^\s*submit\b", re.I)

RESUME_RADIO = "input[type='radio'][name='resume-selection']"
RESUME_FILE_INPUT = ("[data-testid='resume-selection-file-resume-radio-card-file-input'], "
                     "input[type='file']")

# Question text, kind and options for every Indeed screener question on the
# page, and whether it still needs an answer. Mirrors the live markup above.
QUESTIONS_JS = r"""() => {
  const clean = t => (t || '').replace(/\s+/g, ' ').replace(/\*?\s*required\s*$/i, '')
                             .replace(/\*\s*$/, '').trim();
  const labelOf = e => clean((e.labels && e.labels[0] && e.labels[0].innerText) || e.getAttribute('aria-label') || '');
  const out = [];
  for (const fs of document.querySelectorAll('fieldset[name^="q_"]')) {
    const legend = fs.querySelector('legend');
    const boxes = [...fs.querySelectorAll('input[type=checkbox], input[type=radio]')];
    if (!boxes.length) continue;
    const required = fs.getAttribute('aria-required') === 'true' || /\*/.test(legend ? legend.innerText : '');
    out.push({name: fs.getAttribute('name'), text: clean(legend ? legend.innerText : ''),
              kind: boxes[0].type === 'checkbox' ? 'multi' : 'choice',
              options: boxes.map(labelOf).filter(Boolean), required,
              answered: boxes.some(b => b.checked)});
  }
  const seen = new Set(out.map(q => q.name));
  for (const e of document.querySelectorAll('input[name^="q_"], select[name^="q_"], textarea[name^="q_"]')) {
    if (seen.has(e.name) || e.type === 'checkbox' || e.type === 'radio' || e.type === 'hidden') continue;
    seen.add(e.name);
    const required = e.required || e.getAttribute('aria-required') === 'true';
    const kind = e.tagName === 'SELECT' ? 'select' : (e.type === 'number' ? 'number' : 'text');
    const options = e.tagName === 'SELECT'
      ? [...e.options].map(o => o.text.trim()).filter(t => t && !/^select/i.test(t)) : [];
    out.push({name: e.name, text: labelOf(e), kind, options, required,
              answered: !!(e.value && !/^select/i.test(e.value))});
  }
  return out;
}"""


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


def on_blocked_page(page) -> bool:
    """Cloudflare's "Blocked - Indeed.com": every headless browser gets it,
    on search and on the application form (verified 2026-10-02)."""
    try:
        title = page.title()
    except Exception:
        return False
    return isinstance(title, str) and title.strip().lower().startswith("blocked")


def _signin_required() -> ApplyResult:
    return ApplyResult(
        success=False, login_required=True,
        login_domain="indeed.com", login_portal_type="indeed",
        error_message="Indeed sign-in required",
    )


def match_options(answer: str, options: list[str], multi: bool = False) -> list[str]:
    """Which of the form's options a saved answer selects. The whole answer
    as an exact (any case) option first — options themselves contain commas
    ("No, I do not require sponsorship to work in this country"). A short
    answer like "No" also selects the ONE option that starts with it. Only for
    pick-several questions is the answer split on commas/semicolons. Returns
    [] when it isn't unambiguous — the question is then asked, not guessed."""
    whole = [o for o in options if o.casefold() == (answer or "").strip().casefold()]
    if whole:
        return whole
    picked: list[str] = []
    parts = re.split(r"[;,]\s*", answer or "") if multi else [answer or ""]
    for part in parts:
        part = part.strip()
        if not part:
            continue
        exact = [o for o in options if o.casefold() == part.casefold()]
        prefix = [o for o in options if re.match(rf"^{re.escape(part)}\b", o, re.I)]
        hit = exact or (prefix if len(prefix) == 1 else [])
        if not hit:
            return []
        picked.extend(h for h in hit if h not in picked)
    return picked


def _upload_name(profile, company: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9]+", "_", company).strip("_")[:40] or "Resume"
    return f"{profile.first_name}_{profile.last_name}_Resume_{slug}.pdf"


class IndeedApplier(BaseApplier):
    """Automate Indeed Apply (smartapply) submissions."""

    ELEMENT_TIMEOUT: int = 8000

    def _do_apply(self, job, resume_pdf_path, cover_letter_text, profile) -> ApplyResult:
        page = self.page
        logger.info("Indeed: applying to %s at %s", job.raw.title, job.raw.company)
        self._safe_goto(job.raw.apply_url)
        self._random_pause(2, 4)
        if on_blocked_page(page):
            return ApplyResult(success=False, error_message=(
                "Indeed blocked the browser (\"Blocked - Indeed.com\") — it blocks headless "
                "browsers; this needs a visible-window run"))
        if on_indeed_signin_page(page):
            return _signin_required()
        if "smartapply.indeed.com" not in page.url:
            if "indeed.com" not in (urlparse(page.url).hostname or ""):
                return ApplyResult(success=False, manual_required=True,
                                   error_message="Redirected to external ATS")
            return ApplyResult(success=False, manual_required=True,
                               error_message="Not an Indeed Apply job (no smartapply form)")

        self._wait_for_form_start()
        resume_done = False
        stuck = 0
        for step in range(MAX_STEPS):
            self._random_pause(1.5, 2.5)
            self._wait_for_step()
            if on_indeed_signin_page(page):
                return _signin_required()
            if self._detect_captcha():
                return ApplyResult(success=False, captcha_detected=True,
                                   error_message="CAPTCHA detected in the Indeed application form")

            if "resume-selection" in page.url and not resume_done:
                if not resume_pdf_path or not self._attach_resume(Path(resume_pdf_path),
                                                                  _upload_name(profile, job.raw.company)):
                    return ApplyResult(
                        success=False,
                        error_message="Couldn't attach the tailored resume on Indeed — stopped "
                                      "rather than send the account's stored one")
                resume_done = True

            unanswered = self._answer_questions(profile)
            if unanswered:
                return ApplyResult(
                    success=False, needs_answers=unanswered,
                    error_message="Indeed needs answers the bot doesn't have: "
                                  + "; ".join(q["text"] for q in unanswered))

            submit = self._button(SUBMIT_BUTTON)
            if submit is not None:
                stopped = self._final_submit(submit)
                if stopped:
                    return stopped
                self._random_pause(3, 5)
                return self._after_submit(
                    "Indeed", self._wait_for_confirmation(SUBMITTED_TEXT_MARKERS, CONFIRMATION_URL_MARKERS))

            nxt = self._button(CONTINUE_BUTTON)
            if nxt is None:
                return ApplyResult(success=False,
                                   error_message=f"Indeed: no Continue/Submit on step {step + 1} ({page.url})")
            before = page.url
            nxt.click()
            if self._wait_for_next_step(before):
                stuck = 0
                continue
            # Indeed kept the form on this step. Read + fill once more (late
            # renders); only a second refusal is reported.
            stuck += 1
            if stuck >= 2:
                remaining = self._answer_questions(profile, fill=False)
                if remaining:
                    return ApplyResult(success=False, needs_answers=remaining,
                                       error_message="Indeed kept the form on the same step: "
                                                     + "; ".join(q["text"] for q in remaining))
                return ApplyResult(success=False,
                                   error_message=f"Indeed won't move past {page.url} (check the screenshot)")

        return ApplyResult(success=False, error_message="Could not complete Indeed application — ran out of steps")

    # ------------------------------------------------------------------

    def _wait_for_form_start(self) -> None:
        """The apply link lands on applybyapplyablejobid, which redirects into
        the form (/form/...) a few seconds later."""
        try:
            self.page.wait_for_function("() => location.pathname.includes('/form/')", timeout=20000)
        except Exception:
            logger.debug("Indeed: form didn't start within 20s (%s)", self.page.url)

    def _wait_for_step(self) -> None:
        """A questions step renders its fields AFTER the page loads (live
        2026-10-02): read immediately, nothing was filled and Continue was
        pressed on an empty form. Wait for the questions to exist first."""
        if "questions-module" not in self.page.url:
            return
        try:
            self.page.wait_for_selector("fieldset[name^='q_'], [name^='q_']", timeout=10000, state="attached")
            self._random_pause(0.5, 1)
        except Exception:
            logger.debug("Indeed: no questions rendered on %s", self.page.url)

    def _wait_for_next_step(self, before: str) -> bool:
        """The form is a single-page app: after Continue the next step renders
        and the URL changes several seconds later (live 2026-10-02 — reading
        it after 2-3s took a working CV step for a stuck one). Wait for it."""
        try:
            self.page.wait_for_function("(p) => location.href !== p", arg=before,
                                        timeout=NEXT_STEP_TIMEOUT_MS)
        except Exception:
            return False
        self._random_pause(1, 2)
        return True

    def _button(self, pattern: re.Pattern):
        for b in self.page.get_by_role("button").all():
            try:
                if b.is_visible() and pattern.match((b.inner_text() or "").strip()):
                    return b
            except Exception:
                continue
        return None

    def _attach_resume(self, resume_pdf_path: Path, upload_name: str) -> bool:
        """Upload the tailored PDF and CONFIRM the selected CV card is it."""
        if not resume_pdf_path.exists():
            return False
        try:
            file_input = self.page.locator(RESUME_FILE_INPUT).first
            file_input.set_input_files({"name": upload_name, "mimeType": "application/pdf",
                                        "buffer": resume_pdf_path.read_bytes()})
            self.page.wait_for_function(
                """(name) => [...document.querySelectorAll("input[type=radio][name='resume-selection']")]
                    .some(r => r.checked && r.labels && r.labels[0] && r.labels[0].innerText.includes(name))""",
                arg=upload_name, timeout=30000,
            )
            self._random_pause(1, 2)
            return True
        except Exception as e:
            logger.warning("Indeed: resume upload/selection failed: %s", e)
            return False

    def _answer_questions(self, profile, fill: bool = True) -> list[dict]:
        """Fill every screener question that has a saved answer; return the
        REQUIRED ones still unanswered (as needs_answers entries)."""
        try:
            questions = self.page.evaluate(QUESTIONS_JS)
        except Exception as e:
            logger.debug("Indeed: couldn't read questions: %s", e)
            return []
        answers = profile.screening_answers or {}
        missing = []
        for q in questions:
            if q["answered"]:
                continue
            answer = find_answer(q["text"], answers, profile) if fill else None
            if answer and self._fill(q, answer):
                continue
            if q["required"]:
                missing.append({"text": q["text"] or "(an unlabelled question)",
                                "kind": q["kind"], "options": q["options"]})
        return missing

    def _fill(self, q: dict, answer: str) -> bool:
        page = self.page
        try:
            if q["kind"] in ("choice", "multi"):
                picked = match_options(answer, q["options"], multi=q["kind"] == "multi")
                if not picked or (q["kind"] == "choice" and len(picked) != 1):
                    return False
                group = page.locator(f"fieldset[name='{q['name']}']")
                for option in picked:
                    group.get_by_label(option, exact=True).first.check()
                    self._random_pause(0.2, 0.5)
                return True
            control = page.locator(f"[name='{q['name']}']").first
            if q["kind"] == "select":
                picked = match_options(answer, q["options"])
                if len(picked) != 1:
                    return False
                control.select_option(label=picked[0])
            else:
                control.fill(str(answer))
            self._random_pause(0.2, 0.5)
            return True
        except Exception as e:
            logger.debug("Indeed: couldn't fill %r: %s", q.get("text"), e)
            return False

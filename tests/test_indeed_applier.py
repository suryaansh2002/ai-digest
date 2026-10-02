"""Indeed Apply (smartapply) applier, against a fake that models the live
form inspected 2026-10-02: CV step (stored resume pre-selected) →
screener questions (fieldset[name=q_…] + legend; checkbox = pick-several,
radio = pick-one) → review with the final submit → Indeed's confirmation."""
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from autoapply.apply import indeed as mod
from autoapply.apply.indeed import IndeedApplier, match_options
from autoapply.filter import ScoredJob
from autoapply.search.base import RawJob

SMARTAPPLY = "https://smartapply.indeed.com/beta/indeedapply/applybyapplyablejobid?x=1"
RESUME_URL = "https://smartapply.indeed.com/beta/indeedapply/form/resume-selection-module/resume-selection"
QUESTIONS_URL = "https://smartapply.indeed.com/beta/indeedapply/form/questions-module/questions/1"
REVIEW_URL = "https://smartapply.indeed.com/beta/indeedapply/form/review-module"

AUTHORIZED = {"name": "q_auth", "text": "Are you authorized to work in the country this role is listed in?",
              "kind": "multi", "options": ["United States", "Singapore", "No", "N.A. - this is a remote position"],
              "required": True, "answered": False}
SPONSOR = {"name": "q_sponsor", "text": "Will you require sponsorship to continue or extend your current work "
                                        "authorization status, either now or in the future?",
           "kind": "choice", "options": ["Yes, I will require Simular to sponsor my employment",
                                         "No, I do not require sponsorship to work in this country"],
           "required": True, "answered": False}


class _Button:
    def __init__(self, page, text):
        self.page, self.text, self.clicks = page, text, 0

    def is_visible(self):
        return True

    def inner_text(self):
        return self.text

    def click(self):
        self.clicks += 1
        self.page.clicked.append(self.text)
        if self.text == "Continue":
            self.page.advance()


class _Locator:
    def __init__(self, page, selector):
        self.page, self.selector = page, selector

    @property
    def first(self):
        return self

    def get_by_label(self, label, exact=False):
        return _Option(self.page, self.selector, label)

    def set_input_files(self, payload):
        self.page.uploaded = payload["name"]

    def fill(self, value):
        self.page.filled.append(value)

    def select_option(self, label):
        self.page.filled.append(label)


class _Option:
    def __init__(self, page, selector, label):
        self.page, self.selector, self.label = page, selector, label

    @property
    def first(self):
        return self

    def check(self):
        self.page.checked.append(self.label)
        name = self.selector.split("'")[1]
        for q in self.page.step["questions"]:
            if q["name"] == name:
                q["answered"] = True


class FakeIndeedPage:
    def __init__(self, steps, upload_sticks=True, confirms=True):
        self.steps, self.i = steps, 0
        self.upload_sticks, self.confirms = upload_sticks, confirms
        self.uploaded, self.checked, self.filled, self.clicked = None, [], [], []

    @property
    def step(self):
        return self.steps[self.i]

    @property
    def url(self):
        return self.step["url"]

    def advance(self):
        self.i = min(self.i + 1, len(self.steps) - 1)

    def goto(self, url, **kw):
        self.i = 0

    def title(self):
        return "Indeed Apply"

    def query_selector_all(self, selector):
        return []          # no CAPTCHA challenge (the invisible badge is ignored)

    def evaluate(self, script, *args):
        if script == mod.QUESTIONS_JS:
            return [dict(q) for q in self.step.get("questions", [])]
        return None

    def get_by_role(self, role, **kw):
        return SimpleNamespace(all=lambda: [_Button(self, t) for t in self.step.get("buttons", [])])

    def locator(self, selector):
        return _Locator(self, selector)

    def wait_for_selector(self, selector, timeout=None, state=None):
        return True

    def wait_for_function(self, script, arg=None, timeout=None):
        if "location.pathname" in script:
            return True
        if "location.href !== p" in script:  # the next step after Continue
            if self.url == arg:
                raise TimeoutError("still on the same step")
            return True
        if "resume-selection" in script:
            if not (self.upload_sticks and self.uploaded == arg):
                raise TimeoutError("not selected")
            return True
        if not self.confirms:
            raise TimeoutError("no confirmation")
        return True


def _steps(questions=None):
    return [
        {"url": RESUME_URL, "buttons": ["Continue"]},
        {"url": QUESTIONS_URL, "buttons": ["Continue"], "questions": questions or [dict(AUTHORIZED), dict(SPONSOR)]},
        {"url": REVIEW_URL, "buttons": ["Submit your application"]},
    ]


def _job():
    raw = RawJob(title="Software Engineer, Agentic Applications", company="Simular", location="Singapore",
                 salary=None, description="", apply_url=SMARTAPPLY, platform="indeed",
                 external_id="indeed-1", posted_at=None)
    return ScoredJob(id="1", raw=raw, score=75, pass_filter=True, skip_reason=None)


def _profile(answers=None):
    return SimpleNamespace(first_name="Jane", last_name="Doe", city="Singapore", country="Singapore",
                           zip_code="", screening_answers=answers or {})


@pytest.fixture
def resume(tmp_path):
    p = tmp_path / "r.pdf"
    p.write_bytes(b"%PDF")
    return p


@patch("autoapply.apply.base.time.sleep")
def test_full_flow_uploads_the_tailored_resume_answers_and_submits(_sleep, resume):
    page = FakeIndeedPage(_steps())
    answers = {"authorized to work": "Singapore", "sponsorship": "No"}
    result = IndeedApplier(page)._do_apply(_job(), resume, "", _profile(answers))
    assert result.success is True and result.submit_clicked is True
    assert page.uploaded == "Jane_Doe_Resume_Simular.pdf"
    assert page.checked == ["Singapore", "No, I do not require sponsorship to work in this country"]
    assert page.clicked[-1] == "Submit your application"


@patch("autoapply.apply.base.time.sleep")
def test_unanswered_required_questions_stop_before_continue(_sleep, resume):
    page = FakeIndeedPage(_steps())
    result = IndeedApplier(page)._do_apply(_job(), resume, "", _profile({}))
    assert [q["text"] for q in result.needs_answers] == [AUTHORIZED["text"], SPONSOR["text"]]
    assert result.needs_answers[0]["kind"] == "multi" and "Singapore" in result.needs_answers[0]["options"]
    assert page.i == 1 and page.clicked == ["Continue"]   # never pressed Continue on the questions
    assert "Submit your application" not in page.clicked


@patch("autoapply.apply.base.time.sleep")
def test_dry_run_stops_before_submit(_sleep, resume):
    page = FakeIndeedPage(_steps())
    answers = {"authorized to work": "Singapore", "sponsorship": "No"}
    result = IndeedApplier(page, dry_run=True)._do_apply(_job(), resume, "", _profile(answers))
    assert result.dry_run is True and "Submit your application" not in page.clicked


@patch("autoapply.apply.base.time.sleep")
def test_resume_that_doesnt_end_up_selected_stops_everything(_sleep, resume):
    page = FakeIndeedPage(_steps(), upload_sticks=False)
    result = IndeedApplier(page)._do_apply(_job(), resume, "", _profile({"sponsorship": "No"}))
    assert result.success is False and "tailored resume" in result.error_message
    assert page.clicked == []                               # not even Continue


@patch("autoapply.apply.base.time.sleep")
def test_no_confirmation_is_unconfirmed_not_success(_sleep, resume):
    page = FakeIndeedPage(_steps(), confirms=False)
    answers = {"authorized to work": "Singapore", "sponsorship": "No"}
    result = IndeedApplier(page)._do_apply(_job(), resume, "", _profile(answers))
    assert result.success is False and result.submit_clicked is True


@patch("autoapply.apply.base.time.sleep")
def test_ambiguous_saved_answer_is_asked_not_guessed(_sleep, resume):
    q = dict(SPONSOR, options=["Yes, now", "Yes, in the future", "No"])
    page = FakeIndeedPage(_steps([q]))
    result = IndeedApplier(page)._do_apply(_job(), resume, "", _profile({"sponsorship": "Yes"}))
    assert result.needs_answers and page.checked == []


def test_option_matching():
    opts = SPONSOR["options"]
    assert match_options("No", opts) == [opts[1]]                         # unique prefix
    assert match_options(opts[1], opts) == [opts[1]]                      # full label containing a comma
    assert match_options("Maybe", opts) == []
    assert match_options("Singapore, United States", AUTHORIZED["options"], multi=True) == ["Singapore", "United States"]
    assert match_options("Singapore, Mars", AUTHORIZED["options"], multi=True) == []
    assert match_options("Yes", ["Yes, now", "Yes, later"]) == []         # ambiguous


@patch("autoapply.apply.base.time.sleep")
def test_signin_page_is_login_required(_sleep, resume):
    page = FakeIndeedPage(_steps())
    page.title = lambda: "Sign In | Indeed Accounts"
    assert IndeedApplier(page)._do_apply(_job(), resume, "", _profile()).login_required is True



@patch("autoapply.apply.base.time.sleep")
def test_questions_that_render_late_are_filled_not_skipped(_sleep, resume):
    """Live 2026-10-02: the questions step rendered after the page loaded; the
    applier read nothing, pressed Continue on an empty form and was held there."""
    page = FakeIndeedPage(_steps())
    real = page.evaluate
    state = {"reads": 0}

    def late(script, *args):
        if script == mod.QUESTIONS_JS and "questions-module" in page.url:
            state["reads"] += 1
            if state["reads"] == 1:
                return []            # not rendered yet on the first read
        return real(script, *args)

    page.evaluate = late
    # Continue on the questions step only advances once both are answered.
    original_advance = page.advance

    def guarded_advance():
        if "questions-module" in page.url and not all(q["answered"] for q in page.step["questions"]):
            return
        original_advance()

    page.advance = guarded_advance
    answers = {"authorized to work": "Singapore", "sponsorship": "No"}
    result = IndeedApplier(page)._do_apply(_job(), resume, "", _profile(answers))
    assert result.success is True
    assert page.checked == ["Singapore", "No, I do not require sponsorship to work in this country"]


@patch("autoapply.apply.base.time.sleep")
def test_contact_and_location_steps_before_the_cv_are_passed(_sleep, resume):
    """Live 2026-10-02 (RUNSUN): contact info and location steps (prefilled,
    nothing required) come before the CV step."""
    base = "https://smartapply.indeed.com/beta/indeedapply/form/"
    page = FakeIndeedPage([{"url": base + "contact-info-module", "buttons": ["Continue"]},
                           {"url": base + "profile-location", "buttons": ["Continue"]}] + _steps())
    answers = {"authorized to work": "Singapore", "sponsorship": "No"}
    result = IndeedApplier(page, dry_run=True)._do_apply(_job(), resume, "", _profile(answers))
    assert result.dry_run is True and page.uploaded == "Jane_Doe_Resume_Simular.pdf"


@patch("autoapply.apply.base.time.sleep")
def test_continue_that_never_advances_is_reported_not_looped(_sleep, resume):
    page = FakeIndeedPage(_steps())
    page.advance = lambda: None                     # Indeed keeps the form on the CV step
    result = IndeedApplier(page)._do_apply(_job(), resume, "", _profile())
    assert result.success is False and "won't move past" in result.error_message
    assert page.clicked == ["Continue", "Continue"]  # one retry, then reported


@patch("autoapply.apply.base.time.sleep")
def test_hand_off_to_an_external_ats_is_reported_for_the_redirect_retry(_sleep, resume):
    """bot_loop._apply_to_job retries with the matching applier on exactly
    this message."""
    page = FakeIndeedPage([{"url": "https://boards.greenhouse.io/acme/jobs/1", "buttons": []}])
    result = IndeedApplier(page)._do_apply(_job(), resume, "", _profile())
    assert result.manual_required is True and "external ats" in result.error_message.lower()


@patch("autoapply.apply.base.time.sleep")
def test_blocked_page_is_reported_not_filled(_sleep, resume):
    """What a headless browser gets on the form (live 2026-10-02)."""
    page = FakeIndeedPage(_steps())
    page.title = lambda: "Blocked - Indeed.com"
    result = IndeedApplier(page)._do_apply(_job(), resume, "", _profile())
    assert result.success is False and "blocked" in result.error_message.lower()
    assert page.uploaded is None and page.clicked == []

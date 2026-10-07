"""Unit tests for the ATS appliers — ported/adapted from the forked
AutoApply's tests/test_appliers_ats.py pattern (fake MagicMock Playwright
page). Covers Greenhouse, Lever, and Ashby's happy/failure paths; LinkedIn and
Indeed follow the same shape and are covered more lightly.
"""
from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from autoapply.apply.ashby import AshbyApplier
from autoapply.apply.greenhouse import GreenhouseApplier
from autoapply.apply.indeed import IndeedApplier
from autoapply.apply.lever import LeverApplier
from autoapply.apply.linkedin import LinkedInApplier
from autoapply.filter import ScoredJob
from autoapply.search.base import RawJob


def _make_profile(**overrides):
    profile = MagicMock()
    profile.full_name = overrides.get("full_name", "Jane Doe")
    profile.first_name = overrides.get("first_name", "Jane")
    profile.last_name = overrides.get("last_name", "Doe")
    profile.email = overrides.get("email", "jane@example.com")
    profile.phone_full = overrides.get("phone_full", "+1-555-0100")
    profile.linkedin_url = overrides.get("linkedin_url", "https://linkedin.com/in/janedoe")
    profile.portfolio_url = overrides.get("portfolio_url", "https://janedoe.dev")
    profile.location = overrides.get("location", "Remote")
    profile.screening_answers = overrides.get("screening_answers", {})
    return profile


def _make_scored_job(apply_url: str, platform: str = "greenhouse") -> ScoredJob:
    raw = RawJob(
        title="Software Engineer", company="Acme Corp", location="Remote",
        salary="$130K", description="Build things.", apply_url=apply_url,
        platform=platform, external_id=f"{platform}-123", posted_at=None,
    )
    return ScoredJob(id="test-uuid", raw=raw, score=85, pass_filter=True, skip_reason=None)


def _make_page(url: str = "https://example.com/apply"):
    page = MagicMock()
    page.url = url
    page.query_selector.return_value = None
    page.query_selector_all.return_value = []
    return page


@patch("autoapply.apply.base.time.sleep")
class TestGreenhouseApplier:
    def test_success(self, _sleep):
        page = _make_page("https://boards.greenhouse.io/acme/jobs/123")
        submit_btn = MagicMock()
        submit_btn.is_visible.return_value = True

        def qs(selector):
            if "submit_app" in selector or "type='submit'" in selector:
                return submit_btn
            return None

        page.query_selector.side_effect = qs
        applier = GreenhouseApplier(page)

        result = applier._do_apply(
            _make_scored_job("https://boards.greenhouse.io/acme/jobs/123"),
            None, "cover letter text", _make_profile(),
        )
        assert result.success is True
        submit_btn.click.assert_called_once()

    def test_no_submit_button_is_manual_required(self, _sleep):
        page = _make_page()
        applier = GreenhouseApplier(page)
        result = applier._do_apply(
            _make_scored_job("https://boards.greenhouse.io/acme/jobs/123"),
            None, "", _make_profile(),
        )
        assert result.success is False
        assert result.manual_required is True

    def test_captcha_short_circuits(self, _sleep):
        page = _make_page()
        challenge = MagicMock()
        challenge.is_visible.return_value = True
        challenge.get_attribute.return_value = "https://www.google.com/recaptcha/api2/bframe?k=x"
        challenge.evaluate.return_value = False
        challenge.bounding_box.return_value = {"width": 400, "height": 580}
        page.query_selector_all.side_effect = lambda sel: [challenge] if "recaptcha" in sel else []
        applier = GreenhouseApplier(page)
        result = applier._do_apply(
            _make_scored_job("https://boards.greenhouse.io/acme/jobs/123"),
            None, "", _make_profile(),
        )
        assert result.captcha_detected is True
        assert result.success is False


@patch("autoapply.apply.base.time.sleep")
class TestLeverApplier:
    def test_success(self, _sleep):
        page = _make_page("https://jobs.lever.co/acme/123/apply")
        form = MagicMock()
        submit_btn = MagicMock()
        submit_btn.is_visible.return_value = True

        def qs(selector):
            if "application-form" in selector or "postings-form" in selector:
                return form
            if "postings-btn" in selector or "type='submit'" in selector:
                return submit_btn
            return None

        page.query_selector.side_effect = qs
        applier = LeverApplier(page)

        result = applier._do_apply(
            _make_scored_job("https://jobs.lever.co/acme/123", platform="lever"),
            None, "", _make_profile(),
        )
        assert result.success is True

    def test_appends_apply_suffix_to_url(self, _sleep):
        page = _make_page("https://jobs.lever.co/acme/123/apply")
        page.query_selector.return_value = None  # no form -> manual_required
        applier = LeverApplier(page)
        applier._do_apply(
            _make_scored_job("https://jobs.lever.co/acme/123", platform="lever"),
            None, "", _make_profile(),
        )
        goto_url = page.goto.call_args[0][0]
        assert goto_url == "https://jobs.lever.co/acme/123/apply"

    def test_form_not_found_is_manual_required(self, _sleep):
        page = _make_page()
        page.query_selector.return_value = None
        applier = LeverApplier(page)
        result = applier._do_apply(
            _make_scored_job("https://jobs.lever.co/acme/123", platform="lever"),
            None, "", _make_profile(),
        )
        assert result.manual_required is True


@patch("autoapply.apply.base.time.sleep")
class TestAshbyApplier:
    def test_success_via_thank_you_text(self, _sleep):
        page = _make_page("https://jobs.ashbyhq.com/acme/application/123")
        submit_btn = MagicMock()
        thank_you = MagicMock()

        def qs(selector):
            if 'button[type="submit"]' in selector:
                return submit_btn
            if 'text="Thank you"' in selector or 'h1:has-text' in selector:
                return thank_you
            return None

        page.query_selector.side_effect = qs
        page.query_selector_all.return_value = []
        applier = AshbyApplier(page)

        result = applier._do_apply(
            _make_scored_job("https://jobs.ashbyhq.com/acme/application/123", platform="ashby"),
            None, "cover letter", _make_profile(),
        )
        assert result.success is True

    def test_screening_answers_matched_by_label(self, _sleep):
        page = _make_page("https://jobs.ashbyhq.com/acme/application/123")
        label = MagicMock()
        label.inner_text.return_value = "Are you authorized to work?"
        label.get_attribute.return_value = "auth_field"
        answer_input = MagicMock()
        answer_input.is_visible.return_value = True
        answer_input.input_value.return_value = ""
        answer_input.evaluate.return_value = "input"

        def qs(selector):
            if selector == "#auth_field":
                return answer_input
            return None

        page.query_selector.side_effect = qs
        page.query_selector_all.return_value = [label]

        profile = _make_profile(screening_answers={"are_you_authorized_to_work": "Yes"})
        applier = AshbyApplier(page)
        applier._answer_custom_questions(profile)

        answer_input.type.assert_any_call("Y")


@patch("autoapply.apply.base.time.sleep")
def test_linkedin_no_easy_apply_button_is_manual_required(_sleep):
    page = _make_page("https://www.linkedin.com/jobs/view/123/")
    page.query_selector.return_value = None
    applier = LinkedInApplier(page)
    result = applier._do_apply(
        _make_scored_job("https://www.linkedin.com/jobs/view/123/", platform="linkedin"),
        None, "", _make_profile(),
    )
    assert result.manual_required is True


@patch("autoapply.apply.base.time.sleep")
def test_indeed_external_ats_redirect_is_manual_required(_sleep):
    page = _make_page("https://boards.greenhouse.io/redirected")  # left indeed.com
    page.query_selector.return_value = None
    applier = IndeedApplier(page)
    result = applier._do_apply(
        _make_scored_job("https://www.indeed.com/viewjob?jk=abc", platform="indeed"),
        None, "", _make_profile(),
    )
    assert result.manual_required is True
    assert "external" in (result.error_message or "").lower()


@pytest.mark.parametrize("applier_cls", [
    GreenhouseApplier, LeverApplier, AshbyApplier, LinkedInApplier, IndeedApplier,
])
@patch("autoapply.apply.base.time.sleep")
def test_retries_dont_happen_on_manual_required(_sleep, applier_cls):
    """BaseApplier.apply must not retry manual_required/captcha results."""
    page = _make_page()
    page.query_selector.return_value = None
    page.query_selector_all.return_value = []
    applier = applier_cls(page)

    result = applier.apply(
        _make_scored_job("https://example.com/apply"), None, "", _make_profile(),
    )
    assert result.attempts == 1


# ---------------------------------------------------------------------------
# Indeed smartapply (2026-09-26): the searcher hands over the smartapply form
# URL directly; a signed-out browser gets "Sign In | Indeed Accounts" at that
# same URL; success needs Indeed's confirmation, not just a Submit click.
# ---------------------------------------------------------------------------

SMARTAPPLY = "https://smartapply.indeed.com/beta/indeedapply/applybyapplyablejobid?x=1"


def _smartapply_page(title="Apply | Indeed", confirmed=True):
    page = _make_page(SMARTAPPLY)
    page.title.return_value = title
    submit_btn = MagicMock()
    submit_btn.is_visible.return_value = True
    page.query_selector.side_effect = lambda sel: submit_btn if "Submit" in sel else None
    if not confirmed:
        page.wait_for_function.side_effect = TimeoutError("no confirmation")
    return page, submit_btn


@patch("autoapply.apply.base.time.sleep")
def test_indeed_signin_page_is_login_required_and_nothing_is_filled(_sleep):
    page, submit_btn = _smartapply_page(title="Sign In | Indeed Accounts")
    result = IndeedApplier(page)._do_apply(
        _make_scored_job(SMARTAPPLY, platform="indeed"), None, "", _make_profile(),
    )
    assert result.login_required is True and result.login_domain == "indeed.com"
    page.fill.assert_not_called()
    submit_btn.click.assert_not_called()


# ---------------------------------------------------------------------------
# Workday (2026-09-28): sign-in handed to the owner; Submit only via the hook.
# ---------------------------------------------------------------------------

from autoapply.apply.workday import NEXT_BUTTON, SIGN_IN_SELECTORS, WorkdayApplier  # noqa: E402

WD_URL = "https://nvidia.wd5.myworkdayjobs.com/en-US/NVIDIAExternalCareerSite/job/x_JR1"


def _visible(text=""):
    el = MagicMock()
    el.is_visible.return_value = True
    el.inner_text.return_value = text
    return el


def _workday_page(signed_in=True, next_labels=("Save and Continue", "Submit")):
    page = _make_page(WD_URL)
    apply_btn, manual_btn = _visible("Apply"), _visible("Apply Manually")
    labels = list(next_labels)
    buttons = [_visible(label) for label in labels]
    state = {"i": 0}
    for b in buttons:
        b.click.side_effect = lambda: state.__setitem__("i", state["i"] + 1)

    def qs(sel):
        if sel == '[data-automation-id="adventureButton"]':
            return apply_btn
        if sel == '[data-automation-id="applyManually"]':
            return manual_btn
        if sel == SIGN_IN_SELECTORS:
            return None if signed_in else _visible("Sign In")
        if sel == NEXT_BUTTON:
            return buttons[state["i"]] if state["i"] < len(buttons) else None
        return None

    page.query_selector.side_effect = qs
    page.query_selector_all.return_value = []
    return page, buttons


@patch("autoapply.apply.base.time.sleep")
def test_workday_sign_in_is_handed_to_the_owner(_sleep):
    page, buttons = _workday_page(signed_in=False)
    result = WorkdayApplier(page)._do_apply(
        _make_scored_job(WD_URL, platform="workday"), None, "", _make_profile(),
    )
    assert result.login_required is True
    assert result.login_domain == "nvidia.wd5.myworkdayjobs.com"
    page.fill.assert_not_called()
    assert not any(b.click.called for b in buttons)


@patch("autoapply.apply.base.time.sleep")
def test_workday_dry_run_saves_steps_but_never_clicks_submit(_sleep):
    page, (save_btn, submit_btn) = _workday_page()
    result = WorkdayApplier(page, dry_run=True)._do_apply(
        _make_scored_job(WD_URL, platform="workday"), None, "", _make_profile(),
    )
    assert result.dry_run is True
    save_btn.click.assert_called_once()
    submit_btn.click.assert_not_called()


@patch("autoapply.apply.base.time.sleep")
def test_workday_submit_needs_confirmation(_sleep):
    page, (_, submit_btn) = _workday_page()
    page.wait_for_function.side_effect = TimeoutError("no confirmation")
    result = WorkdayApplier(page)._do_apply(
        _make_scored_job(WD_URL, platform="workday"), None, "", _make_profile(),
    )
    submit_btn.click.assert_called_once()
    assert result.success is False and result.submit_clicked is True



def _frame(src, visible=True, in_badge=False, size=(400, 580)):
    el = MagicMock()
    el.is_visible.return_value = visible
    el.get_attribute.return_value = src
    el.evaluate.return_value = in_badge
    el.bounding_box.return_value = {"width": size[0], "height": size[1]}
    return el


@pytest.mark.parametrize("frame,expected", [
    # Indeed Apply's "This site is protected by reCAPTCHA" — not a challenge
    (_frame("https://www.google.com/recaptcha/api2/anchor?k=x&size=invisible", size=(256, 60)), False),
    (_frame("https://www.google.com/recaptcha/api2/anchor?k=x", in_badge=True), False),
    (_frame("https://www.google.com/recaptcha/api2/bframe?k=x", visible=False), False),
    (_frame("https://www.google.com/recaptcha/api2/anchor?k=x", size=(1, 1)), False),
    # real challenges
    (_frame("https://www.google.com/recaptcha/api2/bframe?k=x"), True),
    (_frame("https://geo.captcha-delivery.com/captcha/?initialCid=x"), True),
    (_frame("https://challenges.cloudflare.com/cdn-cgi/challenge-platform/x", size=(300, 65)), True),
])
def test_only_a_visible_challenge_counts_as_a_captcha(frame, expected):
    page = _make_page("https://smartapply.indeed.com/beta/x")
    src = frame.get_attribute.return_value
    page.query_selector_all.side_effect = lambda sel: [frame] if sel.split("*='")[-1].rstrip("']") in src else []
    assert GreenhouseApplier(page)._detect_captcha() is expected


def test_linkedin_job_page_recheck_retries_a_timed_out_reload():
    """Live 2026-10-07 (#59): one 30s timeout left a real submission unconfirmed."""
    from unittest.mock import MagicMock, patch
    from autoapply.apply.linkedin import LinkedInApplier
    page = MagicMock()
    page.goto.side_effect = [TimeoutError("Timeout 30000ms exceeded"), None]
    applier = LinkedInApplier(page, dry_run=True)
    with patch.object(applier, "_wait_for_confirmation", return_value=True), \
            patch("autoapply.apply.base.time.sleep"):
        assert applier.confirm_on_job_page("https://www.linkedin.com/jobs/view/1/") is True
    assert page.goto.call_count == 2

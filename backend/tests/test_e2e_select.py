"""Which part of the browser suite a stage runs: --set=canary or --set=rest, never passed on to Playwright."""

import pytest

from integration.e2e_select import split_set_argument


def test_the_set_is_taken_out_and_everything_else_passes_through_in_order():
    chosen, rest = split_set_argument(
        ["--project=webkit", "--set=canary", "-g", "x", "e2e/a.spec.ts"]
    )
    assert chosen == "canary"
    assert rest == ["--project=webkit", "-g", "x", "e2e/a.spec.ts"]


def test_no_set_means_the_whole_suite():
    assert split_set_argument(["--project=chromium"]) == ("", ["--project=chromium"])
    assert split_set_argument([]) == ("", [])


def test_rest_is_accepted_and_anything_else_is_refused():
    assert split_set_argument(["--set=rest"]) == ("rest", [])
    with pytest.raises(SystemExit, match="--set must be one of"):
        split_set_argument(["--set=everything"])

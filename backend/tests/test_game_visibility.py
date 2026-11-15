"""A schema label must not pass as a leak, but nested leaked values must fail."""

import pytest

from integration.game_visibility import assert_answer_hidden


@pytest.mark.parametrize(
    "value",
    [
        [{"state": {}, "status": "active"}],
        {"answer": None, "guesses": [], "over": False},
        {"nested": [None, True, 5, {"state": {}}]},
    ],
)
def test_schema_names_and_nonsecret_values_are_not_leaks(value):
    assert_answer_hidden(value, "state")


@pytest.mark.parametrize(
    "value",
    [
        "state",
        [{"state": {"answer": "state"}}],
        {"nested": [None, {"words": ["crane", "state"]}]},
        {"message": 'The answer is "state"'},
    ],
)
def test_direct_nested_and_embedded_secret_values_are_rejected(value):
    with pytest.raises(AssertionError, match="exposes the secret answer"):
        assert_answer_hidden(value, "state")

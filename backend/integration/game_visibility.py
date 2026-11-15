"""Assertions for secret data in a client's decoded game response."""


def assert_answer_hidden(value, answer: str) -> None:
    """Inspect values, not schema labels such as the public `state` field."""
    if isinstance(value, dict):
        for child in value.values():
            assert_answer_hidden(child, answer)
    elif isinstance(value, list):
        for child in value:
            assert_answer_hidden(child, answer)
    elif isinstance(value, str):
        assert answer not in value, "The response exposes the secret answer"

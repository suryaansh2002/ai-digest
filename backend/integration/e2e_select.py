"""Which part of the browser suite to run: the canary journeys first, then the rest, each journey exactly once."""

VALID_SETS = ("canary", "rest")


def split_set_argument(argv: list[str]) -> tuple[str, list[str]]:
    """Take `--set=canary|rest` out of the arguments meant for Playwright. Returns (set or "", the other arguments)."""
    chosen = ""
    remaining: list[str] = []
    for argument in argv:
        if argument.startswith("--set="):
            chosen = argument.split("=", 1)[1]
            if chosen not in VALID_SETS:
                raise SystemExit(
                    f"--set must be one of {', '.join(VALID_SETS)}, not {chosen!r}"
                )
        else:
            remaining.append(argument)
    return chosen, remaining

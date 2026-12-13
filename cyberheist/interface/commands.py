"""Forgiving command input: exact words, unique prefixes, and 'did you mean' for typos."""
from __future__ import annotations

import difflib
from collections.abc import Sequence


def match(word: str, choices: Sequence[str]) -> str | None:
    """The choice ``word`` names: an exact match, or the only choice it is the start of."""
    word = word.strip().lower()
    if not word:
        return None
    lowered = {c.lower(): c for c in choices}
    if word in lowered:
        return lowered[word]
    starts = [c for low, c in lowered.items() if low.startswith(word)]
    return starts[0] if len(starts) == 1 else None


def suggest(word: str, choices: Sequence[str]) -> str | None:
    """The closest choice to a mistyped ``word``, if one is close enough."""
    close = difflib.get_close_matches(word.strip().lower(), [c.lower() for c in choices], n=1, cutoff=0.6)
    return next((c for c in choices if c.lower() == close[0]), None) if close else None


def unknown(word: str, choices: Sequence[str]) -> str:
    """A warning for an unrecognised command, with a suggestion when there is one."""
    hint = suggest(word, choices)
    return (f"Unknown command '{word}'." + (f" Did you mean '{hint}'?" if hint else "")
            + f" Commands: {', '.join(choices)}.")

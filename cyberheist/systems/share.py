"""Spoiler-free share cards for daily and weekly runs, and copying them to the clipboard.

Copying uses the system's own clipboard command (clip, pbcopy, wl-copy, xclip or xsel). In the
browser version there are no commands, so the text goes to the page as a terminal clipboard
sequence (OSC 52), which the page copies. Nothing goes over the network.
"""
from __future__ import annotations

import base64
import subprocess
import sys

GAUNTLET_BAR = 10


PLAY_URL = "https://kaushik2210.github.io/CYBERHEIST/"


def play_link(query: str) -> str:
    """A link that opens the browser version straight into a run, e.g. play_link("daily=2026-12-09")."""
    return f"{PLAY_URL}?{query}"


def card(label: str, difficulty: str, score: int, cleared: int, peak: float, total: int | None = None,
         unicode: bool = True, link: str = "") -> str:
    """Lines to paste into a chat. ``total`` is the stage count for a daily; None for a gauntlet.

    ``link`` (see :func:`play_link`) adds a third line so friends can play the same run in a browser.
    """
    full, empty, dot = ("▰", "▱", "·") if unicode else ("#", "-", "-")
    if total is not None:
        bar, detail = full * cleared + empty * (total - cleared), f"{cleared}/{total} stages"
    else:
        bar = full * min(cleared, GAUNTLET_BAR) + ("+" if cleared > GAUNTLET_BAR else "")
        detail = f"depth {cleared}"
    text = (f"CYBERHEIST {label} {dot} {difficulty.upper()}\n"
            f"{bar} {detail} {dot} {score:,} pts {dot} peak {peak:.0f}%")
    return f"{text}\nPlay it: {link}" if link else text


def profile_card(alias: str, level: int, title: str, unlocked: int, total: int, streak: int,
                 best_streak: int, depth: int, unicode: bool = True) -> str:
    """A short profile summary to paste into a chat. No save data beyond these numbers."""
    dot = "·" if unicode else "-"
    return (f"CYBERHEIST hacker {alias} {dot} level {level} {title}\n"
            f"{unlocked}/{total} achievements {dot} daily streak {streak} (best {best_streak}) "
            f"{dot} deepest gauntlet {depth}\n"
            f"Play it: {PLAY_URL}")


def _commands() -> list[tuple[list[str], str]]:
    if sys.platform == "win32":
        return [(["clip"], "utf-16")]
    if sys.platform == "darwin":
        return [(["pbcopy"], "utf-8")]
    return [(["wl-copy"], "utf-8"), (["xclip", "-selection", "clipboard"], "utf-8"),
            (["xsel", "--clipboard", "--input"], "utf-8")]


def osc52(text: str) -> str:
    """The terminal sequence that asks the terminal to put ``text`` on the clipboard."""
    return "\x1b]52;c;" + base64.b64encode(text.encode("utf-8")).decode("ascii") + "\x1b\\"


def copy(text: str) -> bool | None:
    """Put ``text`` on the clipboard. Returns False if no clipboard tool worked.

    In the browser version it returns None: the page does the copy and says itself whether it worked.
    """
    if sys.platform == "emscripten":
        sys.stdout.write(osc52(text))
        sys.stdout.flush()
        return None
    for cmd, encoding in _commands():
        try:
            subprocess.run(cmd, input=text.encode(encoding), check=True, timeout=5, capture_output=True)
            return True
        except (OSError, subprocess.SubprocessError):
            continue
    return False

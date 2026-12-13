"""Spoiler-free share cards for daily and weekly runs, and copying them to the clipboard.

Copying uses the system's own clipboard command (clip, pbcopy, wl-copy, xclip or xsel).
Nothing goes over the network.
"""
from __future__ import annotations

import subprocess
import sys

GAUNTLET_BAR = 10


def card(label: str, difficulty: str, score: int, cleared: int, peak: float, total: int | None = None,
         unicode: bool = True) -> str:
    """Two lines to paste into a chat. ``total`` is the stage count for a daily; None for a gauntlet."""
    full, empty, dot = ("▰", "▱", "·") if unicode else ("#", "-", "-")
    if total is not None:
        bar, detail = full * cleared + empty * (total - cleared), f"{cleared}/{total} stages"
    else:
        bar = full * min(cleared, GAUNTLET_BAR) + ("+" if cleared > GAUNTLET_BAR else "")
        detail = f"depth {cleared}"
    return (f"CYBERHEIST {label} {dot} {difficulty.upper()}\n"
            f"{bar} {detail} {dot} {score:,} pts {dot} peak {peak:.0f}%")


def _commands() -> list[tuple[list[str], str]]:
    if sys.platform == "win32":
        return [(["clip"], "utf-16")]
    if sys.platform == "darwin":
        return [(["pbcopy"], "utf-8")]
    return [(["wl-copy"], "utf-8"), (["xclip", "-selection", "clipboard"], "utf-8"),
            (["xsel", "--clipboard", "--input"], "utf-8")]


def copy(text: str) -> bool:
    """Put ``text`` on the clipboard. Returns False if no clipboard tool worked."""
    for cmd, encoding in _commands():
        try:
            subprocess.run(cmd, input=text.encode(encoding), check=True, timeout=5, capture_output=True)
            return True
        except (OSError, subprocess.SubprocessError):
            continue
    return False

"""What's new: a few short lines per version, shown once to a returning player after an update.

Each release adds its own entry (a test checks the running version has one). Keep lines under
74 characters so they fit in a box, and name the command that opens each feature.
"""
from __future__ import annotations

NEWS: dict[str, list[str]] = {
    "0.9.3": [
        "Streak shields: every 7 days of daily streak earns one (hold up to 2).",
        "Miss a day and your next daily clear uses a shield to keep the streak.",
        "HACKER PROFILE now has a table of your training bests.",
        "New achievements: Iron Habit, Second Wind and Drill Sergeant.",
    ],
    "0.9.2": [
        "Training bests: the range keeps your fastest clear of each drill.",
        "Replay library: 'k 2' keeps run 2 for good, '2 slow' plays it slowly.",
        "After a daily: how it compares with your 28-day average.",
        "After a gauntlet run: where its score ranks among your seeds.",
        "This box: what's new, once after each update.",
    ],
    "0.9.1": [
        "Replay library: 'r' lists your recorded runs; pick one to watch it again.",
        "Shortcuts: d, d cal, g, w, w log, t, t w and r work from the main menu.",
        "'w log' shows your last eight weekly gauntlets and their twists.",
        "'d cal' has a weekly average column and a week-on-week trend.",
        "After a run, achievements it brought close to unlocking are named.",
    ],
}
MAX_LINES = 8
CHANGELOG = "https://github.com/Kaushik2210/CYBERHEIST/blob/main/CHANGELOG.md"


def code(version: str) -> int:
    """'0.9.1' -> 901, so versions compare as numbers (and fit the statistics table)."""
    parts = [int(p) for p in version.split(".")[:3] if p.isdigit()]
    parts += [0] * (3 - len(parts))
    return parts[0] * 10_000 + parts[1] * 100 + parts[2]


def since(seen: int, current: str) -> list[str]:
    """Lines for every version after ``seen`` up to ``current``, newest first.

    ``seen`` 0 means a save from before this note existed: show only the current version's.
    """
    now = code(current)
    low = now - 1 if seen == 0 else seen
    lines: list[str] = []
    for version in sorted(NEWS, key=code, reverse=True):
        if low < code(version) <= now:
            lines += NEWS[version]
    return lines[:MAX_LINES]

"""`cyberheist --new-mission`: ask a few questions and write a starter mission file.

The file is plain TOML with comments, ready to edit. It is checked and playtested with
the autopilot straight away, so a starter mission always loads and can be beaten.
"""
from __future__ import annotations

import re
from importlib.resources.abc import Traversable
from pathlib import Path
from typing import Any
from collections.abc import Callable

from cyberheist.missions import loader

STAGE_TYPES = ("shell", "network", "firewall", "cipher", "password", "audit", "logic", "circuit", "escape")
FEELS = ("easy", "normal", "hard")
# Rough ticks a careful player needs per stage, used to size the tick budget.
TICKS = {"shell": 6, "network": 22, "firewall": 14, "cipher": 6, "password": 14, "audit": 6, "logic": 5,
         "circuit": 8, "escape": 8}
BUDGET = {"easy": (2.0, 5.0), "normal": (1.6, 4.0), "hard": (1.3, 3.0)}     # grace, max as multiples of par
PARAMS: dict[str, dict[str, dict[str, Any]]] = {
    "shell": {"easy": {}, "normal": {}, "hard": {}},
    "network": {"easy": {"hidden": 1}, "normal": {"hidden": 1}, "hard": {"hidden": 2, "locks": 2}},
    "firewall": {"easy": {"pool": 6, "length": 4}, "normal": {"pool": 6, "length": 4},
                 "hard": {"pool": 7, "length": 4}},
    "cipher": {"easy": {"kind": "caesar"}, "normal": {"kind": "vigenere"}, "hard": {"kind": "layered"}},
    "password": {"easy": {"digits": 2}, "normal": {"digits": 2}, "hard": {"digits": 3}},
    "escape": {"easy": {"rounds": 3}, "normal": {"rounds": 4}, "hard": {"rounds": 5}},
    "audit": {"easy": {"lines": 8, "rules": 2}, "normal": {"lines": 12, "rules": 3},
              "hard": {"lines": 16, "rules": 4}},
    "logic": {"easy": {"size": 3}, "normal": {"size": 4}, "hard": {"size": 5}},
    "circuit": {"easy": {"size": 5, "pairs": 2}, "normal": {"size": 6, "pairs": 3}, "hard": {"size": 7, "pairs": 4}},
}
LABELS = {"shell": "Orientation", "network": "Map the grid", "firewall": "Perimeter lock",
          "cipher": "Intercept", "password": "Admin login", "audit": "Log audit", "logic": "Relay lock",
          "circuit": "Patch circuit",
          "escape": "Way out"}


def _value(v: Any) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return str(v)
    if isinstance(v, str):
        return '"' + v.replace("\\", "\\\\").replace('"', '\\"') + '"'
    if isinstance(v, list):
        return "[" + ", ".join(_value(x) for x in v) + "]"
    if isinstance(v, dict):
        return "{ " + ", ".join(f"{k} = {_value(x)}" for k, x in v.items()) + " }"
    raise TypeError(f"can't write {v!r} as TOML")


def mission_toml(mid: int, title: str, stages: list[str], feel: str) -> str:
    """A complete, commented mission file."""
    par = sum(TICKS[s] for s in stages)
    grace_mult, max_mult = BUDGET[feel]
    grace, most = round(par * grace_mult), max(60, round(par * max_mult))
    scale = {"easy": 1.0, "normal": 1.3, "hard": 1.7}[feel]
    lines = [
        f"# Mission {mid}: written by `cyberheist --new-mission`. Edit anything, then run",
        "# `cyberheist --check-missions` and `cyberheist --play-mission <this file>`.",
        "# Full format: https://github.com/Kaushik2210/CYBERHEIST/blob/main/docs/mission-format.md",
        "",
        f"id = {mid}",
        f"title = {_value(title)}",
        'tier = "Operative"',
        'intro = "One or two lines of story shown above the briefing."',
        'briefing = "What the player has to do, in a sentence or two."',
        f"primary = {_value([LABELS[s] for s in stages])}",
        'completion = "Shown after a clear."',
        "",
        f"par_ticks = {par}        # finishing under this pays a speed bonus",
        f"grace_ticks = {grace}      # after this, every tick adds detection",
        f"max_ticks = {most}        # the mission fails here",
        f"reward_xp = {round(150 * len(stages) * scale)}",
        f"reward_credits = {round(250 * len(stages) * scale)}",
    ]
    for s in stages:
        lines += ["", "[[stages]]", f'type = "{s}"', f"label = {_value(LABELS[s])}"]
        if PARAMS[s][feel]:
            lines.append(f"params = {_value(PARAMS[s][feel])}")
    lines += ["", "[[optional]]", 'id = "quick"', f'text = "Finish in {par} ticks or fewer"', 'kind = "max_ticks"',
              f"value = {par}", "xp = 100", "credits = 150",
              "", "[[optional]]", 'id = "clean"', 'text = "No wrong guesses"', 'kind = "no_wrong"', "value = 0",
              "xp = 100", "credits = 150"]
    return "\n".join(lines) + "\n"


def next_id(dirs: list[Path | Traversable]) -> int:
    """One more than the highest id among the valid missions in ``dirs``."""
    ids = [m.mid for m in loader.load_dirs(*dirs).missions]
    return max(ids, default=0) + 1


def _slug(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:40] or "mission"


def wizard(ask: Callable[[str], str], folder: Path, other_dirs: list[Path | Traversable],
           say: Callable[[str], None] | None = None) -> tuple[Path, list[str]]:
    """Ask for a title, stages and feel; write the file into ``folder``; check and playtest it.

    Returns the file's path and the report lines (also passed to ``say`` as they happen).
    """
    lines: list[str] = []

    def tell(text: str) -> None:
        lines.append(text)
        if say:
            say(text)

    title = ""
    while not title:
        title = ask("Mission title: ").strip()[:60]
    while True:
        raw = ask(f"Challenges in order ({', '.join(STAGE_TYPES)}), e.g. 'network firewall escape': ")
        stages = [s for s in re.split(r"[\s,]+", raw.lower()) if s] or ["shell", "firewall", "escape"]
        unknown = [s for s in stages if s not in STAGE_TYPES]
        if not unknown:
            break
        tell(f"Unknown challenge: {', '.join(unknown)}. Choose from {', '.join(STAGE_TYPES)}.")
    while True:
        feel = ask("How hard (easy, normal, hard)? ").strip().lower() or "normal"
        if feel in FEELS:
            break
        tell("Pick easy, normal or hard.")
    folder.mkdir(parents=True, exist_ok=True)
    mid = next_id([*other_dirs, folder])
    out = folder / f"{mid:02d}-{_slug(title)}.toml"
    n = 2
    while out.exists():
        out = folder / f"{mid:02d}-{_slug(title)}-{n}.toml"
        n += 1
    out.write_text(mission_toml(mid, title, stages, feel), encoding="utf-8")
    tell(f"Wrote {out}")
    m = loader.load_file(out)
    cells = "  ".join(f"{d} {w}/{t}" for d, (w, t) in loader.playtest(m, range(3)).items())
    tell(f"  {m.mid:02d} {m.title}: {len(m.stages)} stage(s), autopilot {cells}")
    tell("Next: edit the story text, then try it with `cyberheist --play-mission " + str(out) + "`.")
    return out, lines

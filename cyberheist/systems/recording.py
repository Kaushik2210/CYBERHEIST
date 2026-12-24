"""Recorded runs: what's needed to replay a run exactly, and the replay itself.

A run's puzzles come from its seed, so a recording only needs the seed, the settings,
the starting items and the answers the player typed. Replaying feeds those answers back
in, so the run plays out on screen exactly as it happened. The last 20 are kept.
"""
from __future__ import annotations

import dataclasses
import datetime as dt
import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

from cyberheist import __version__
from cyberheist.core.rng import GameRNG
from cyberheist.core.state import load_config
from cyberheist.interface.menus import Menu
from cyberheist.interface.theme import Theme
from cyberheist.interface.ui import UI
from cyberheist.systems.inventory import Inventory

KEEP = 20                   # newest recordings kept; kept runs ("k" in the library) don't count
KEPT = ".kept.json"         # file ending of a run the player chose to keep
FORMAT = "cyberheist-replay"


class RecordingIO:
    """Passes everything through to the real IO and notes every answer typed."""

    def __init__(self, io: Any) -> None:
        self.io = io
        self.inputs: list[str] = []

    def read(self, prompt: str, auto: Callable[[], str] | None = None) -> str:
        answer = self.io.read(prompt, auto)
        self.inputs.append(answer)
        return answer

    def __getattr__(self, name: str) -> Any:
        return getattr(self.io, name)


class ReplayIO:
    """Answers each prompt with the next recorded input, typed out at ``speed`` seconds a letter."""

    def __init__(self, io: Any, inputs: list[str], speed: float = 0.0) -> None:
        self.io, self.inputs, self.speed = io, list(inputs), speed

    def read(self, prompt: str, auto: Callable[[], str] | None = None) -> str:
        answer = self.inputs.pop(0) if self.inputs else ""
        self.io.write(prompt, end="")
        if self.speed:
            for ch in answer:
                self.io.write(ch, end="")
                self.io.sleep(self.speed)
            self.io.write("")
        else:
            self.io.write(answer)
        return answer

    def clear(self) -> None:
        self.io.write("   (the screen cleared here)")

    def __getattr__(self, name: str) -> Any:
        return getattr(self.io, name)


def save(folder: Path, data: dict[str, Any], stamp: str | None = None) -> Path:
    """Write one recording and keep only the newest ``KEEP``, plus any the player kept."""
    folder.mkdir(parents=True, exist_ok=True)
    stamp = stamp or dt.datetime.now().strftime("%Y-%m-%d-%H%M%S-%f")
    path = folder / f"run-{stamp}.json"
    path.write_text(json.dumps({"format": FORMAT, "game": __version__, **data}, indent=1), encoding="utf-8")
    for old in [p for p in list_runs(folder) if not is_kept(p)][:-KEEP]:
        old.unlink(missing_ok=True)
    return path


def list_runs(folder: Path) -> list[Path]:
    """Recordings in ``folder``, oldest first."""
    return sorted(folder.glob("run-*.json")) if folder.is_dir() else []


def is_kept(path: Path) -> bool:
    """Whether the player chose to keep this run, so it's never deleted to make room."""
    return path.name.endswith(KEPT)


def set_kept(path: Path, keep: bool) -> Path:
    """Keep a run (or stop keeping it). Returns its new path."""
    if is_kept(path) == keep:
        return path
    stem = path.name[:-len(KEPT)] if is_kept(path) else path.name[:-len(".json")]
    return path.rename(path.with_name(stem + (KEPT if keep else ".json")))


def library(folder: Path, newest: int) -> list[Path]:
    """Every kept run plus the ``newest`` others, newest first."""
    runs = list_runs(folder)
    others = [p for p in runs if not is_kept(p)][-newest:] if newest else []
    return sorted([p for p in runs if is_kept(p)] + others, key=lambda p: p.name, reverse=True)


def describe(path: Path) -> tuple[str, str, str]:
    """(when, what, result) for the replay list. A file that can't be read says so instead."""
    m = re.match(r"run-(\d{4}-\d{2}-\d{2})-(\d{2})(\d{2})", path.name)
    when = f"{m.group(1)} {m.group(2)}:{m.group(3)}" if m else path.name
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        kind, summary = data["kind"], data.get("summary") or {}
        level = str(data.get("difficulty", "")).upper()
        if kind == "daily":
            what = f"Daily {data.get('day', '?')} {level}"
        elif kind in ("gauntlet", "weekly"):
            what = f"{kind.title()} seed {data['seed']} {level}"
        else:
            mission = data.get("mission") or {}
            what = f"Mission {int(mission.get('mid', 0)):02d} {mission.get('title', '')}".strip()
        if kind in ("gauntlet", "weekly"):
            result = f"depth {summary.get('depth', '?')}, {int(summary.get('score', 0)):,} pts"
        else:
            result = ("cleared" if summary.get("success") else "failed") + (
                f", {int(data['score']):,} pts" if isinstance(data.get("score"), (int, float)) else "")
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return when, "(damaged file)", "-"
    return when, what if len(what) <= 34 else what[:31] + "...", result


def _same_daily(data: dict[str, Any]) -> bool:
    """Whether a recorded daily has the same puzzles as this game's dailies.

    Newer recordings say which daily puzzle version they used; older ones only say the game version.
    """
    from cyberheist.systems.daily import DAILY_VERSION
    if "daily_version" in data:
        return data["daily_version"] == DAILY_VERSION
    return data.get("game") == __version__


def is_ghost(data: Any) -> bool:
    """Whether ``data`` is a finished daily recording with the stage times a ghost needs."""
    return (isinstance(data, dict) and data.get("format") == FORMAT and data.get("kind") == "daily"
            and isinstance(data.get("day"), str) and isinstance(data.get("difficulty"), str)
            and isinstance(data.get("splits"), list) and isinstance(data.get("score"), int)
            and all(isinstance(t, (int, float)) for t in data["splits"]) and _same_daily(data))


def load_ghost(path: Path) -> tuple[dict[str, Any] | None, str]:
    """Read someone's recorded daily to race. Returns (recording, "") or (None, why it can't be used)."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return None, f"{Path(path).name} can't be read ({exc.__class__.__name__})."
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        return None, f"{Path(path).name} isn't a CYBERHEIST recording."
    if data.get("kind") != "daily":
        return None, f"{Path(path).name} is a {data.get('kind', 'unknown')} run. Only daily runs can be raced."
    if not isinstance(data.get("splits"), list) or not isinstance(data.get("score"), int):
        return None, f"{Path(path).name} was recorded by an older version without stage times, so it can't be raced."
    if not _same_daily(data):
        return None, f"{Path(path).name} was recorded with different daily puzzles (game {data.get('game')})."
    if not is_ghost(data):
        return None, f"{Path(path).name} is damaged."
    return data, ""


def best_daily(folder: Path, day: str, difficulty: str) -> dict[str, Any] | None:
    """The highest-scoring recorded daily for ``day`` and ``difficulty``, for the ghost. None if there's none."""
    best = None
    for path in list_runs(folder):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if (is_ghost(data) and data["day"] == day and data["difficulty"] == difficulty
                and (best is None or data["score"] > best["score"])):
            best = data
    return best


def _stage_break(ui: UI) -> None:
    """The same prompts as the game's stage break, so recorded answers stay in step."""
    if ui.prompt("stage clear: ENTER to continue, P to pause", lambda: "").lower() == "p":
        Menu("PAUSED", [("resume", "Resume mission"), ("abort", "Abort mission (counts as failed)")],
             allow_back=False).choose(ui)


def replay(path: Path, io: Any, speed: float = 0.0) -> dict[str, Any]:
    """Play a recording back on ``io``. Returns the run's summary. Raises ValueError for a bad file."""
    from cyberheist.missions.mission_runner import Mission, run_mission
    from cyberheist.systems import daily, gauntlet
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"not a readable recording ({exc.__class__.__name__})") from exc
    if not isinstance(data, dict) or data.get("format") != FORMAT or data.get("kind") not in (
            "mission", "daily", "gauntlet", "weekly"):
        raise ValueError("not a CYBERHEIST recording")
    cfg = load_config()
    ui = UI(ReplayIO(io, data["inputs"], speed), Theme(data.get("theme", "green")), typewriter=False,
            animations=False)
    ui.box("REPLAY", [f"A recorded {data['kind']} run from game version {data['game']}.",
                      "Same seed, same answers." + ("" if data["game"] == __version__ else
                                                    " Recorded on another version: puzzles may differ.")],
           role="info")
    inventory = Inventory(cfg["items"], cfg["max_equipped"], data.get("inventory") or None)
    tips = data.get("tips", [])
    if data["kind"] in ("gauntlet", "weekly"):
        run = gauntlet.run_gauntlet(ui, data["seed"], cfg, data["difficulty"],
                                    inventory if data.get("inventory") is not None else None,
                                    debrief=data.get("debrief", True), tips=tips,
                                    modifier=data.get("modifier"))
        return {"depth": run.depth, "score": run.score, "cashed_out": run.cashed_out}
    mission = (daily.build_daily(dt.date.fromisoformat(data["day"])) if data["kind"] == "daily"
               else Mission(**data["mission"]))
    r = run_mission(ui, GameRNG(data["seed"]), cfg, mission, data["difficulty"], inventory, None,
                    lambda ctx, n: _stage_break(ui), debrief=data.get("debrief", True), tips=tips)
    return mission_summary(r)


def mission_summary(r: Any) -> dict[str, Any]:
    """What must match between a run and its replay."""
    return {"success": r.success, "ticks": round(r.ticks, 3), "peak": round(r.peak, 3), "wrong": r.wrong}


def mission_data(mission: Any) -> dict[str, Any]:
    """A Mission as plain data for the recording."""
    return dataclasses.asdict(mission)


def doctor(save_path: Path) -> tuple[list[str], bool]:
    """Checks that usually explain a problem, as report lines. Changes nothing."""
    import os
    import platform
    import shutil
    import sqlite3
    import sys

    from cyberheist.database.database import LATEST_VERSION
    from cyberheist.interface.theme import supports_unicode
    from cyberheist.missions.loader import BUNDLED_DIR, USER_DIR, load_dirs
    lines = [f"cyberheist {__version__} on {platform.system()} {platform.release()}"]
    ok = True

    def report(status: str, name: str, detail: str) -> None:
        nonlocal ok
        ok = ok and status != "PROBLEM"
        lines.append(f"  {status:<8} {name:<14} {detail}")

    v = sys.version_info
    report("OK" if v >= (3, 11) else "PROBLEM", "Python", f"{v.major}.{v.minor}.{v.micro}")
    size = shutil.get_terminal_size((80, 24))
    report("OK" if size.columns >= 80 and size.lines >= 24 else "WARN", "Terminal size",
           f"{size.columns}x{size.lines} (80x24 or larger recommended)")
    report("OK" if supports_unicode(sys.stdout) else "WARN", "Unicode",
           "box drawing works" if supports_unicode(sys.stdout) else "falls back to ASCII frames")
    colour = "off (NO_COLOR is set)" if "NO_COLOR" in os.environ else (
        "on" if sys.stdout.isatty() else "on, but output isn't a terminal")
    report("OK", "Colour", colour)
    folder = save_path.parent
    probe = folder if folder.exists() else next((p for p in folder.parents if p.exists()), folder)
    report("OK" if os.access(probe, os.W_OK) else "PROBLEM", "Save folder",
           f"{folder}" + ("" if folder.exists() else " (will be created)"))
    if save_path.exists():
        try:
            conn = sqlite3.connect(f"{save_path.resolve().as_uri()}?mode=ro", uri=True)
            try:
                check = conn.execute("PRAGMA integrity_check").fetchone()[0]
                version = conn.execute("SELECT version FROM schema_version").fetchone()[0]
            finally:
                conn.close()
            if check != "ok":
                report("PROBLEM", "Save file", f"integrity check failed: {check}")
            else:
                report("OK", "Save file", f"healthy, format v{version}"
                       + (" (upgrades on next start)" if version < LATEST_VERSION else ""))
        except sqlite3.DatabaseError as exc:
            report("PROBLEM", "Save file", f"can't be read ({exc}). The game will move it aside and start fresh.")
    else:
        report("OK", "Save file", "none yet (a new one is made on first start)")
    res = load_dirs(BUNDLED_DIR, USER_DIR)
    report("OK" if not res.problems else "WARN", "Mission files",
           f"{len(res.missions)} loaded" + (f", {len(res.problems)} problem(s): run --check-missions"
                                            if res.problems else ""))
    return lines, ok

"""--ghost: race a friend's recorded daily."""
from __future__ import annotations

import datetime as dt
import json

from cyberheist.core.game import Game
from cyberheist.interface.ui import ScriptedIO
from cyberheist.main import parse_args
from cyberheist.systems import recording

DAY = dt.date(2026, 12, 23)


def friends_run(tmp_path):
    """Player A plays today's daily; return their recording."""
    io = ScriptedIO(["Ann_01", "3", "d", "8"], autopilot=True)
    Game(io, tmp_path / "a" / "save.db", seed=3, missions=[], today=lambda: DAY).run()
    return recording.list_runs(tmp_path / "a" / "replays")[-1]


def race(tmp_path, ghost, today=DAY, inputs=("Bob_01", "8")):
    io = ScriptedIO(list(inputs), autopilot=True)
    Game(io, tmp_path / "b" / "save.db", seed=9, missions=[], today=lambda: today, ghost=ghost).run()
    return " ".join(io.text().replace("\n    ", " ").split(" "))   # undo the 80-column wrapping


def test_racing_a_friends_daily_opens_it_and_compares_every_stage(tmp_path):
    run = friends_run(tmp_path)
    data = json.loads(run.read_text(encoding="utf-8"))
    assert data["daily_version"] and len(data["splits"]) == 6
    out = race(tmp_path, run)
    assert f"Ghost loaded from {run.name}" in out and "Racing the ghost" in out
    assert out.count("Ghost: the ghost finished stage") == 5


def test_a_past_days_ghost_opens_that_day_as_practice(tmp_path):
    run = friends_run(tmp_path)
    out = race(tmp_path, run, today=DAY + dt.timedelta(days=3))
    assert "PRACTICE: the daily from 2026-12-23" in out and "Racing the ghost" in out


def test_unusable_ghost_files_explain_themselves(tmp_path):
    run = friends_run(tmp_path)
    data = json.loads(run.read_text(encoding="utf-8"))
    cases = {
        "gauntlet": ({**data, "kind": "gauntlet"}, "Only daily runs can be raced"),
        "old": ({k: v for k, v in data.items() if k not in ("splits",)}, "without stage times"),
        "puzzles": ({**data, "daily_version": -1}, "different daily puzzles"),
        "hard": ({**data, "difficulty": "hard"}, "Change the difficulty in SETTINGS"),
        "future": ({**data, "day": "2099-01-01"}, "hasn't happened yet"),
    }
    for name, (bad, message) in cases.items():
        path = tmp_path / f"{name}.json"
        path.write_text(json.dumps(bad), encoding="utf-8")
        out = race(tmp_path, path)
        assert message in out and "Racing the ghost" not in out, name
    junk = tmp_path / "junk.json"
    junk.write_text("{nope", encoding="utf-8")
    assert "can't be read" in race(tmp_path, junk)
    other = tmp_path / "other.json"
    other.write_text('{"hello": 1}', encoding="utf-8")
    assert "isn't a CYBERHEIST recording" in race(tmp_path, other)


def test_parse_args_takes_a_ghost():
    assert parse_args(["--ghost", "run.json"]).ghost == "run.json"

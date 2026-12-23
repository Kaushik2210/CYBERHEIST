"""--start runs a database command right after boot; --screen-reader is session-only."""
from __future__ import annotations

from cyberheist.core.game import Game
from cyberheist.interface.ui import ScriptedIO
from cyberheist.main import parse_args


def start(tmp_path, command, inputs, **kw):
    io = ScriptedIO(inputs, autopilot=True)
    g = Game(io, tmp_path / "save.db", seed=7, missions=[], start=command, **kw)
    g.run()
    return g, io.text()


def test_start_opens_a_gauntlet_seed_after_registration(tmp_path):
    # alias, enter the gauntlet (y), then the autopilot plays; cash out at the first perk break
    g, out = start(tmp_path, "g 46", ["Neo_01", "y", "x", "", "8"])
    assert "Identity Neo_01 registered" in out
    assert "DEPTH 1: Barrier" in out and "practice" in out.lower()
    assert out.index("registered") < out.index("DEPTH 1")


def test_start_with_a_bad_command_explains_in_the_database(tmp_path):
    g, out = start(tmp_path, "g notaseed", ["Neo_01", "b", "8"])
    assert "Seeds are whole numbers" in out
    assert "mission #, d = daily" in out          # falls back to the database prompt


def test_screen_reader_flag_is_plain_for_this_session_only(tmp_path):
    g, out = start(tmp_path, "", ["Neo_01", "8"], screen_reader=True)
    assert g.ui.plain and "╔" not in out
    assert g.settings.get("screen_reader") is False    # nothing written to the saved settings


def test_parse_args_accepts_the_new_flags():
    a = parse_args(["--start", "g 46", "--screen-reader"])
    assert a.start == "g 46" and a.screen_reader

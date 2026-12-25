"""Context after a run: the gauntlet rank line and when the next daily unlocks."""
import datetime as dt
import re

from cyberheist.core.game import Game, next_daily
from cyberheist.interface.ui import ScriptedIO
from cyberheist.systems import gauntlet
from tests.test_replay_library import Diver


def text(io):
    return re.sub(r"\x1b\[[0-9;]*m", "", io.text())


def test_next_daily_counts_down_to_midnight():
    assert next_daily(dt.datetime(2026, 12, 24, 18, 47, 30)) == "The next daily unlocks at midnight, in 5h 13m."
    assert next_daily(dt.datetime(2026, 12, 24, 23, 59, 59)) == "The next daily unlocks at midnight, in 0h 01m."
    assert next_daily(dt.datetime(2026, 12, 24, 0, 0)) == "The next daily unlocks at midnight, in 24h 00m."


def test_rank_of_counts_stored_bests(tmp_path):
    g = Game(ScriptedIO([]), tmp_path / "save.db", seed=1, missions=[])
    g.load()
    key = f"{gauntlet.GAUNTLET_KEY}-normal"
    for seed, best in [(1, 900), (2, 500), (3, 700)]:
        g.save.record_score(key, seed, best, 50, 20, "2026-12-24", depth=4)
    assert g.save.rank_of(key, 800) == (2, 3)
    assert g.save.rank_of(key, 900) == (1, 3)      # a tie isn't beaten
    assert g.save.rank_of("nothing", 5) == (1, 0)


def test_a_gauntlet_run_says_where_it_ranks(tmp_path):
    g = Game(ScriptedIO(["Neo_01", "8"]), tmp_path / "save.db", seed=3, missions=[])
    g.run()
    g = Game(ScriptedIO([]), tmp_path / "save.db", seed=3, missions=[])
    g.load()
    for seed in (101, 102):
        g.save.record_score(f"{gauntlet.GAUNTLET_KEY}-normal", seed, 10**9, 50, 20, "2026-12-24", depth=40)
    g.persist()
    g.save.close()
    io = Diver(["g", "8"], autopilot=True)
    Game(io, tmp_path / "save.db", seed=3, missions=[]).run()
    assert "That score ranks #3 of your 3 gauntlet seeds on NORMAL." in text(io)


def test_a_first_gauntlet_run_has_no_rank_line(tmp_path):
    io = Diver(["Neo_01", "g", "8"], autopilot=True)
    Game(io, tmp_path / "save.db", seed=3, missions=[]).run()
    assert "ranks #" not in text(io)


def test_a_daily_says_when_the_next_one_unlocks(tmp_path):
    io = ScriptedIO(["Neo_01", "d", "8"], autopilot=True)
    g = Game(io, tmp_path / "save.db", seed=3, missions=[])
    g.today = lambda: dt.date(2026, 12, 24)
    g.now = lambda: dt.datetime(2026, 12, 24, 21, 30)
    g.run()
    assert "The next daily unlocks at midnight, in 2h 30m." in text(io)

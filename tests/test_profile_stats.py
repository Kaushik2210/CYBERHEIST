"""The profile's statistics: an honest daily streak, shields, and training bests."""
import datetime as dt
import re

from cyberheist.core.game import Game
from cyberheist.interface.ui import ScriptedIO
from cyberheist.systems.statistics import Statistics

DAY0 = dt.date(2026, 12, 1)


def day(n):
    return DAY0 + dt.timedelta(days=n)


def test_a_broken_daily_streak_shows_as_zero():
    s = Statistics()
    for n in range(3):
        s.record_daily_clear(day(n))
    rows = dict(s.dashboard_rows(day(2)))
    assert rows["Daily streak / best"] == "3 / 3"
    assert dict(s.dashboard_rows(day(5)))["Daily streak / best"] == "0 / 3"   # missed two days, no shields
    assert rows["Streak shields held"] == "0 of 2"


def test_a_shield_keeps_the_streak_showing():
    s = Statistics()
    for n in range(7):
        s.record_daily_clear(day(n))
    assert dict(s.dashboard_rows(day(8)))["Daily streak / best"] == "7 / 7"   # one missed day, one shield
    assert dict(s.dashboard_rows(day(8)))["Streak shields held"] == "1 of 2"


def test_training_rows_list_only_challenges_with_a_best():
    s = Statistics()
    assert s.training_rows() == []
    s.record_training("cipher", "normal", 12.4)
    s.record_training("cipher", "hard", 20)
    s.record_training("logic", "easy", 7)
    assert s.training_rows() == [("Cipher", "-", "12", "20"), ("Logic lock", "7", "-", "-")]


def text(io):
    return re.sub(r"\x1b\[[0-9;]*m", "", io.text())


def test_the_profile_shows_training_bests(tmp_path):
    Game(ScriptedIO(["Neo_01", "8"]), tmp_path / "save.db", seed=1, missions=[]).run()
    g = Game(ScriptedIO([]), tmp_path / "save.db", seed=1, missions=[])
    g.load()
    g.stats.record_training("firewall", "normal", 9)
    g.persist()
    g.save.close()
    io = ScriptedIO(["5", "b", "8"])
    Game(io, tmp_path / "save.db", seed=1, missions=[]).run()
    out = text(io)
    assert "TRAINING BESTS (fewest ticks to clear)" in out
    assert re.search(r"Firewall\s+\|?\s*-\s+\|?\s*9\s+\|?\s*-", out), out[-1500:]
    assert "Streak shields held" in out


def test_no_training_table_before_any_drill(tmp_path):
    io = ScriptedIO(["Neo_01", "5", "b", "8"])
    Game(io, tmp_path / "save.db", seed=1, missions=[]).run()
    assert "TRAINING BESTS" not in text(io)

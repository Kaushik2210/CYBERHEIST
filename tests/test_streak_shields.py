"""Streak shields: earned every seven days of daily streak, each covers one missed day."""
import datetime as dt
import re

from cyberheist.core.game import Game
from cyberheist.interface.ui import ScriptedIO
from cyberheist.systems.statistics import SHIELD_MAX, Statistics

DAY0 = dt.date(2026, 12, 1)


def day(n):
    return DAY0 + dt.timedelta(days=n)


def clear_days(s, days):
    return [s.record_daily_clear(day(n)) for n in days]


def test_a_shield_every_seven_days_up_to_the_cap():
    s = Statistics()
    results = clear_days(s, range(21))
    assert [n for n, (_, earned) in enumerate(results, 1) if earned] == [7, 14]   # the third would pass the cap
    assert s["streak_shields"] == SHIELD_MAX and s["daily_streak"] == 21


def test_shields_cover_missed_days_and_keep_the_streak():
    s = Statistics()
    clear_days(s, range(7))                      # 7 days: one shield
    assert s.daily_streak_on(day(8)) == 7        # missed day 7, but a shield can cover it
    assert s.shields_needed(day(8)) == 1
    assert s.record_daily_clear(day(8)) == (1, False)
    assert s["daily_streak"] == 8 and s["streak_shields"] == 0 and s["best_daily_streak"] == 8


def test_too_many_missed_days_still_break_the_streak():
    s = Statistics()
    clear_days(s, range(7))
    assert s.daily_streak_on(day(9)) == 0        # two missed days, one shield
    assert s.record_daily_clear(day(9)) == (0, False)
    assert s["daily_streak"] == 1 and s["streak_shields"] == 1     # an unused shield is kept


def test_no_shields_means_the_old_rules():
    s = Statistics()
    assert s.daily_streak_on(day(0)) == 0 and s.shields_needed(day(0)) == 0
    clear_days(s, [0, 1])
    assert s.daily_streak_on(day(2)) == 2 and s.daily_streak_on(day(3)) == 0
    assert s.record_daily_clear(day(1)) == (0, False)               # the same day twice counts once


def text(io):
    return re.sub(r"\x1b\[[0-9;]*m", "", io.text())


def test_login_says_a_shield_will_cover_the_gap(tmp_path):
    Game(ScriptedIO(["Neo_01", "8"]), tmp_path / "save.db", seed=1, missions=[]).run()
    g = Game(ScriptedIO([]), tmp_path / "save.db", seed=1, missions=[])
    g.load()
    clear_days(g.stats, range(7))
    g.persist()
    g.save.close()
    io = ScriptedIO(["8"])
    g = Game(io, tmp_path / "save.db", seed=1, missions=[])
    g.today = lambda: day(8)
    g.run()
    out = text(io)
    assert "to keep your 7-day streak." in out.replace("\n    ", " ")
    assert "One streak shield will cover the day you missed." in out


def test_a_daily_clear_reports_the_shield_it_used(tmp_path):
    Game(ScriptedIO(["Neo_01", "8"]), tmp_path / "save.db", seed=3, missions=[]).run()
    g = Game(ScriptedIO([]), tmp_path / "save.db", seed=3, missions=[])
    g.load()
    clear_days(g.stats, range(7))
    g.persist()
    g.save.close()
    io = ScriptedIO(["d", "8"], autopilot=True)
    g = Game(io, tmp_path / "save.db", seed=3, missions=[])
    g.today = lambda: day(8)
    g.run()
    out = text(io)
    assert "Daily streak: 8 days." in out          # the autopilot clears this daily
    assert "One streak shield covered the day you missed. Shields left: 0." in out

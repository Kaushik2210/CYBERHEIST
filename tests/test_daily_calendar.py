"""d cal: the last four weeks of dailies, with cleared, never-cleared and missed days."""
import datetime as dt
import re

from cyberheist.core.game import Game
from cyberheist.interface.ui import ScriptedIO
from cyberheist.systems.daily import DAILY_KEY, daily_seed

TODAY = dt.date(2026, 12, 24)      # a Thursday


def run(tmp_path, scores=(), plain=False):
    io = ScriptedIO(["Neo_01", "3", "d cal", "", "b", "8"])
    g = Game(io, tmp_path / "save.db", seed=1, missions=[])
    g.today = lambda: TODAY
    g.load()
    if plain:
        g.settings.set("screen_reader", True)
    for day, best, cleared in scores:
        g.save.record_score(f"{DAILY_KEY}-normal", daily_seed(day), best, 50, 20, day.isoformat())
        if cleared is not None:
            g.save.note_cleared(f"{DAILY_KEY}-normal", daily_seed(day), cleared)
    g.persist()
    g.run()
    return re.sub(r"\x1b\[[0-9;]*m", "", io.text())


def test_calendar_marks_each_day(tmp_path):
    out = run(tmp_path, [(TODAY - dt.timedelta(days=1), 658, True),       # Wednesday: cleared
                         (TODAY - dt.timedelta(days=2), 1234, False),     # Tuesday: never cleared
                         (TODAY - dt.timedelta(days=8), 400, None)])      # an older save: unknown
    week = next(line for line in out.splitlines() if line.startswith("21 Dec"))
    cells = week.split()[2:]
    assert cells[:4] == ["-", "1,234x", "658", "-"]          # Mon missed, Tue failed, Wed cleared, today
    assert "400" in next(line for line in out.splitlines() if line.startswith("14 Dec"))
    assert "Replay a missed day as practice, e.g. 'd 2026-12-21'." in out
    assert max(len(line) for line in out.splitlines() if "DAILY CALENDAR" in line or "Dec" in line) <= 80


def test_once_cleared_stays_cleared(tmp_path):
    day = TODAY - dt.timedelta(days=1)
    out = run(tmp_path, [(day, 700, True)])
    io = ScriptedIO([])
    g = Game(io, tmp_path / "save.db", seed=1, missions=[])
    g.load()
    g.save.note_cleared(f"{DAILY_KEY}-normal", daily_seed(day), False)
    assert g.save.get_score(f"{DAILY_KEY}-normal", daily_seed(day))["cleared"] == 1
    g.save.close()
    assert "700x" not in out


def test_calendar_in_screen_reader_mode(tmp_path):
    out = run(tmp_path, [(TODAY - dt.timedelta(days=1), 658, True)], plain=True)
    assert "WEEK OF: 21 Dec, MON: -, TUE: -, WED: 658, THU: -" in out


def test_each_week_has_an_average_and_a_trend(tmp_path):
    out = run(tmp_path, [(TODAY - dt.timedelta(days=1), 600, True), (TODAY - dt.timedelta(days=2), 800, True),
                         (TODAY - dt.timedelta(days=8), 500, True)])
    week = next(line for line in out.splitlines() if line.startswith("21 Dec"))
    assert week.split()[-1] == "700" and "AVG" in out
    assert "Played 3 of the last 25 days." in out
    assert "This week's average is up 200 on last week (500 to 700)." in out.replace("\n    ", " ")


def test_trend_wording():
    from cyberheist.core.game import _trend
    assert _trend(None, None) == "Nothing played this week yet."
    assert _trend(None, 640) == "This week's average: 640."
    assert _trend(700, 700) == "This week's average matches last week's: 700."
    assert _trend(1500, 1200) == "This week's average is down 300 on last week (1,500 to 1,200)."


def test_daily_form_compares_with_recent_days(tmp_path):
    g = Game(ScriptedIO([]), tmp_path / "save.db", seed=1, missions=[])
    g.load()
    key = f"{DAILY_KEY}-normal"
    for back, best in [(1, 500), (2, 700), (10, 600), (40, 9999)]:        # 40 days back is too old
        day = TODAY - dt.timedelta(days=back)
        g.save.record_score(key, daily_seed(day), best, 50, 20, day.isoformat())
    assert g._daily_form(key, TODAY, 720) == "That's 120 above your 28-day average of 600 (3 dailies played)."
    assert g._daily_form(key, TODAY, 600).startswith("That's right on your 28-day average")
    assert len("[i] " + g._daily_form(key, TODAY, 123456)) <= 76
    assert g._daily_form(key, TODAY, 450).startswith("That's 150 below")
    assert g._daily_form(key, TODAY - dt.timedelta(days=2), 1) is None      # only one day before it

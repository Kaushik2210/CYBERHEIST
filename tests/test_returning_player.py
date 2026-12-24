"""Returning players: the login briefing, NEXT UP achievements and the profile card."""
import datetime as dt
import re

from cyberheist.core.game import Game
from cyberheist.interface.ui import ScriptedIO
from cyberheist.systems import share
from cyberheist.systems.achievements import ACHIEVEMENTS, AchievementTracker
from cyberheist.systems.daily import DAILY_KEY, daily_seed
from cyberheist.systems.statistics import Statistics

TODAY = dt.date(2026, 12, 24)


def setup(tmp_path, **stats):
    path = tmp_path / "save.db"
    g = Game(ScriptedIO(["Neo_01", "8"]), path, seed=1, missions=[])
    g.today = lambda: TODAY
    g.run()
    g = Game(ScriptedIO([]), path, seed=1, missions=[])
    g.load()
    g.stats.values.update(stats)
    g.persist()
    return g, path


def play(path, inputs):
    io = ScriptedIO(inputs)
    g = Game(io, path, seed=1, missions=[])
    g.today = lambda: TODAY
    g.run()
    return re.sub(r"\x1b\[[0-9;]*m", "", io.text()), io


def test_briefing_warns_about_a_streak_at_risk(tmp_path):
    g, path = setup(tmp_path, daily_streak=4, last_daily_day=TODAY.toordinal() - 1)
    g.save.close()
    out, _ = play(path, ["8"])
    assert "to keep your 4-day streak." in out
    assert "This week's gauntlet is a" in out


def test_briefing_is_quiet_once_today_is_done(tmp_path):
    g, path = setup(tmp_path, daily_streak=5, last_daily_day=TODAY.toordinal())
    g.save.record_score(f"{DAILY_KEY}-normal", daily_seed(TODAY), 600, 50, 20, TODAY.isoformat())
    g.save.close()
    out, _ = play(path, ["8"])
    assert "streak" not in out.split("MAIN MENU")[0] and "daily is waiting" not in out


def test_briefing_mentions_an_unplayed_daily(tmp_path):
    g, path = setup(tmp_path)
    g.save.close()
    out, _ = play(path, ["8"])
    assert "Today's daily is waiting" in out


def test_next_up_picks_the_closest_started_achievements():
    stats = Statistics()
    stats.values.update(ciphers_solved=9, gauntlet_best_depth=2, items_bought=1)
    names = [a.name for a, _, _ in AchievementTracker().next_up(stats)]
    assert names[0] == "Cipher Master" and len(names) == 3
    assert AchievementTracker().next_up(Statistics()) == []          # nothing started yet


def test_achievements_screen_fits_80_columns(tmp_path):
    g, path = setup(tmp_path, ciphers_solved=7)
    g.save.close()
    out, _ = play(path, ["6", "", "8"])
    assert f"ACHIEVEMENTS: 0 of {len(ACHIEVEMENTS)} unlocked" in out and "NEXT UP" in out
    screen = out[out.index("ACHIEVEMENTS:"):out.index("Press ENTER")]
    assert max(len(line) for line in screen.splitlines()) <= 80


def test_profile_card_is_copied(tmp_path, monkeypatch):
    copied = []
    monkeypatch.setattr(share, "copy", lambda text: copied.append(text) or True)
    g, path = setup(tmp_path, best_daily_streak=6, gauntlet_best_depth=8)
    g.save.close()
    out, _ = play(path, ["5", "c", "b", "8"])
    assert "YOUR PROFILE CARD" in out and "Profile card copied" in out
    assert copied and copied[0].startswith("CYBERHEIST hacker Neo_01")
    assert "deepest gauntlet 8" in copied[0] and "(best 6)" in copied[0]

"""Share cards, past dailies as practice, and daily streaks."""
import datetime as dt

from cyberheist.core.game import Game
from cyberheist.interface.ui import ScriptedIO
from cyberheist.systems import share
from cyberheist.systems.statistics import Statistics

DAY = dt.date(2026, 12, 9)


def test_a_daily_card_shows_progress_without_spoilers():
    card = share.card("daily 2026-12-09", "normal", score=1240, cleared=4, total=5, peak=38)
    assert card.splitlines()[0] == "CYBERHEIST daily 2026-12-09 · NORMAL"
    assert "▰▰▰▰▱" in card and "1,240 pts" in card and "peak 38%" in card
    plain = share.card("daily 2026-12-09", "normal", score=1240, cleared=4, total=5, peak=38, unicode=False)
    assert "####-" in plain and "·" not in plain and all(ord(c) < 128 for c in plain)


def test_a_gauntlet_card_caps_its_bar():
    card = share.card("weekly 2026-W50", "hard", score=9100, cleared=23, peak=97)
    assert "depth 23" in card and card.count("▰") == 10 and "+" in card


def test_copying_uses_the_system_clipboard_and_fails_quietly(monkeypatch):
    sent = {}

    def fake_run(cmd, input, check, timeout, capture_output):
        sent["cmd"], sent["input"] = cmd, input
        return None
    monkeypatch.setattr(share.subprocess, "run", fake_run)
    monkeypatch.setattr(share.sys, "platform", "win32")
    assert share.copy("hi ▰") and sent["cmd"][0] == "clip" and sent["input"].decode("utf-16") == "hi ▰"
    monkeypatch.setattr(share.sys, "platform", "darwin")
    assert share.copy("x") and sent["cmd"] == ["pbcopy"]

    def missing(*a, **k):
        raise FileNotFoundError
    monkeypatch.setattr(share.subprocess, "run", missing)
    monkeypatch.setattr(share.sys, "platform", "linux")
    assert share.copy("x") is False


class Sharer(ScriptedIO):
    """Autopilot for puzzles; answers the share prompt with ``share``."""

    def __init__(self, inputs, share=""):
        super().__init__(inputs, autopilot=True)
        self.share = share

    def read(self, prompt, auto=None):
        if "copy share card" in prompt:
            self.output.append(f"<{self.share}>")
            return self.share
        return super().read(prompt, auto)


def game(tmp_path, inputs, day=DAY, share_key=""):
    io = Sharer(inputs, share_key)
    g = Game(io, tmp_path / "save.db", seed=3, missions=[], today=lambda: day)
    g.run()
    return g, io


def test_a_daily_ends_with_a_share_card_that_can_be_copied(tmp_path, monkeypatch):
    copied = []
    monkeypatch.setattr(share, "copy", lambda text: copied.append(text) or True)
    g, io = game(tmp_path, ["Neo_01", "3", "d", "8"], share_key="c")
    out = io.text()
    assert "SHARE YOUR RUN" in out and "CYBERHEIST daily 2026-12-09 · NORMAL" in out
    assert copied and copied[0].startswith("CYBERHEIST daily") and "Copied" in out


def test_no_clipboard_tool_just_says_so(tmp_path, monkeypatch):
    monkeypatch.setattr(share, "copy", lambda text: False)
    _, io = game(tmp_path, ["Neo_01", "3", "d", "8"], share_key="c")
    assert "Couldn't reach the clipboard" in io.text()


def test_a_past_daily_is_practice_only(tmp_path):
    g, io = game(tmp_path, ["Neo_01", "3", "d 2026-12-01", "8"])
    out = io.text()
    assert "DAILY CHALLENGE 2026-12-01" in out and "PRACTICE" in out
    assert g.player.credits == 1000 and g.stats["daily_runs"] == 0 and "DAILY SCORE" in out
    assert "NEW PERSONAL BEST" not in out


def test_bad_or_future_dates_are_refused(tmp_path):
    _, io = game(tmp_path, ["Neo_01", "3", "d 2026-13-01", "d tomorrow", "d 2026-12-10", "b", "8"])
    out = io.text()
    assert out.count("Dates look like 2026-12-01") == 2 and "hasn't happened yet" in out
    assert "DAILY SCORE" not in out


def test_streaks_count_consecutive_days_with_a_cleared_daily():
    s = Statistics()
    start = dt.date(2026, 12, 1)
    for n in range(3):
        s.record_daily_clear(start + dt.timedelta(days=n))
    s.record_daily_clear(start + dt.timedelta(days=2))              # same day again: no change
    assert s["daily_streak"] == 3 and s["best_daily_streak"] == 3
    s.record_daily_clear(start + dt.timedelta(days=5))              # missed two days
    assert s["daily_streak"] == 1 and s["best_daily_streak"] == 3
    assert s.daily_streak_on(start + dt.timedelta(days=5)) == 1
    assert s.daily_streak_on(start + dt.timedelta(days=6)) == 1     # still alive today
    assert s.daily_streak_on(start + dt.timedelta(days=7)) == 0     # broken


def test_seven_days_in_a_row_unlocks_an_achievement(tmp_path):
    g, io = game(tmp_path, ["Neo_01", "8"])
    for n in range(7):
        g.stats.record_daily_clear(dt.date(2026, 12, 1) + dt.timedelta(days=n))
    assert "daily_devotion" in [a.aid for a in g.tracker.evaluate(g.stats)]


def test_clearing_todays_daily_extends_the_streak_in_game(tmp_path):
    g, io = game(tmp_path, ["Neo_01", "3", "d", "8"])
    assert g.stats["daily_streak"] == 1 and "Daily streak: 1 day" in io.text()
    g2, io2 = game(tmp_path, ["3", "d", "8"], day=DAY + dt.timedelta(days=1))
    assert g2.stats["daily_streak"] == 2 and "Daily streak: 2 days" in io2.text()


def test_a_card_can_carry_a_play_link():
    card = share.card("daily 2026-12-09", "normal", score=10, cleared=1, total=5, peak=3,
                      link=share.play_link("daily=2026-12-09"))
    assert card.splitlines()[-1] == "Play it: https://kaushik2210.github.io/CYBERHEIST/?daily=2026-12-09"


def test_the_browser_copies_with_osc52(monkeypatch, capsys):
    import base64
    from cyberheist.systems import share
    monkeypatch.setattr(share.sys, "platform", "emscripten")
    assert share.copy("CYBERHEIST daily ✓") is None          # the page reports the result
    out = capsys.readouterr().out
    assert out.startswith("\x1b]52;c;") and out.endswith("\x1b\\")
    assert base64.b64decode(out[7:-2]).decode("utf-8") == "CYBERHEIST daily ✓"

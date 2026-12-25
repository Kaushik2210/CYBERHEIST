"""Statistics counters and achievement unlocks."""
from cyberheist.core.rng import GameRNG
from cyberheist.core.state import load_config
from cyberheist.interface.theme import Theme
from cyberheist.interface.ui import UI, ScriptedIO
from cyberheist.missions.mission_runner import MissionContext, run_stages
from cyberheist.systems.achievements import ACHIEVEMENTS, AchievementTracker, notify
from cyberheist.systems.statistics import Statistics

CFG = load_config()


def win(stats, mid=1, ticks=20, par=10, peak=30, solved=None):
    stats.record_mission(mid, True, ticks, par, peak, 0, solved or {}, 0, 500)


def test_spec_achievements_exist():
    assert [a.name for a in ACHIEVEMENTS] == [
        "First Breach", "Ghost Mode", "Cipher Master", "Speed Demon",
        "Digital Phantom", "Black Market Regular", "Zero Day Legend",
        "Deep Diver", "Daily Devotion", "Polymath",          # the spec's seven, then additions
        "Cipher Adept", "Firewall Adept", "Password Adept", "Network Adept", "Escape Adept", "Audit Adept",
        "Logic Adept", "Circuit Adept",
        "Heat Wave Survivor", "Short Fuse Survivor", "Cold Snap Survivor", "Hot Start Survivor", "All Weathers",
        "Iron Habit", "Second Wind", "Drill Sergeant"]


def test_record_mission_counters():
    s = Statistics()
    win(s, solved={"cipher": 2, "firewall": 1})
    s.record_mission(2, False, 50, 30, 100, 7, {"network": 1}, 2)
    assert s["missions_attempted"] == 2 and s["missions_won"] == 1 and s["missions_failed"] == 1
    assert s["ciphers_solved"] == 2 and s["firewalls_cracked"] == 1 and s["networks_mapped"] == 1
    assert s["wrong_guesses"] == 7 and s["items_used"] == 2 and s["highest_detection"] == 100
    assert s["streak"] == 0 and s["best_streak"] == 1 and s["credits_earned"] == 500


def test_each_achievement_unlocks_once():
    s, t = Statistics(), AchievementTracker()
    assert t.evaluate(s) == []
    win(s)
    assert [a.aid for a in t.evaluate(s)] == ["first_breach"]
    assert t.evaluate(s) == []
    win(s, peak=0)
    assert [a.aid for a in t.evaluate(s)] == ["ghost_mode"]
    win(s, ticks=9, par=10)
    assert [a.aid for a in t.evaluate(s)] == ["speed_demon"]
    win(s, solved={"cipher": 10})
    assert [a.aid for a in t.evaluate(s)] == ["cipher_master"]
    win(s)
    assert [a.aid for a in t.evaluate(s)] == ["digital_phantom"]
    s.bump("items_bought", 5)
    assert [a.aid for a in t.evaluate(s)] == ["market_regular"]
    win(s, mid=10)
    assert [a.aid for a in t.evaluate(s)] == ["zero_day_legend"]
    assert len(t.unlocked) == 7


def test_ties_and_failures_do_not_count():
    s, t = Statistics(), AchievementTracker()
    win(s, ticks=10, par=10)                       # matching par is not beating it
    s.record_mission(3, False, 5, 10, 0, 0, {}, 0)  # a failed run with zero detection
    t.evaluate(s)
    assert s["speed_runs"] == 0 and s["ghost_runs"] == 0
    assert "speed_demon" not in t.unlocked and "ghost_mode" not in t.unlocked

    s2, t2 = Statistics(), AchievementTracker()
    for _ in range(4):
        win(s2)
    s2.record_mission(5, False, 5, 10, 50, 0, {}, 0)  # breaks the streak
    win(s2)
    t2.evaluate(s2)
    assert s2["best_streak"] == 4 and s2["streak"] == 1
    assert "digital_phantom" not in t2.unlocked


def test_progress_rows_and_notification():
    s, t = Statistics(), AchievementTracker()
    win(s, solved={"cipher": 3})
    t.evaluate(s)
    rows = {r[1]: r for r in t.rows(s)}
    assert rows["First Breach"][0] == "UNLOCKED" and rows["Cipher Master"][2] == "3/10"
    io = ScriptedIO()
    ui = UI(io, Theme(color=False, unicode=False), animations=False, sound=True)
    notify(ui, [ACHIEVEMENTS[0]])
    assert "ACHIEVEMENT UNLOCKED" in io.text() and "First Breach" in io.text() and io.bells == 1


def test_save_rows_round_trip():
    s, t = Statistics(), AchievementTracker()
    win(s)
    t.evaluate(s)
    assert Statistics(s.to_rows()).to_rows() == s.to_rows()
    assert AchievementTracker(t.to_rows()).unlocked == t.unlocked
    assert "bogus" not in AchievementTracker({"bogus": "x"}).unlocked
    assert Statistics({"bogus": 5, "items_bought": -3})["items_bought"] == 0


def test_runner_counts_solved_stages():
    io = ScriptedIO(autopilot=True)
    ctx = MissionContext(UI(io, Theme(color=False, unicode=False), animations=False), GameRNG(2), CFG,
                         grace_ticks=200, max_ticks=500)
    run_stages(ctx, [{"type": "cipher", "params": {"kind": "binary"}},
                     {"type": "cipher", "params": {"kind": "hex"}},
                     {"type": "firewall", "params": {}}])
    assert ctx.solved == {"cipher": 2, "firewall": 1}


def test_twist_list_matches_the_gauntlet_modifiers():
    from cyberheist.systems import gauntlet
    from cyberheist.systems.statistics import TWISTS
    assert set(TWISTS) == set(gauntlet.MODIFIERS)


def test_twist_achievements_unlock_from_weekly_depths():
    from cyberheist.systems.achievements import AchievementTracker
    from cyberheist.systems.statistics import TWISTS, Statistics
    stats, tracker = Statistics(), AchievementTracker()
    stats.record_gauntlet(12, 100, 50, 0, {}, 0, 0, twist="heat_wave")
    stats.record_gauntlet(15, 100, 50, 0, {}, 0, 0)               # not a weekly: no twist
    assert "heat_wave_survivor" in {a.aid for a in tracker.evaluate(stats)}
    assert "all_weathers" not in tracker.unlocked
    for twist in TWISTS:
        stats.record_gauntlet(10, 100, 50, 0, {}, 0, 0, twist=twist)
    assert "all_weathers" in {a.aid for a in tracker.evaluate(stats)}


def test_short_twist_runs_do_not_count():
    from cyberheist.systems.statistics import Statistics
    stats = Statistics()
    stats.record_gauntlet(9, 100, 50, 0, {}, 0, 0, twist="cold_snap")
    assert stats["twist_cold_snap_depth"] == 9 and stats["twists_weathered"] == 0


def test_closer_lists_locked_achievements_that_moved_and_are_half_done():
    from cyberheist.systems.achievements import BY_ID, AchievementTracker
    from cyberheist.systems.statistics import Statistics
    stats, t = Statistics(), AchievementTracker()
    devotion = BY_ID["daily_devotion"]
    stats.values[devotion.stat] = 3
    before = t.snapshot(stats)
    assert t.closer(before, stats) == []                       # nothing moved
    stats.values[devotion.stat] = 4
    assert [(a.aid, cur) for a, cur, _ in t.closer(before, stats)] == [("daily_devotion", 4)]
    t.unlocked["daily_devotion"] = "now"
    assert t.closer(before, stats) == []                       # unlocked ones aren't "closer"
    stats.values[devotion.stat] = 2
    assert t.closer({"daily_devotion": 1}, stats, n=5) == []   # under half done stays quiet


def test_a_run_says_which_achievement_got_closer(tmp_path):
    import re
    from cyberheist.core.game import Game
    from cyberheist.interface.ui import ScriptedIO
    from cyberheist.systems.achievements import BY_ID
    io = ScriptedIO([])
    g = Game(io, tmp_path / "save.db", seed=3, missions=[])
    g.load()
    g.stats.values[BY_ID["daily_devotion"].stat] = 5
    g._seen = g.tracker.snapshot(g.stats)
    g.stats.values[BY_ID["daily_devotion"].stat] = 6
    g._achievements()
    assert "Closer: Daily Devotion 6/7." in re.sub(r"\x1b\[[0-9;]*m", "", io.text())


def test_second_wind_unlocks_when_a_shield_saves_a_streak():
    import datetime as dt
    from cyberheist.systems.achievements import AchievementTracker
    s, t = Statistics(), AchievementTracker()
    day0 = dt.date(2026, 12, 1)
    for n in range(7):
        s.record_daily_clear(day0 + dt.timedelta(days=n))
    assert "second_wind" not in {a.aid for a in t.evaluate(s)}
    s.record_daily_clear(day0 + dt.timedelta(days=8))      # day 7 missed, a shield covers it
    assert s["shields_used"] == 1
    assert "second_wind" in {a.aid for a in t.evaluate(s)}


def test_drill_sergeant_counts_challenge_types_with_a_training_best():
    from cyberheist.systems.achievements import BY_ID, AchievementTracker
    from cyberheist.systems.statistics import STAGE_KEYS
    s, t = Statistics(), AchievementTracker()
    s.record_training("cipher", "easy", 5)
    s.record_training("cipher", "hard", 9)                 # the same type twice counts once
    assert s["training_types"] == 1
    for kind in list(STAGE_KEYS)[1:]:
        s.record_training(kind, "normal", 10)
    assert s["training_types"] == len(STAGE_KEYS)
    assert BY_ID["drill_sergeant"] in t.evaluate(s)

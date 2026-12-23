"""Gauntlet: an endless, escalating run with perks and a cash-out choice."""
import datetime as dt
import os

from cyberheist.core.game import Game
from cyberheist.core.state import load_config
from cyberheist.database.database import SaveManager
from cyberheist.interface.theme import Theme
from cyberheist.interface.ui import UI, ScriptedIO, visible_len
from cyberheist.systems import gauntlet

CFG = load_config()
FULL = bool(os.environ.get("CYBERHEIST_FULL_TESTS"))


# -- stages -----------------------------------------------------------------------------
def test_every_block_of_depths_has_each_stage_type_once():
    n = len(gauntlet.BLOCK)
    assert sorted(gauntlet.BLOCK) == ["audit", "cipher", "circuit", "escape", "firewall", "logic", "network",
                                      "password"]
    for seed in range(20):
        kinds = [gauntlet.stage_for(seed, d)["type"] for d in range(1, 4 * n + 1)]
        for start in range(0, 4 * n, n):
            assert sorted(kinds[start:start + n]) == sorted(gauntlet.BLOCK)


def test_the_same_seed_always_gives_the_same_stages():
    def run(seed):
        return [gauntlet.stage_for(seed, d) for d in range(1, 16)]
    assert run(7) == run(7) and run(7) != run(8)


def test_stages_get_harder_then_hold_at_a_playable_ceiling():
    n = len(gauntlet.BLOCK)

    def of(kind, block):
        return next(gauntlet.stage_for(3, d)["params"] for d in range(block * n + 1, block * n + n + 1)
                    if gauntlet.stage_for(3, d)["type"] == kind)
    assert of("escape", 0)["rounds"] < of("escape", 2)["rounds"]
    assert of("password", 0)["digits"] < of("password", 2)["digits"]
    assert of("audit", 0)["lines"] < of("audit", 2)["lines"]
    assert of("logic", 0)["size"] < of("logic", 2)["size"]
    assert of("circuit", 0)["pairs"] < of("circuit", 2)["pairs"]
    for kind in ("escape", "password", "firewall", "network", "audit", "logic", "circuit"):
        assert of(kind, 8) == of(kind, 40)
    from cyberheist.missions.loader import _check_stage
    for d in range(1, 60):                              # every stage is within the mission-file limits
        assert _check_stage(d, gauntlet.stage_for(3, d)) == []


# -- perks ------------------------------------------------------------------------------
def test_three_different_perks_are_offered_and_maxed_ones_stop_appearing():
    for depth in range(1, 40):
        assert len(set(gauntlet.offers(5, depth, {}))) == 3
    owned = {"dampener": gauntlet.PERKS["dampener"].limit}
    assert all("dampener" not in gauntlet.offers(5, d, owned) for d in range(1, 60))
    everything = {pid: p.limit for pid, p in gauntlet.PERKS.items() if p.limit}
    assert all(len(gauntlet.offers(5, d, everything)) == 3 for d in range(1, 60))


# -- the run ----------------------------------------------------------------------------
class Chooser(ScriptedIO):
    """Solves every puzzle perfectly; ``pick(io)`` answers each break between stages."""

    def __init__(self, pick):
        super().__init__(autopilot=True)
        self.pick, self.breaks = pick, 0

    def read(self, prompt, auto=None):
        if "perk 1-3" in prompt:
            self.breaks += 1
            answer = self.pick(self)
            self.output.append(f"<{answer}>")
            return answer
        return super().read(prompt, auto)


def play(pick=lambda io: "1", seed=11, difficulty="normal", debrief=False):
    io = Chooser(pick)
    ui = UI(io, Theme(color=False, unicode=True), animations=False)
    return gauntlet.run_gauntlet(ui, seed, CFG, difficulty, debrief=debrief), io


def test_cashing_out_ends_the_run_and_keeps_the_full_payout():
    r, io = play(lambda io: "x" if io.breaks == 3 else "1")
    assert r.cashed_out and r.depth == 3 and len(r.stages) == 3
    # 100 + 120 + 140 for depths 1-3, plus 50 for each stage with no wrong guesses.
    assert r.score == 360 + 50 * sum(s.wrong == 0 for s in r.stages)
    assert r.credits == r.score // 5 + r.bonus_credits


def test_getting_caught_keeps_the_score_but_halves_the_payout():
    r, io = play()
    assert not r.cashed_out and r.depth == len(r.stages) - 1 and not r.stages[-1].cleared
    assert r.score > 0 and r.credits == (r.score // 5 + r.bonus_credits) // 2
    assert r.reason


def test_two_stages_of_one_type_are_different_puzzles():
    two_blocks = 2 * len(gauntlet.BLOCK)
    r, io = play(lambda io: "x" if io.breaks == two_blocks else "1", difficulty="easy")
    assert r.depth == two_blocks
    chains = [line for line in io.output if "CIPHER LAB" in line]
    briefs = [io.output[i + 1:i + 5] for i, line in enumerate(io.output) if "PASSPHRASE" in line]
    assert len(chains) == 2 and len(briefs) == 2 and briefs[0] != briefs[1]


def test_bad_input_and_help_at_a_break_ask_again():
    answers = iter(["9", "banana", "?", "", "2", "x"])
    r, io = play(lambda io: next(answers))
    assert r.depth == 2 and sum(r.perks.values()) == 1
    assert io.text().count("Pick 1, 2 or 3") == 4


def after_taking(pid):
    ctx = gauntlet.new_context(UI(ScriptedIO(), Theme(color=False)), 1, CFG, "normal")
    run = gauntlet.Run(ctx, 1)
    ctx.meter.level = 60.0
    run.take(pid)
    run.enter(5)
    return ctx, run


def test_every_perk_changes_the_run_as_described():
    base, base_run = after_taking("intel")
    assert base.free_reveals == 2
    assert after_taking("cold_trail")[0].meter.level == 35
    assert after_taking("decoy")[0].meter.mask_charges == 1
    assert after_taking("spare_key")[0].extra_attempts == 1
    assert after_taking("dampener")[0].meter.mult < base.meter.mult
    assert after_taking("overclock")[0].tick_mult < base.tick_mult
    assert after_taking("slow_clock")[0].grace == base.grace + 5
    frozen, frozen_run = after_taking("deep_freeze")
    frozen_run.cool()
    base_run.cool()
    assert frozen.meter.level == base.meter.level - 4


def test_every_run_ends_whatever_perk_a_perfect_player_stacks():
    """No perk build may outlast the rising threat, even for a player who never misreads a clue."""
    for favourite, perk in gauntlet.PERKS.items():
        def pick(io, name=perk.name):
            box = "\n".join(io.output[-12:])
            return next((n for n in "123" if f"{n}. {name}:" in box), "1")
        # Easy is where a run could last longest; CI also checks Normal and Hard.
        for difficulty in ("easy", "normal", "hard") if FULL else ("easy",):
            r, _ = play(pick, difficulty=difficulty, seed=4)
            assert 3 <= r.depth < 80, (favourite, difficulty, r.depth)


def test_each_depth_says_when_the_clock_starts_to_hurt():
    r, io = play(lambda io: "x")
    assert "Threat x1.00. 26 quiet ticks, then every tick adds detection." in io.text()


def test_gauntlet_screens_fit_80_columns():
    r, io = play(lambda io: "x" if io.breaks == 6 else "3", debrief=True)
    assert "DEBRIEF: DEPTH 1" in io.text()
    assert max(visible_len(line) for line in io.output) <= 80


# -- in the game ------------------------------------------------------------------------
def run_game(tmp_path, inputs, pick=lambda io: "x" if io.breaks == 2 else "1"):
    io = Chooser(pick)
    io.queue.extend(inputs)
    g = Game(io, tmp_path / "save.db", seed=3, missions=[])
    g.run()
    return g, io


def board(tmp_path):
    sm = SaveManager(tmp_path / "save.db")
    sm.open()
    rows = sm.load_top_scores(f"{gauntlet.GAUNTLET_KEY}-normal")
    sm.close()
    return rows


def test_a_gauntlet_run_pays_out_and_lands_on_the_board(tmp_path):
    g, io = run_game(tmp_path, ["Neo_01", "3", "g", "8"])
    out = io.text()
    assert "GAUNTLET COMPLETE" in out and "NEW PERSONAL BEST" in out
    row = board(tmp_path)[0]
    assert row["depth"] == 2 and f"Seed {row['seed']}" in out
    assert g.player.credits > 1000 and g.player.xp > 0
    _, io2 = run_game(tmp_path, ["3", "b", "8"])
    assert "GAUNTLET BESTS (NORMAL)" in io2.text() and f"{row['best']:,}" in io2.text()


def test_two_runs_use_different_seeds_and_the_best_is_listed_first(tmp_path):
    run_game(tmp_path, ["Neo_01", "3", "g", "8"], pick=lambda io: "x")
    run_game(tmp_path, ["3", "g", "8"], pick=lambda io: "x" if io.breaks == 3 else "1")
    run_game(tmp_path, ["3", "g", "8"], pick=lambda io: "x")
    rows = board(tmp_path)
    assert len({r["seed"] for r in rows}) == 3
    assert [r["depth"] for r in rows] == [3, 1, 1]


def test_replaying_a_chosen_seed_is_practice_only(tmp_path):
    g, io = run_game(tmp_path, ["Neo_01", "3", "g 12345", "8"])
    out = io.text()
    assert "Seed 12345" in out and "PRACTICE" in out and "NEW PERSONAL BEST" not in out
    assert board(tmp_path) == [] and g.player.credits == 1000 and g.player.xp == 0
    assert g.stats["gauntlet_runs"] == 0


def test_a_bad_gauntlet_seed_is_refused_without_starting_a_run(tmp_path):
    bad = ["g abc", "g -5", "g \u00b2", "g 99999999999999999999"]
    g, io = run_game(tmp_path, ["Neo_01", "3", *bad, "b", "8"])
    assert io.text().count("Seeds are whole numbers") == len(bad)
    assert "glitched" not in io.text() and "DEPTH 1" not in io.text()


def test_gauntlet_losses_do_not_count_as_failed_missions(tmp_path):
    g, io = run_game(tmp_path, ["Neo_01", "3", "g", "8"], pick=lambda io: "1")
    assert "CONNECTION TERMINATED" not in io.text() and "CAUGHT" in io.text()
    assert g.stats["missions_attempted"] == g.stats["missions_failed"] == g.stats["fail_streak"] == 0
    assert g.player.failures == 0
    assert g.stats["gauntlet_runs"] == 1 and g.stats["gauntlet_best_depth"] >= 3
    assert g.stats["firewalls_cracked"] + g.stats["passwords_cracked"] >= 1
    assert ("Gauntlet runs / deepest", f"1 / {int(g.stats['gauntlet_best_depth'])}") in g.stats.dashboard_rows()


def test_reaching_depth_ten_unlocks_deep_diver(tmp_path):
    g, _ = run_game(tmp_path, ["Neo_01", "8"])
    g.stats.values["gauntlet_best_depth"] = 9
    assert "deep_diver" not in [a.aid for a in g.tracker.evaluate(g.stats)]
    g.stats.values["gauntlet_best_depth"] = 10
    assert "deep_diver" in [a.aid for a in g.tracker.evaluate(g.stats)]


def test_continue_without_a_campaign_leads_to_the_playable_modes(tmp_path):
    _, io = run_game(tmp_path, ["Neo_01", "2", "g", "8"])
    assert "daily challenge or the gauntlet" in io.text() and "GAUNTLET COMPLETE" in io.text()
    assert "mission_data.py is missing" not in io.text()


# -- the weekly gauntlet ----------------------------------------------------------------
def test_a_week_runs_monday_to_sunday_and_follows_iso_weeks_over_new_year():
    mon, sun, next_mon = dt.date(2026, 12, 7), dt.date(2026, 12, 13), dt.date(2026, 12, 14)
    assert gauntlet.week_code(mon) == gauntlet.week_code(sun) == "2026-W50"
    assert gauntlet.weekly_seed(mon) == gauntlet.weekly_seed(sun) != gauntlet.weekly_seed(next_mon)
    assert gauntlet.week_code(dt.date(2027, 1, 1)) == "2026-W53"          # still 2026's last ISO week
    assert gauntlet.weekly_seed(dt.date(2027, 1, 1)) == gauntlet.weekly_seed(dt.date(2026, 12, 28))
    assert gauntlet.parse_seed(str(gauntlet.weekly_seed(mon))) == gauntlet.weekly_seed(mon)


def weekly_game(tmp_path, inputs, day=dt.date(2026, 12, 9), pick=lambda io: "x" if io.breaks == 2 else "1"):
    io = Chooser(pick)
    io.queue.extend(inputs)
    g = Game(io, tmp_path / "save.db", seed=3, missions=[], today=lambda: day)
    g.run()
    return g, io


def weekly_board(tmp_path, difficulty="normal"):
    sm = SaveManager(tmp_path / "save.db")
    sm.open()
    rows = sm.load_top_scores(f"{gauntlet.WEEKLY_KEY}-{difficulty}")
    sm.close()
    return rows


def test_the_weekly_gauntlet_pays_once_a_week_and_keeps_the_best(tmp_path):
    g, io = weekly_game(tmp_path, ["Neo_01", "3", "w", "8"])
    seed = gauntlet.weekly_seed(dt.date(2026, 12, 9))
    out = io.text()
    assert "WEEKLY GAUNTLET 2026-W50" in out and f"Seed {seed}" in out and "NEW PERSONAL BEST" in out
    paid = g.player.credits
    assert paid > 1000
    row = weekly_board(tmp_path)[0]
    assert row["seed"] == 202650 and row["depth"] == 2 and row["plays"] == 1

    # Same week, deeper run: a better score is kept, but the reward was already claimed.
    g2, io2 = weekly_game(tmp_path, ["3", "w", "8"], day=dt.date(2026, 12, 13),
                          pick=lambda io: "x" if io.breaks == 3 else "1")
    assert "already claimed" in io2.text() and g2.player.credits == paid
    row = weekly_board(tmp_path)[0]
    assert row["depth"] == 3 and row["plays"] == 2

    # A new week is a new seed with a new reward.
    g3, io3 = weekly_game(tmp_path, ["3", "w", "8"], day=dt.date(2026, 12, 14))
    assert "2026-W51" in io3.text() and g3.player.credits > paid
    assert len(weekly_board(tmp_path)) == 2


def test_the_mission_database_shows_this_weeks_standing(tmp_path):
    _, io = weekly_game(tmp_path, ["Neo_01", "3", "b", "8"])
    assert "Weekly gauntlet 2026-W50: not played yet" in io.text()
    weekly_game(tmp_path, ["3", "w", "8"])
    _, io = weekly_game(tmp_path, ["3", "b", "8"])
    assert "Weekly gauntlet 2026-W50: your best" in io.text() and "depth 2" in io.text()


def test_the_weekly_run_uses_the_same_stages_for_everyone(tmp_path):
    a, io_a = weekly_game(tmp_path / "a", ["Ana_01", "3", "w", "8"])
    b, io_b = weekly_game(tmp_path / "b", ["Ben_02", "3", "w", "8"])
    stages_a = [line for line in io_a.output if line.startswith("DEPTH ")]
    stages_b = [line for line in io_b.output if line.startswith("DEPTH ")]
    assert stages_a == stages_b and len(stages_a) >= 2


# -- builds and the risky Overdrive perk --------------------------------------------------
def test_a_build_is_written_short_for_the_board_and_in_full_for_the_card():
    perks = {"dampener": 3, "spare_key": 1}
    assert gauntlet.build_text(perks) == "Signal Dampener x3, Spare Key"
    assert gauntlet.build_code(perks) == "DMP3 KEY1"
    assert gauntlet.build_text({}) == "no perks" and gauntlet.build_code({}) == "-"


def test_the_board_and_result_card_show_the_build(tmp_path):
    g, io = run_game(tmp_path, ["Neo_01", "3", "g", "3", "b", "8"], pick=lambda io: "x" if io.breaks == 3 else "1")
    out = io.text()
    row = board(tmp_path)[0]
    assert row["build"] and row["build"] != "-" and "BUILD" in out and row["build"] in out
    assert "Build           " in out


def test_overdrive_is_offered_sometimes_and_never_twice_at_once():
    offered = [d for d in range(2, 60) if gauntlet.risk_offer(9, d, active=False)]
    assert 5 <= len(offered) <= 30
    assert not any(gauntlet.risk_offer(9, d, active=True) for d in range(2, 60))
    assert not gauntlet.risk_offer(9, 1, active=False)


def test_overdrive_doubles_points_and_raises_the_threat_for_three_depths():
    ctx = gauntlet.new_context(UI(ScriptedIO(), Theme(color=False)), 1, CFG, "normal")
    run = gauntlet.Run(ctx, 1)
    run.enter(5)
    calm = ctx.meter.mult
    run.take("overdrive")
    for depth in (5, 6, 7):
        run.enter(depth)
        assert ctx.meter.mult > calm * 1.4 and run.points(depth, 1) == 2 * (100 + 20 * (depth - 1))
        run.cleared()
    run.enter(8)
    assert run.points(8, 1) == 100 + 20 * 7 and not run.overdrive


def test_a_run_that_always_takes_overdrive_still_ends():
    def pick(io):
        box = "\n".join(io.output[-12:])
        return "3" if "Overdrive" in box else "1"
    for difficulty in ("easy", "normal"):
        r, io = play(pick, difficulty=difficulty, seed=9)
        assert 2 <= r.depth < 80 and "Overdrive" in io.text()


def test_weekly_modifier_is_fixed_for_the_week_and_varies_between_weeks():
    import datetime as dt

    from cyberheist.systems.gauntlet import MODIFIERS, weekly_modifier
    monday = dt.date(2026, 12, 21)
    assert {weekly_modifier(monday + dt.timedelta(days=i)) for i in range(7)} == {weekly_modifier(monday)}
    seen = {weekly_modifier(monday + dt.timedelta(weeks=w)) for w in range(40)}
    assert seen == set(MODIFIERS)


def test_each_modifier_changes_what_it_says():
    from cyberheist.core.state import load_config
    from cyberheist.interface.theme import Theme
    from cyberheist.interface.ui import UI, ScriptedIO
    from cyberheist.systems.gauntlet import Run, new_context

    def run(mod):
        ctx = new_context(UI(ScriptedIO(), Theme("green"), typewriter=False, animations=False), 5, load_config(),
                          "normal")
        r = Run(ctx, 5, mod)
        r.enter(3)
        return r, ctx

    plain, pctx = run(None)
    heat, hctx = run("heat_wave")
    assert heat.threat(3) == plain.threat(3) * 1.25 and heat.points(3, 0) == round(plain.points(3, 0) * 1.5)
    fuse, fctx = run("short_fuse")
    assert fctx.grace - fctx.ticks == (pctx.grace - pctx.ticks) / 2
    hot, _ = run("hot_start")
    assert hot.overdrive == 3 and hot.points(1, 0) == 2 * plain.points(1, 0)
    cold, cctx = run("cold_snap")
    for r, c in ((plain, pctx), (cold, cctx)):
        c.meter.level = 50
        r.cool()
    assert cctx.meter.level < pctx.meter.level


def test_weekly_run_shows_the_twist_and_replays_with_it(tmp_path):
    import json

    from cyberheist.core.game import Game
    from cyberheist.interface.ui import ScriptedIO
    from cyberheist.systems import recording
    io = ScriptedIO(["Neo_01", "3", "w", "y", "1", "x", "", "8"], autopilot=True)
    Game(io, tmp_path / "save.db", seed=3, missions=[]).run()
    assert "This week's twist" in io.text() and "THIS WEEK:" in io.text()
    run = recording.list_runs(tmp_path / "replays")[-1]
    data = json.loads(run.read_text(encoding="utf-8"))
    assert data["kind"] == "weekly" and data["modifier"]
    assert recording.replay(run, ScriptedIO()) == data["summary"]

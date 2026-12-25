"""Training range (practise one challenge), solver walkthroughs, and mastery achievements."""
from cyberheist.core.game import Game
from cyberheist.core.rng import GameRNG
from cyberheist.core.state import load_config
from cyberheist.interface.theme import Theme
from cyberheist.interface.ui import UI, ScriptedIO, visible_len
from cyberheist.missions.mission_runner import Mission
from cyberheist.systems import training
from cyberheist.systems.achievements import BY_ID, AchievementTracker
from cyberheist.systems.statistics import STAGE_KEYS, Statistics

CFG = load_config()


def ui_for(inputs=(), autopilot=False):
    io = ScriptedIO(list(inputs), autopilot=autopilot)
    return UI(io, Theme(color=False, unicode=True), animations=False), io


def test_every_training_type_builds_a_valid_stage():
    from cyberheist.missions.loader import _check_stage
    for kind in training.TYPES:
        for seed in range(10):
            stage = training.stage(kind, GameRNG(seed))
            assert stage["type"] == kind and _check_stage(1, stage) == []


def wrong_chain(seed, attempts):
    """A valid firewall guess that isn't the answer to the drill built from ``seed`` on Easy."""
    from cyberheist.challenges import firewall
    p = firewall.generate(GameRNG(seed).fork("firewall"), 6, 4 + CFG["difficulty"]["easy"]["code_length_delta"],
                          attempts + CFG["difficulty"]["easy"]["attempt_bonus"])
    wrong = next(c for c in firewall.candidates(6, p.length, False) if c != p.secret)
    return " ".join(str(i + 1) for i in wrong), p.attempts


def test_practice_never_fails_on_detection_or_time():
    guess, attempts = wrong_chain(5, 30)
    ui, io = ui_for([guess] * attempts)
    # The same careless probe again and again: in a mission this would end on detection.
    stage = {"type": "firewall", "label": "Drill", "params": {"pool": 6, "length": 4, "attempts": 30}}
    log = training.drill(ui, 5, CFG, stage, "easy")
    assert log.wrong == attempts and "Detection reached 100%" not in io.text() and "locked out" in io.text()


def test_a_drill_can_still_be_lost_by_running_out_of_attempts():
    guess, attempts = wrong_chain(5, 3)
    ui, io = ui_for([guess] * attempts)
    stage = {"type": "firewall", "label": "Drill", "params": {"pool": 6, "length": 4, "attempts": 3}}
    log = training.drill(ui, 5, CFG, stage, "easy")
    assert not log.cleared and "locked out" in io.text()


def test_the_walkthrough_plays_the_same_puzzle_with_the_solver_and_explains_it():
    stage = {"type": "firewall", "label": "Drill", "params": {"pool": 6, "length": 4}}
    guess, attempts = wrong_chain(7, 8)
    ui, io = ui_for([guess] * 20)
    training.drill(ui, 7, CFG, stage, "easy")
    first_box = [line for line in io.output if "1." in line][:6]
    ui2, io2 = ui_for()
    training.walkthrough(ui2, 7, CFG, stage, "easy")
    text = io2.text()
    assert "SOLVER WALKTHROUGH" in text and "fits every result so far" in text
    assert [line for line in io2.output if "1." in line][:6] == first_box       # same puzzle
    assert "chain accepted" in text
    assert max(visible_len(line) for line in io2.output) <= 80


def test_every_type_has_an_explanation_and_a_walkthrough_that_clears_it():
    for kind in training.TYPES:
        ui, io = ui_for()
        log = training.walkthrough(ui, 3, CFG, training.stage(kind, GameRNG(3)), "hard")
        assert log.cleared, kind
        assert " ".join(training.EXPLAIN[kind].split()[:5]) in io.text()


class Watcher(ScriptedIO):
    """Autopilot for puzzles; asks to see every walkthrough it is offered."""

    def read(self, prompt, auto=None):
        if "see how the solver" in prompt:
            self.output.append("<s>")
            return "s"
        return super().read(prompt, auto)


def run_game(tmp_path, inputs, missions=None):
    io = Watcher(inputs, autopilot=True)
    g = Game(io, tmp_path / "save.db", seed=3, missions=missions if missions is not None else [])
    g.run()
    return g, io


def test_the_training_range_is_in_the_mission_database_and_pays_nothing(tmp_path):
    g, io = run_game(tmp_path, ["Neo_01", "3", "t", "2", "b", "b", "8"])
    text = io.text()
    assert "TRAINING RANGE" in text and "STAGE 1/1" not in text and "DRILL" in text.upper()
    assert "SOLVER WALKTHROUGH" in text
    assert g.player.credits == 1000 and g.player.xp == 0 and g.stats["firewalls_cracked"] == 0


def test_a_failed_campaign_mission_offers_a_walkthrough_of_the_failed_stage(tmp_path):
    tight = Mission(1, "Tight Spot", "Test", "x", "x", ["x"], [],
                    [{"type": "cipher", "label": "Locked lab", "params": {"kind": "hex", "attempts": 1}}],
                    5, 100, 300, 100, 100, "Done.", events=False)

    class Loser(ScriptedIO):
        def read(self, prompt, auto=None):
            if "decode" in prompt:
                self.output.append("<wrong>")
                return "definitely wrong"
            if "see how the solver" in prompt:
                self.output.append("<s>")
                return "s"
            return super().read(prompt, auto)

    io = Loser(["Neo_01", "2", "8"], autopilot=True)
    Game(io, tmp_path / "save.db", seed=3, missions=[tight]).run()
    text = io.text()
    assert "CONNECTION TERMINATED" in text and "SOLVER WALKTHROUGH" in text and "Plaintext confirmed" in text


def test_mastery_achievements_for_each_type_and_for_clearing_every_type():
    s = Statistics()
    tracker = AchievementTracker()
    assert tracker.evaluate(s) == []
    for key in STAGE_KEYS.values():
        s.values[key] = 1
    assert "polymath" in [a.aid for a in tracker.evaluate(s)]
    s.values["firewalls_cracked"] = 25
    assert "firewall_adept" in [a.aid for a in tracker.evaluate(s)]
    for kind in STAGE_KEYS:
        assert f"{kind}_adept" in BY_ID


def test_practice_hud_hides_the_time_limit():
    ctx = training._context(UI(ScriptedIO(), Theme("green"), typewriter=False, animations=False), 1,
                            load_config(), "normal")
    ctx.hud()
    line = ctx.ui.io.output[-1]
    assert "T 0 |" in line and "10000" not in line


def test_weak_spot_levels_step_up_and_down():
    from cyberheist.systems.training import next_level
    assert next_level("easy", True) == "normal" and next_level("normal", True) == "hard"
    assert next_level("hard", True) == "hard" and next_level("easy", False) == "easy"
    assert next_level("hard", False) == "normal"


def test_weak_spot_drills_need_enough_play_first(tmp_path):
    from cyberheist.core.game import Game
    from cyberheist.interface.ui import ScriptedIO
    io = ScriptedIO(["Neo_01", "3", "t w", "b", "8"], autopilot=True)
    Game(io, tmp_path / "save.db", seed=3, missions=[]).run()
    assert "No weak spot yet" in io.text()


def test_weak_spot_drills_start_easy_and_climb(tmp_path, monkeypatch):
    from cyberheist.core.game import Game
    from cyberheist.interface.ui import ScriptedIO
    from cyberheist.systems import training
    from cyberheist.systems.debrief import StageLog
    levels = []

    def fake_drill(ui, seed, cfg, stage, difficulty):        # every drill is cleared
        levels.append(difficulty)
        return StageLog(stage["type"], "x", cleared=True)
    monkeypatch.setattr(training, "drill", fake_drill)
    io = ScriptedIO(["Neo_01", "3", "t w", "", "", "b", "b", "8"])
    g = Game(io, tmp_path / "save.db", seed=3, missions=[])
    g.load()
    g.stats.record_stages([StageLog("cipher", "x", wrong=2)] * 3 + [StageLog("firewall", "x", cleared=True)] * 3)
    g.persist()
    g.save.close()
    Game(io, tmp_path / "save.db", seed=3, missions=[]).run()
    out = io.text()
    assert "WEAK SPOT: CIPHER" in out
    assert out.index("Level: EASY") < out.index("Level: NORMAL") < out.index("Level: HARD")
    assert "Session over. Cleared: 1 on EASY, 1 on NORMAL, 1 on HARD." in out
    assert levels == ["easy", "normal", "hard"]


def test_record_training_keeps_the_fastest_clear():
    s = Statistics()
    assert s.training_best("cipher", "normal") == 0
    assert s.record_training("cipher", "normal", 18) == 0          # first clear: old best was none
    assert s.record_training("cipher", "normal", 20) is None       # slower: not a best
    assert s.record_training("cipher", "normal", 18) is None       # a tie isn't a new best
    assert s.record_training("cipher", "normal", 14) == 18
    assert s.training_best("cipher", "normal") == 14 and s.training_best("cipher", "hard") == 0
    assert s.record_training("cipher", "nightmare", 5) is None     # unknown level: ignored
    assert Statistics(s.to_rows()).training_best("cipher", "normal") == 14


def test_a_cleared_drill_sets_a_best_shown_in_the_menu(tmp_path):
    g, io = run_game(tmp_path, ["Neo_01", "3", "t", "2", "", "b", "b", "8"])
    text = io.text()
    best = g.stats.training_best("firewall", "normal")
    assert best > 0 and "New training best for Firewall on NORMAL" in text
    assert f"(best {best:g} ticks)" in text and "TRAINING RANGE (NORMAL)" in text
    g2 = Game(ScriptedIO([]), tmp_path / "save.db", seed=3, missions=[])
    g2.load()
    assert g2.stats.training_best("firewall", "normal") == best    # saved


def test_the_last_new_training_type_unlocks_drill_sergeant(tmp_path):
    import re
    from cyberheist.core.game import Game
    from cyberheist.interface.ui import ScriptedIO
    from cyberheist.systems.statistics import STAGE_KEYS
    Game(ScriptedIO(["Neo_01", "8"]), tmp_path / "save.db", seed=1, missions=[]).run()
    g = Game(ScriptedIO([]), tmp_path / "save.db", seed=1, missions=[])
    g.load()
    for kind in STAGE_KEYS:
        if kind != "cipher":
            g.stats.record_training(kind, "easy", 10)
    g.persist()
    g.save.close()

    class Log:
        cleared, ticks = True, 6.0
    io = ScriptedIO([])
    g = Game(io, tmp_path / "save.db", seed=1, missions=[])
    g.load()
    g._note_training("cipher", "easy", Log())
    out = re.sub(r"\x1b\[[0-9;]*m", "", io.text())
    assert "New training best for Cipher on EASY: 6 ticks." in out
    assert "Drill Sergeant" in out and "drill_sergeant" in g.tracker.unlocked

"""The bundled training mission and the first-time tips for each challenge type."""
from cyberheist.core.game import Game
from cyberheist.core.rng import GameRNG
from cyberheist.core.state import load_config
from cyberheist.interface.theme import Theme
from cyberheist.interface.ui import UI, ScriptedIO, visible_len
from cyberheist.missions import loader
from cyberheist.missions.mission_runner import Mission, run_mission
from cyberheist.systems import gauntlet

CFG = load_config()


def bundled_only(tmp_path, monkeypatch):
    """Load the campaign that ships with the game, without the player's own mission folder."""
    monkeypatch.setattr(loader, "USER_DIR", tmp_path / "no-user-missions")


def test_the_game_ships_a_training_mission_that_passes_its_own_checker(tmp_path, monkeypatch):
    bundled_only(tmp_path, monkeypatch)
    res = loader.load_dirs(loader.BUNDLED_DIR)
    assert res.problems == [] and [m.mid for m in res.missions] == [1]
    training = res.missions[0]
    assert training.tier == "Training"
    assert {s["type"] for s in training.stages} == {"shell", "firewall", "cipher", "escape"}
    assert loader.playtest(training, range(4)) == {"easy": (4, 4), "normal": (4, 4), "hard": (4, 4)}


def test_a_new_player_can_continue_straight_into_training(tmp_path, monkeypatch):
    bundled_only(tmp_path, monkeypatch)
    io = ScriptedIO(["Neo_01", "2", "2", "8"], autopilot=True)
    g = Game(io, tmp_path / "save.db", seed=3)
    g.run()
    out = io.text()
    assert "MISSION 01" in out and "MISSION COMPLETE" in out and g.progress[1]["clears"] == 1
    assert "cleared every installed mission" in out and "daily challenge" in out
    assert "Campaign complete" not in out


def tipped(stages, tips, difficulty="easy"):
    io = ScriptedIO(autopilot=True)
    m = Mission(1, "T", "Test", "", "", ["x"], [], stages, 10, 200, 400, 0, 0, "", events=False)
    run_mission(UI(io, Theme(color=False, unicode=True), animations=False), GameRNG(5), CFG, m, difficulty,
                debrief=False, tips=tips)
    return io.text(), io.output


def test_a_tip_appears_before_the_first_stage_of_each_new_type_only():
    stages = [{"type": "firewall"}, {"type": "escape"}, {"type": "firewall"}]
    text, _ = tipped(stages, {"firewall", "cipher"})
    assert text.count("NEW: FIREWALL") == 1 and "NEW: ESCAPE" not in text and "NEW: CIPHER" not in text
    assert text.index("NEW: FIREWALL") < text.index("STAGE 1/3")


def test_every_stage_type_has_a_tip_that_fits_80_columns():
    kinds = ["network", "firewall", "cipher", "password", "escape"]
    stages = [{"type": k, "params": {"kind": "caesar"} if k == "cipher" else {}} for k in kinds]
    text, output = tipped(stages, set(kinds))
    for kind in kinds:
        assert f"NEW: {kind.upper()}" in text
    assert "Type ? at any prompt" in text
    assert max(visible_len(line) for line in output) <= 80


def test_the_game_tips_only_types_the_player_has_never_cleared(tmp_path, monkeypatch):
    bundled_only(tmp_path, monkeypatch)
    io = ScriptedIO(["Neo_01", "2", "2", "8"], autopilot=True)
    g = Game(io, tmp_path / "save.db", seed=3)
    g.run()
    first = io.text()
    assert "NEW: FIREWALL" in first and "NEW: CIPHER" in first and "NEW: ESCAPE" in first
    io2 = ScriptedIO(["3", "1", "y", "8"], autopilot=True)          # replay training
    Game(io2, tmp_path / "save.db", seed=3).run()
    assert "NEW: " not in io2.text()


def test_gauntlet_runs_show_tips_too():
    io = ScriptedIO(autopilot=True)
    ui = UI(io, Theme(color=False), animations=False)
    r = gauntlet.run_gauntlet(ui, 11, CFG, "easy", debrief=False, tips={"network", "escape", "firewall"})
    text = io.text()
    assert r.depth >= 3
    for kind in ("network", "escape", "firewall"):
        assert text.count(f"NEW: {kind.upper()}") == 1

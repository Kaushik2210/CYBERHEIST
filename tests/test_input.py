"""Smarter input: unique prefixes, 'did you mean', and '!!' to repeat the last answer."""
from cyberheist.core.game import Game
from cyberheist.core.rng import GameRNG
from cyberheist.core.state import load_config
from cyberheist.interface import commands
from cyberheist.interface.menus import Menu
from cyberheist.interface.theme import Theme
from cyberheist.interface.ui import UI, ScriptedIO
from cyberheist.missions.mission_runner import MissionContext, play_network, play_shell

CFG = load_config()


def test_exact_words_and_unique_prefixes_match():
    words = ["scan", "map", "routes"]
    assert commands.match("scan", words) == "scan" and commands.match("sc", words) == "scan"
    assert commands.match("m", words) == "map" and commands.match("ROUTES", words) == "routes"
    assert commands.match("x", words) is None and commands.match("", words) is None
    assert commands.match("re", ["read", "reset"]) is None                    # ambiguous


def test_typos_get_a_suggestion():
    assert commands.suggest("sacn", ["scan", "map", "routes"]) == "scan"
    assert commands.suggest("zzzz", ["scan", "map"]) is None
    assert "Did you mean 'scan'?" in commands.unknown("sacn", ["scan", "map"])
    assert "Did you mean" not in commands.unknown("zzzz", ["scan", "map"])


def test_menus_accept_a_unique_start_of_the_label():
    m = Menu("MAIN MENU", [("database", "MISSION DATABASE"), ("market", "BLACK MARKET"), ("exit", "EXIT")])
    assert m.resolve("black") == "market" and m.resolve("ex") == "exit" and m.resolve("mission d") == "database"
    assert m.resolve("e") is None or m.resolve("e") == "exit"


def ctx_with(inputs):
    io = ScriptedIO(inputs)
    ctx = MissionContext(UI(io, Theme(color=False), animations=False), GameRNG(2), CFG, "easy", max_ticks=400)
    return ctx, io


def test_network_commands_take_prefixes_and_suggest_fixes():
    ctx, io = ctx_with(["sacn", "sc", "sc", "sc", "sc", "sc", "rou", "ro 1"])
    play_network(ctx, {"hidden": 1})
    text = io.text()
    assert "Did you mean 'scan'?" in text and "found:" in text and "Routed via" in text
    assert "RISK" in text                                                       # 'rou' alone listed the routes


def test_shell_commands_take_prefixes():
    ctx, io = ctx_with(["he", "sca", "conect train-01", "con train-01", "cat welcome.txt"])
    play_shell(ctx, {})
    text = io.text()
    assert "Commands: help" in text and "host found" in text
    assert "Did you mean 'connect'?" in text and "Orientation complete." in text


def test_double_bang_repeats_the_last_answer():
    ctx, io = ctx_with(["!!", "1 2 3", "!!"])
    assert ctx.ask("chain") == "1 2 3"
    assert ctx.ask("chain") == "1 2 3"
    text = io.text()
    assert "Nothing to repeat yet." in text and "Repeating: 1 2 3" in text


def test_market_verbs_take_prefixes(tmp_path):
    from cyberheist.database.database import SaveManager
    Game(ScriptedIO(["Neo_01", "8"]), tmp_path / "save.db", seed=3, missions=[]).run()
    sm = SaveManager(tmp_path / "save.db")
    sm.open()
    sm.conn.execute("UPDATE profile SET credits = 5000")
    sm.close()
    io = ScriptedIO(["4", "bu 1", "eq 1", "une 1", "byu 1", "b", "8"])
    g = Game(io, tmp_path / "save.db", seed=3, missions=[])
    g.run()
    text = io.text()
    assert "Bought Ghost Proxy" in text and "Ghost Proxy equipped" in text and "unequipped" in text
    assert "Did you mean 'buy'?" in text

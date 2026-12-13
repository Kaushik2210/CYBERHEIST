"""High-contrast and colour-blind-safe themes, and the plain-text screen-reader mode."""
import re

from cyberheist.core.game import Game
from cyberheist.core.rng import GameRNG
from cyberheist.core.state import Settings, load_config
from cyberheist.interface import screens
from cyberheist.interface.theme import Theme
from cyberheist.interface.ui import UI, ScriptedIO
from cyberheist.missions.mission_runner import MissionContext

CFG = load_config()
BOX_CHARS = set("╔╗╚╝═║█░")


def test_the_colour_blind_theme_never_uses_red_or_green():
    t = Theme("colorblind", color=True)
    codes = {t.code(role) for role in ("primary", "dim", "accent", "ok", "warn", "danger", "critical", "info")}
    for code in codes:
        assert not re.search(r"\[(3[12]|9[12])m", code), code
    assert t.code("ok") != t.code("danger")


def test_the_high_contrast_theme_avoids_dim_grey_and_differs_from_the_default():
    t = Theme("contrast", color=True)
    assert "90m" not in t.code("muted") and t.code("primary") != Theme("green", color=True).code("primary")


def test_both_new_themes_are_valid_settings():
    for name in ("contrast", "colorblind"):
        assert Settings(CFG["defaults"], {"theme": name}).get("theme") == name
    assert Settings(CFG["defaults"], {"screen_reader": True}).get("screen_reader") is True
    assert Settings(CFG["defaults"], {"screen_reader": "yes"}).get("screen_reader") is False


def plain_ui():
    io = ScriptedIO()
    return UI(io, Theme(color=False, unicode=False), animations=False, plain=True), io


def test_plain_mode_writes_boxes_and_tables_as_readable_text():
    ui, io = plain_ui()
    ui.box("DEPTH 3 CLEARED", ["Score 570", "1. Cold Trail: Detection -25 right now."])
    ui.table(["#", "SCORE", "DEPTH"], [(1, "570", 4)])
    ui.rule()
    text = io.text()
    assert "DEPTH 3 CLEARED" in text and "Score 570" in text
    assert "#: 1, SCORE: 570, DEPTH: 4" in text
    assert not set(text) & BOX_CHARS and "+=" not in text and "|" not in text
    assert ui.bar(38, 100) == "38 percent"


def test_plain_mode_spells_out_the_status_line():
    ui, io = plain_ui()
    ctx = MissionContext(ui, GameRNG(1), CFG, max_ticks=120)
    ctx.objective, ctx.ticks, ctx.meter.level = "Crack the firewall", 12, 38
    ctx.hud()
    assert io.output[-1] == "Detection 38 percent, ELEVATED. Ticks 12 of 120. Goal: Crack the firewall."


def test_plain_mode_shows_the_name_instead_of_ascii_art():
    ui, io = plain_ui()
    screens.logo(ui)
    assert "CYBERHEIST: THE TERMINAL BREAK-IN" in io.text() and "___" not in io.text()


def test_turning_on_screen_reader_mode_in_settings_changes_the_whole_game(tmp_path):
    io = ScriptedIO(["Neo_01", "7", "9", "b", "3", "b", "8"])
    g = Game(io, tmp_path / "save.db", seed=3, missions=[])
    g.run()
    assert g.settings.get("screen_reader") is True and g.ui.plain
    after = io.text().split("Setting saved.")[-1]
    assert not set(after) & BOX_CHARS and "\x1b[" not in after
    assert "MISSION DATABASE" in after or "DAILY" in after or "daily" in after

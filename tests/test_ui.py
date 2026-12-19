"""Theme fallback, NO_COLOR, animation timing, menus and 80-column layout."""
from cyberheist.core.player import Player
from cyberheist.core.state import Settings, load_config
from cyberheist.interface import animations, screens
from cyberheist.interface.menus import Menu
from cyberheist.interface.theme import Theme
from cyberheist.interface.ui import UI, ScriptedIO, visible_len
from cyberheist.systems.inventory import Inventory
from cyberheist.systems.statistics import Statistics

CFG = load_config()


class TimedIO(ScriptedIO):
    """Adds up requested sleep time instead of sleeping."""

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.slept = 0.0

    def sleep(self, seconds):
        self.slept += seconds


def test_ascii_fallback_when_encoding_cannot_print_box_chars():
    class Ascii:
        encoding = "ascii"
    from cyberheist.interface.theme import supports_unicode
    assert not supports_unicode(Ascii())
    io = ScriptedIO()
    UI(io, Theme(unicode=False, color=False)).box("T", ["x"])
    assert io.output[0].startswith("+=") and all(ord(c) < 128 for c in io.text())


def test_no_color_env_disables_ansi(monkeypatch):
    monkeypatch.setenv("NO_COLOR", "1")
    assert Theme().paint("hi", "danger") == "hi"
    monkeypatch.delenv("NO_COLOR")
    assert Theme(color=True).paint("hi", "danger") != "hi"


def test_boot_is_skipped_when_animations_off_and_under_4s_when_on():
    off = TimedIO()
    animations.boot_sequence(UI(off, Theme(color=False), animations=False), 3.0)
    assert off.output == [] and off.slept == 0
    on = TimedIO()
    animations.boot_sequence(UI(on, Theme(color=False), animations=True), CFG["ui"]["boot_seconds"])
    assert 0 < on.slept < 4.0


def test_menu_accepts_numbers_labels_back_and_help():
    m = Menu("T", [("a", "ALPHA"), ("b2", "BETA")])
    assert m.resolve("1") == "a" and m.resolve("02") == "b2" and m.resolve("beta") == "b2"
    assert m.resolve("3") is None and m.resolve("zzz") is None
    io = ScriptedIO(["?", "9", "b"])
    assert m.choose(UI(io, Theme(color=False))) is None
    assert "Pick 1-2" in io.text()


def test_screens_fit_80_columns():
    io = ScriptedIO()
    ui = UI(io, Theme(color=False, unicode=True), animations=False)
    screens.logo(ui)
    screens.profile(ui, Player(alias="Abcdefghijklmnop", xp=12345, credits=999999), CFG,
                    Inventory(CFG["items"], 2))
    screens.statistics(ui, Statistics())
    assert max(visible_len(line) for line in io.output) <= 80


def test_mission_hud_fits_80_columns():
    from cyberheist.core.rng import GameRNG
    from cyberheist.missions.mission_runner import MissionContext
    io = ScriptedIO()
    ctx = MissionContext(UI(io, Theme(color=True, unicode=True), animations=False), GameRNG(1), CFG,
                         max_ticks=1000)
    ctx.objective = "A very long objective description that would never fit on one terminal line at all"
    ctx.ticks, ctx.meter.level = 999, 99.5
    ctx.hud()
    line = io.output[-1]
    assert visible_len(line) <= 80 and line.endswith("...") and "CRITICAL" in line


def test_network_routes_table_fits_80_columns():
    from cyberheist.challenges import network
    from cyberheist.core.rng import GameRNG
    worst = 0
    for seed in range(100):
        for target in ("DATABASE", "BACKUP"):
            m = network.generate(GameRNG(seed), target, hidden_nodes=2, locks=2)
            m.discovered = set(m.nodes)
            io = ScriptedIO()
            ui = UI(io, Theme(color=True, unicode=True), animations=False)
            ui.table(["#", "RISK", "RATING", "ROUTE"],
                     [(i + 1, r.risk, r.rating, network.route_label(r)) for i, r in enumerate(m.routes())])
            worst = max(worst, max(visible_len(line) for line in io.output))
    assert worst <= 80, worst


def test_version_is_consistent_everywhere(capsys):
    import re
    from pathlib import Path

    import pytest

    import tomllib

    from cyberheist import __version__, main
    root = Path(__file__).resolve().parent.parent
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    assert project["project"]["dynamic"] == ["version"]
    assert project["tool"]["setuptools"]["dynamic"]["version"] == {"attr": "cyberheist.__version__"}
    changelog = re.search(r"^## \[(\d[^\]]*)\]", (root / "CHANGELOG.md").read_text(encoding="utf-8"), re.M).group(1)
    assert __version__ == changelog
    with pytest.raises(SystemExit):
        main.parse_args(["--version"])
    assert capsys.readouterr().out.strip() == f"cyberheist {__version__}"


def test_settings_validation():
    s = Settings(CFG["defaults"], {"theme": "pink", "difficulty": "hard", "animation_speed": 99})
    assert s.get("theme") == "green" and s.get("difficulty") == "hard" and s.get("animation_speed") == 1.0


def test_readme_uses_full_urls_so_pypi_can_show_its_images_and_links():
    """PyPI shows the README without the repo's files, so relative paths break there."""
    import re
    from pathlib import Path
    text = (Path(__file__).resolve().parent.parent / "README.md").read_text(encoding="utf-8")
    targets = re.findall(r'<img[^>]+src="([^"]+)"', text) + re.findall(r"\]\(([^)\s]+)\)", text)
    relative = [t for t in targets if not t.startswith(("https://", "http://", "#", "mailto:"))]
    assert relative == [], relative
    assert any("raw.githubusercontent.com/Kaushik2210/CYBERHEIST/main/docs/demo.svg" in t for t in targets)

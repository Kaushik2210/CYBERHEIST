"""The once-per-update "what's new" box."""
import re

from cyberheist import __version__
from cyberheist.core.game import Game
from cyberheist.interface.ui import ScriptedIO
from cyberheist.systems import news


def text(io):
    return re.sub(r"\x1b\[[0-9;]*m", "", io.text())


def test_the_running_version_has_news_that_fits_a_box():
    assert news.NEWS.get(__version__), f"add a NEWS entry for {__version__} in cyberheist/systems/news.py"
    assert all(len(line) <= 74 for lines in news.NEWS.values() for line in lines)


def test_codes_and_ranges(monkeypatch):
    assert news.code("0.9.1") == 901 and news.code("1.2") == 10200 and news.code("2.0.10") == 20010
    monkeypatch.setattr(news, "NEWS", {"0.9.0": ["a"], "0.9.1": ["b"], "0.9.2": ["c", "d"], "1.0.0": ["e"]})
    assert news.since(900, "0.9.2") == ["c", "d", "b"]          # newest first, nothing already seen
    assert news.since(0, "0.9.2") == ["c", "d"]                 # an old save: only this version's
    assert news.since(902, "0.9.2") == []


def play(tmp_path, inputs):
    io = ScriptedIO(inputs)
    g = Game(io, tmp_path / "save.db", seed=1, missions=[])
    g.run()
    return g, text(io)


def test_new_players_see_nothing_and_returning_ones_see_it_once(tmp_path):
    g, out = play(tmp_path, ["Neo_01", "8"])
    assert f"NEW IN {__version__}" not in out and g.stats["seen_version"] == news.code(__version__)
    g = Game(ScriptedIO([]), tmp_path / "save.db", seed=1, missions=[])
    g.load()
    g.stats.values["seen_version"] = 0                          # as if the save came from an older version
    g.persist()
    g.save.close()
    _, out = play(tmp_path, ["8"])
    assert f"NEW IN {__version__}" in out and news.NEWS[__version__][0] in out and news.CHANGELOG in out
    _, out = play(tmp_path, ["8"])
    assert f"NEW IN {__version__}" not in out

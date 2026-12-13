"""--new-mission writes a starter mission file; --play-mission plays one file on its own."""
import tomllib

from cyberheist.core.game import Game
from cyberheist.interface.ui import ScriptedIO
from cyberheist.missions import loader, scaffold


def answers(*replies):
    queue = list(replies)
    asked = []

    def ask(question):
        asked.append(question)
        return queue.pop(0)
    return ask, asked


def test_a_starter_mission_is_valid_and_beatable_at_every_feel(tmp_path):
    for feel in ("easy", "normal", "hard"):
        text = scaffold.mission_toml(2, "Night Shift", ["network", "firewall", "cipher", "escape"], feel)
        data = tomllib.loads(text)
        assert loader.validate(data) == [], (feel, loader.validate(data))
        m = loader.parse_mission(data)
        assert m.mid == 2 and m.title == "Night Shift" and len(m.stages) == 4
        assert loader.playtest(m, range(3), ("easy",))["easy"] == (3, 3), feel
    easy = tomllib.loads(scaffold.mission_toml(2, "A", ["firewall"], "easy"))
    hard = tomllib.loads(scaffold.mission_toml(2, "A", ["firewall"], "hard"))
    assert easy["max_ticks"] > hard["max_ticks"] and easy["grace_ticks"] > hard["grace_ticks"]


def test_text_with_quotes_and_backslashes_survives_the_toml(tmp_path):
    title = 'The "Glass" Vault \\ part 2'
    data = tomllib.loads(scaffold.mission_toml(5, title, ["shell"], "normal"))
    assert data["title"] == title


def test_the_next_id_follows_every_existing_mission(tmp_path):
    user = tmp_path / "missions"
    assert scaffold.next_id([loader.BUNDLED_DIR, user]) == 2            # after the bundled Training Grid
    user.mkdir()
    (user / "07-x.toml").write_text(scaffold.mission_toml(7, "X", ["shell"], "normal"), encoding="utf-8")
    (user / "broken.toml").write_text("not = [valid", encoding="utf-8")
    assert scaffold.next_id([loader.BUNDLED_DIR, user]) == 8


def test_the_wizard_writes_a_checked_file_and_re_asks_bad_answers(tmp_path):
    ask, asked = answers("", "Rooftop Run", "network, laser, firewall", "firewall cipher escape", "brutal", "hard")
    out, lines = scaffold.wizard(ask, tmp_path / "missions", [loader.BUNDLED_DIR])
    assert out == tmp_path / "missions" / "02-rooftop-run.toml" and out.exists()
    m = loader.load_file(out)
    assert m.mid == 2 and [s["type"] for s in m.stages] == ["firewall", "cipher", "escape"]
    report = "\n".join(lines)
    assert "Unknown challenge: laser" in report and "Pick easy, normal or hard" in report
    assert "02 Rooftop Run" in report and "autopilot" in report
    assert sum("title" in q.lower() for q in asked) == 2                  # empty title asked again


def test_the_wizard_never_overwrites_a_file(tmp_path):
    folder = tmp_path / "missions"
    folder.mkdir()
    (folder / "02-same.toml").write_text("# mine\n", encoding="utf-8")
    ask, _ = answers("Same", "shell", "normal")
    out, _ = scaffold.wizard(ask, folder, [])
    assert out.name != "02-same.toml" and (folder / "02-same.toml").read_text() == "# mine\n"


def test_play_mission_plays_one_file_without_touching_progress(tmp_path):
    path = tmp_path / "02-test.toml"
    path.write_text(scaffold.mission_toml(2, "Solo Test", ["firewall", "escape"], "normal"), encoding="utf-8")
    io = ScriptedIO(["Neo_01", ""], autopilot=True)
    g = Game(io, tmp_path / "save.db", seed=3, missions=[])
    g.playtest_file(path)
    out = io.text()
    assert "PLAYTEST" in out and "SOLO TEST" in out.upper() and "Playtest complete" in out
    assert g.player.credits == 1000 and g.player.xp == 0 and g.progress == {}


def test_play_mission_reports_a_broken_file(tmp_path):
    bad = tmp_path / "bad.toml"
    bad.write_text("title = 5", encoding="utf-8")
    io = ScriptedIO(["Neo_01"], autopilot=True)
    Game(io, tmp_path / "save.db", seed=3, missions=[]).playtest_file(bad)
    assert "can't be played" in io.text() and "missing id" in io.text()

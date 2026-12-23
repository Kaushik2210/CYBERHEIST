"""Recorded runs (--replay) and the --doctor report."""
import json

from cyberheist import main
from cyberheist.core.game import Game
from cyberheist.interface.ui import ScriptedIO
from cyberheist.systems import recording


class Diver(ScriptedIO):
    """Autopilot for puzzles; takes perk 2 twice, then cashes out."""

    breaks = 0

    def read(self, prompt, auto=None):
        if "perk 1-3" in prompt:
            self.breaks += 1
            answer = "x" if self.breaks == 3 else "2"
            self.output.append(f"<{answer}>")
            return answer
        return super().read(prompt, auto)


def play(tmp_path, inputs, io_cls=ScriptedIO):
    io = io_cls(inputs, autopilot=True)
    g = Game(io, tmp_path / "save.db", seed=3, missions=[])
    g.run()
    return g, io


def test_a_gauntlet_run_is_recorded_and_replays_to_the_same_result(tmp_path):
    g, io = play(tmp_path, ["Neo_01", "3", "g", "8"], Diver)
    files = recording.list_runs(tmp_path / "replays")
    assert len(files) == 1
    data = json.loads(files[0].read_text(encoding="utf-8"))
    assert data["format"] == "cyberheist-replay" and data["kind"] == "gauntlet" and "2" in data["inputs"]
    out = ScriptedIO()
    summary = recording.replay(files[0], out)
    text = out.text()
    assert summary == data["summary"] and "REPLAY" in text and "GAUNTLET COMPLETE" not in text
    assert [line for line in io.output if line.startswith("DEPTH ")] == \
           [line for line in out.output if line.startswith("DEPTH ")]


def test_daily_and_mission_runs_replay_too(tmp_path):
    from cyberheist.missions.mission_runner import Mission
    m = Mission(1, "Rec Test", "Test", "x", "x", ["x"], [], [{"type": "firewall"}, {"type": "audit"}],
                20, 200, 400, 100, 100, "Done.", events=True)
    io = ScriptedIO(["Neo_01", "2", "3", "d", "8"], autopilot=True)
    Game(io, tmp_path / "save.db", seed=3, missions=[m]).run()
    runs = recording.list_runs(tmp_path / "replays")
    kinds = sorted(json.loads(f.read_text(encoding="utf-8"))["kind"] for f in runs)
    assert kinds == ["daily", "mission"]
    for f in runs:
        assert recording.replay(f, ScriptedIO()) == json.loads(f.read_text(encoding="utf-8"))["summary"]


def test_only_the_last_twenty_runs_are_kept(tmp_path):
    folder = tmp_path / "replays"
    for n in range(23):
        recording.save(folder, {"kind": "daily", "summary": {"n": n}}, stamp=f"2026-12-22-{n:04d}")
    runs = recording.list_runs(folder)
    assert len(runs) == 20 and json.loads(runs[-1].read_text())["summary"] == {"n": 22}


def test_replay_from_the_command_line_and_bad_files(tmp_path, capsys):
    play(tmp_path, ["Neo_01", "3", "g", "8"], Diver)
    save = str(tmp_path / "save.db")
    assert main.main(["--save-path", save, "--replay", "last", "--replay-speed", "0"]) == 0
    assert "Replay finished" in capsys.readouterr().out
    bad = tmp_path / "bad.json"
    bad.write_text("{nope", encoding="utf-8")
    assert main.main(["--save-path", save, "--replay", str(bad)]) == 1
    assert "can't be replayed" in capsys.readouterr().out
    empty = tmp_path / "empty"
    assert main.main(["--save-path", str(empty / "save.db"), "--replay", "last"]) == 1
    assert "No recorded runs yet" in capsys.readouterr().out


def test_doctor_reports_each_check(tmp_path, capsys):
    play(tmp_path, ["Neo_01", "8"])
    assert main.main(["--save-path", str(tmp_path / "save.db"), "--doctor"]) == 0
    out = capsys.readouterr().out
    for check in ("Python", "Terminal size", "Unicode", "Colour", "Save folder", "Save file", "Mission files",
                  "cyberheist 0."):
        assert check in out, check
    corrupt = tmp_path / "broken" / "save.db"
    corrupt.parent.mkdir()
    corrupt.write_bytes(b"not a database at all" * 50)
    assert main.main(["--save-path", str(corrupt), "--doctor"]) == 1
    assert "PROBLEM" in capsys.readouterr().out and corrupt.exists()        # doctor never moves the file


def test_second_daily_run_races_the_first_as_a_ghost(tmp_path):
    for _ in range(2):
        io = ScriptedIO(["Neo_01", "3", "d", "8"], autopilot=True)
        Game(io, tmp_path / "save.db", seed=3, missions=[]).run()
    data = [json.loads(f.read_text(encoding="utf-8")) for f in recording.list_runs(tmp_path / "replays")]
    assert len(data) == 2 and all(len(d["splits"]) == 6 and isinstance(d["score"], int) for d in data)
    out = io.text()
    assert "Ghost loaded" in out and out.count("Ghost: your best run finished stage") == 5
    best = recording.best_daily(tmp_path / "replays", data[0]["day"], data[0]["difficulty"])
    assert best["score"] == max(d["score"] for d in data)


def test_ghost_ignores_other_days_and_broken_files(tmp_path):
    folder = tmp_path / "replays"
    recording.save(folder, {"kind": "daily", "day": "2026-01-01", "difficulty": "normal", "splits": [1],
                            "score": 900, "inputs": [], "summary": {}}, stamp="a")
    (folder / "run-b.json").write_text("{broken", encoding="utf-8")
    assert recording.best_daily(folder, "2026-01-02", "normal") is None
    assert recording.best_daily(folder, "2026-01-01", "hard") is None
    assert recording.best_daily(folder, "2026-01-01", "normal")["score"] == 900

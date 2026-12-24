"""The replay library ('r') and main-menu shortcuts (d, g, w, t, r)."""
import re

from cyberheist.core.game import Game
from cyberheist.interface.ui import ScriptedIO
from cyberheist.systems import recording


class Diver(ScriptedIO):
    """Autopilot for puzzles; takes perk 2 twice, then cashes out (as in test_recordings)."""

    breaks = 0

    def read(self, prompt, auto=None):
        if "perk 1-3" in prompt:
            self.breaks += 1
            answer = "x" if self.breaks == 3 else "2"
            self.output.append(f"<{answer}>")
            return answer
        return super().read(prompt, auto)


def text(io):
    return re.sub(r"\x1b\[[0-9;]*m", "", io.text())


def test_g_at_the_main_menu_starts_a_gauntlet_and_r_replays_it(tmp_path):
    io = Diver(["Neo_01", "g", "8"], autopilot=True)              # no '3': the shortcut skips the database
    Game(io, tmp_path / "save.db", seed=3, missions=[]).run()
    runs = recording.list_runs(tmp_path / "replays")
    assert len(runs) == 1 and "MAIN MENU" in text(io)

    io = ScriptedIO(["r", "1", "", "8"])
    Game(io, tmp_path / "save.db", seed=3, missions=[]).run()
    out = text(io)
    assert "RECORDED RUNS (newest first)" in out and "Gauntlet seed" in out and "pts" in out
    assert "REPLAY" in out and "Replay finished. Nothing in your save changed." in out
    assert max(len(line) for line in out[out.index("RECORDED RUNS"):].splitlines()[:4]) <= 80


def test_an_empty_library_says_how_runs_get_there(tmp_path):
    io = ScriptedIO(["Neo_01", "3", "r", "b", "8"])
    Game(io, tmp_path / "save.db", seed=3, missions=[]).run()
    assert "No recorded runs yet." in text(io)


def test_a_bad_pick_asks_again(tmp_path):
    Game(Diver(["Neo_01", "g", "8"], autopilot=True), tmp_path / "save.db", seed=3, missions=[]).run()
    io = ScriptedIO(["r", "9", "b", "8"])
    Game(io, tmp_path / "save.db", seed=3, missions=[]).run()
    assert "Pick 1-1 (add 'slow' or 'fast'), 'k N' to keep one, or 'b'." in text(io)


def test_describe_reads_each_kind_and_survives_damage(tmp_path):
    folder = tmp_path / "replays"
    daily = recording.save(folder, {"kind": "daily", "day": "2026-12-23", "difficulty": "normal", "seed": 1,
                                    "inputs": [], "summary": {"success": True}, "score": 658},
                           stamp="2026-12-23-143000-000001")
    mission = recording.save(folder, {"kind": "mission", "difficulty": "hard", "seed": 2, "inputs": [],
                                      "mission": {"mid": 4, "title": "Cold Storage"}, "summary": {"success": False}},
                             stamp="2026-12-23-150500-000001")
    assert recording.describe(daily) == ("2026-12-23 14:30", "Daily 2026-12-23 NORMAL", "cleared, 658 pts")
    assert recording.describe(mission) == ("2026-12-23 15:05", "Mission 04 Cold Storage", "failed")
    broken = folder / "run-2026-12-24-090000-000001.json"
    broken.write_text("{not json", encoding="utf-8")
    assert recording.describe(broken) == ("2026-12-24 09:00", "(damaged file)", "-")


def test_shortcuts_dont_hide_the_menu_help(tmp_path):
    io = ScriptedIO(["Neo_01", "?", "8"])
    Game(io, tmp_path / "save.db", seed=3, missions=[]).run()
    assert "Shortcuts: d = daily" in text(io)


def test_a_speed_can_follow_the_number(tmp_path):
    Game(Diver(["Neo_01", "g", "8"], autopilot=True), tmp_path / "save.db", seed=3, missions=[]).run()
    io = ScriptedIO(["r", "1 warp", "1 fast", "", "8"])
    Game(io, tmp_path / "save.db", seed=3, missions=[]).run()
    out = text(io)
    assert "'2 slow' or '2 fast' sets the speed." in out and "(add 'slow' or 'fast')" in out
    assert "Replay finished." in out


def test_slow_types_letters_out(tmp_path, monkeypatch):
    seen = []
    monkeypatch.setattr(recording, "replay", lambda path, io, speed: seen.append(speed) or {})
    Game(Diver(["Neo_01", "g", "8"], autopilot=True), tmp_path / "save.db", seed=3, missions=[]).run()
    Game(ScriptedIO(["r", "1 slow", "", "8"]), tmp_path / "save.db", seed=3, missions=[]).run()
    from cyberheist.core.game import REPLAY_SPEEDS
    assert seen == [REPLAY_SPEEDS["slow"]]


def fake_runs(folder, n):
    for i in range(n):
        recording.save(folder, {"kind": "daily", "day": "2026-12-01", "difficulty": "normal", "seed": i,
                                "inputs": [], "summary": {"success": True}, "score": i},
                       stamp=f"2026-12-{1 + i // 24:02d}-{i % 24:02d}0000-000001")


def test_kept_runs_survive_pruning(tmp_path):
    folder = tmp_path / "replays"
    fake_runs(folder, 3)
    oldest = recording.list_runs(folder)[0]
    kept = recording.set_kept(oldest, True)
    assert recording.is_kept(kept) and not oldest.exists()
    fake_runs(folder, 30)                                        # well past KEEP
    runs = recording.list_runs(folder)
    assert kept in runs and len(runs) == recording.KEEP + 1
    assert recording.library(folder, 5)[-1] == kept and len(recording.library(folder, 5)) == 6
    back = recording.set_kept(kept, False)
    assert back.name.endswith("-000001.json") and not recording.is_kept(back)
    assert recording.set_kept(back, False) == back               # no change asked, none made


def test_k_keeps_a_run_from_the_library(tmp_path):
    Game(Diver(["Neo_01", "g", "8"], autopilot=True), tmp_path / "save.db", seed=3, missions=[]).run()
    io = ScriptedIO(["r", "k 1", "k 9", "b", "8"])
    Game(io, tmp_path / "save.db", seed=3, missions=[]).run()
    out = text(io)
    assert "Run 01 kept: it won't be deleted to make room." in out and "01*" in out
    assert "Pick 1-1" in out
    assert recording.is_kept(recording.list_runs(tmp_path / "replays")[0])
    io = ScriptedIO(["r", "k 1", "b", "8"])
    Game(io, tmp_path / "save.db", seed=3, missions=[]).run()
    assert "Run 01 is no longer kept" in text(io)
    assert not recording.is_kept(recording.list_runs(tmp_path / "replays")[0])

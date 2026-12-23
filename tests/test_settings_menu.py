"""Settings menu: turning Sound on plays a sample of the alarm."""
from cyberheist.core.game import Game
from cyberheist.core.state import Settings
from cyberheist.interface.ui import ScriptedIO

SOUND = str(Settings.KEYS.index("sound") + 1)


def test_turning_sound_on_rings_once(tmp_path):
    io = ScriptedIO(["Neo_01", "7", SOUND, "b", "8"])
    Game(io, tmp_path / "save.db", seed=1, missions=[]).run()
    assert io.bells == 1 and "That was the alarm sound." in io.text()


def test_turning_sound_off_is_silent(tmp_path):
    io = ScriptedIO(["Neo_01", "7", SOUND, SOUND, "b", "8"])
    Game(io, tmp_path / "save.db", seed=1, missions=[]).run()
    assert io.bells == 1                                   # only the first press turned it on

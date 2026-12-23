"""Statistics: challenge stats and the weak-spot tip."""


def test_challenge_stats_and_weak_spot():
    from cyberheist.systems.debrief import StageLog
    from cyberheist.systems.statistics import Statistics
    s = Statistics()
    assert s.challenge_rows() == [] and s.weak_spot() is None
    logs = ([StageLog("firewall", "x", ticks=10, wrong=1, cleared=True)] * 3
            + [StageLog("cipher", "x", ticks=20, wrong=3, cleared=False, hints=1)] * 2
            + [StageLog("cipher", "x", ticks=8, wrong=0, cleared=True)]
            + [StageLog("transit", "x")])           # unknown kinds are skipped
    s.record_stages(logs)
    rows = {r[0]: r for r in s.challenge_rows()}
    assert set(rows) == {"Firewall", "Cipher"}
    assert rows["Firewall"] == ("Firewall", "3", "100%", "10", "1.0", "0.0")
    assert rows["Cipher"] == ("Cipher", "3", "33%", "8", "2.0", "0.7")
    assert "Weak spot: Cipher" in s.weak_spot()
    again = Statistics(s.to_rows())                      # survives a save
    assert again.challenge_rows() == s.challenge_rows()


def test_profile_shows_challenge_stats_after_a_run(tmp_path):
    from cyberheist.core.game import Game
    from cyberheist.interface.ui import ScriptedIO
    io = ScriptedIO(["Neo_01", "3", "d", "5", "b", "8"], autopilot=True)
    Game(io, tmp_path / "save.db", seed=3, missions=[]).run()
    assert "CHALLENGE" in io.text() and "AVG TICKS" in io.text()

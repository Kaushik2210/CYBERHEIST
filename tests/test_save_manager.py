"""Save manager: round trips, corruption handling, migrations and transaction rollback."""
import json
import sqlite3

import pytest

from cyberheist.core.player import Player
from cyberheist.database.database import LATEST_VERSION, SCHEMA_PATH, SaveManager, SaveCorrupted, _split_sql


def open_save(path):
    sm = SaveManager(path)
    report = sm.open()
    return sm, report


def test_full_round_trip(tmp_path):
    sm, report = open_save(tmp_path / "s.db")
    assert report.created and sm.version() == LATEST_VERSION
    p = Player(alias="Neo_01", xp=900, credits=4321, reputation=40, missions_completed=2, last_seed=77)
    missions = {1: {"status": "completed", "attempts": 2, "clears": 1, "best_ticks": 12.0, "best_detection": 8.0,
                    "optional_done": ["tidy"], "checkpoint": None},
                2: {"status": "available", "attempts": 1, "clears": 0, "best_ticks": None, "best_detection": None,
                    "optional_done": [], "checkpoint": {"stage": 1, "seed": 9}}}
    inv = {"ghost_proxy": {"uses": 1, "equipped": 1}, "cipher_toolkit": {"uses": 4, "equipped": 0}}
    sm.save_all(p, missions, inv, {"first_breach": "2026-11-18"}, {"theme": "amber"}, {"missions_won": 3.0})
    sm.close()
    sm2, report2 = open_save(tmp_path / "s.db")
    assert not report2.created and report2.corrupt_backup is None
    assert sm2.load_profile().to_dict() == p.to_dict()
    assert sm2.load_missions() == {k: {**v, "mission_id": k} for k, v in missions.items()}
    assert sm2.load_inventory() == inv
    assert sm2.load_achievements() == {"first_breach": "2026-11-18"}
    assert sm2.load_settings() == {"theme": "amber"}
    assert sm2.load_statistics() == {"missions_won": 3.0}
    sm2.close()


def test_garbage_file_is_quarantined_not_overwritten(tmp_path):
    path = tmp_path / "save.db"
    path.write_bytes(b"not sqlite" * 300)
    sm, report = open_save(path)
    assert report.corrupt_backup is not None and report.corrupt_backup.read_bytes() == b"not sqlite" * 300
    assert report.created and sm.load_profile() is None
    sm.close()


def test_out_of_range_values_are_treated_as_corruption(tmp_path):
    path = tmp_path / "save.db"
    sm, _ = open_save(path)
    sm.save_profile(Player(alias="Neo_01"))
    sm.conn.execute("UPDATE profile SET credits = -50")
    sm.close()
    sm2, report = open_save(path)
    assert report.corrupt_backup is not None and "credits" in report.reason
    sm2.close()


def test_migrates_a_version_1_save_and_keeps_the_profile(tmp_path):
    path = tmp_path / "old.db"
    conn = sqlite3.connect(path)
    for stmt in _split_sql(SCHEMA_PATH.read_text(encoding="utf-8")):
        conn.execute(stmt)
    conn.execute("INSERT INTO schema_version VALUES (1)")
    conn.execute("INSERT INTO profile(id, alias, xp, credits) VALUES (1, 'Oldie', 500, 1500)")
    conn.commit()
    conn.close()
    sm, report = open_save(path)
    assert report.migrated_from == 1 and sm.version() == LATEST_VERSION == 6
    p = sm.load_profile()
    assert p.alias == "Oldie" and p.credits == 1500 and p.last_seed == 0      # column added by v2
    assert sm.record_score("daily-normal", 1, 10, 1, 1, "d") == (10, True)    # table added by v3
    sm.close()


def test_newer_save_version_is_refused_safely(tmp_path):
    path = tmp_path / "s.db"
    sm, _ = open_save(path)
    sm.conn.execute("UPDATE schema_version SET version = 99")
    sm.close()
    sm2, report = open_save(path)
    assert report.corrupt_backup is not None and "newer version" in report.reason
    sm2.close()


def test_transaction_rolls_back_on_error(tmp_path):
    sm, _ = open_save(tmp_path / "s.db")
    sm.save_profile(Player(alias="Before", credits=10))
    with pytest.raises(RuntimeError):
        with sm.transaction() as conn:
            conn.execute("UPDATE profile SET alias = 'During', credits = 999")
            raise RuntimeError("crash mid-save")
    p = sm.load_profile()
    assert p.alias == "Before" and p.credits == 10
    sm.close()


def test_reset_moves_the_old_save_aside(tmp_path):
    path = tmp_path / "s.db"
    sm, _ = open_save(path)
    sm.save_profile(Player(alias="Keepme"))
    backup = sm.reset_file()
    assert backup is not None and backup.exists() and sm.load_profile() is None
    sm.close()
    old = SaveManager(backup)
    old.open()
    assert old.load_profile().alias == "Keepme"
    old.close()


def test_validate_raises_on_bad_mission_rows(tmp_path):
    sm, _ = open_save(tmp_path / "s.db")
    sm.conn.execute("INSERT INTO mission_progress(mission_id, status) VALUES (3, 'weird')")
    with pytest.raises(SaveCorrupted):
        sm.validate()
    sm.close()


def test_a_version_3_save_keeps_its_scores_and_gains_depth(tmp_path):
    path = tmp_path / "save.db"
    sm = SaveManager(path)
    sm.open()
    sm.record_score("daily-v1-normal", 20261118, 900, 50, 20, "2026-11-18")
    sm.conn.execute("ALTER TABLE scores DROP COLUMN cleared")    # columns added after v3
    sm.conn.execute("ALTER TABLE scores DROP COLUMN build")
    sm.conn.execute("ALTER TABLE scores DROP COLUMN depth")
    sm.conn.execute("UPDATE schema_version SET version = 3")
    sm.close()
    sm = SaveManager(path)
    report = sm.open()
    assert report.migrated_from == 3 and report.corrupt_backup is None
    row = sm.load_scores("daily-v1-normal")[0]
    assert row["best"] == 900 and row["depth"] == 0
    sm.close()


# -- backups before upgrades, export and import ------------------------------------------
def make_v3_save(path):
    sm = SaveManager(path)
    sm.open()
    sm.conn.execute("INSERT INTO profile(id, alias, xp, credits) VALUES (1, 'Oldie', 500, 1500)")
    sm.record_score("daily-v1-normal", 20261118, 900, 50, 20, "2026-11-18")
    sm.conn.execute("ALTER TABLE scores DROP COLUMN cleared")    # columns added after v3
    sm.conn.execute("ALTER TABLE scores DROP COLUMN build")
    sm.conn.execute("ALTER TABLE scores DROP COLUMN depth")
    sm.conn.execute("UPDATE schema_version SET version = 3")
    sm.close()


def test_an_old_save_is_copied_before_it_is_upgraded(tmp_path):
    path = tmp_path / "save.db"
    make_v3_save(path)
    sm = SaveManager(path)
    report = sm.open()
    assert report.migrated_from == 3 and report.backup == tmp_path / "save.backup-v3.db"
    sm.close()
    old = sqlite3.connect(report.backup)
    assert old.execute("SELECT version FROM schema_version").fetchone()[0] == 3
    assert old.execute("SELECT alias FROM profile").fetchone()[0] == "Oldie"
    old.close()


def test_a_second_backup_never_overwrites_the_first(tmp_path):
    path = tmp_path / "save.db"
    make_v3_save(path)
    (tmp_path / "save.backup-v3.db").write_bytes(b"keep me")
    sm = SaveManager(path)
    report = sm.open()
    sm.close()
    assert (tmp_path / "save.backup-v3.db").read_bytes() == b"keep me"
    assert report.backup != tmp_path / "save.backup-v3.db" and report.backup.exists()


def test_new_and_current_saves_make_no_backup(tmp_path):
    sm = SaveManager(tmp_path / "save.db")
    assert sm.open().backup is None
    sm.close()
    sm = SaveManager(tmp_path / "save.db")
    assert sm.open().backup is None
    sm.close()
    assert list(tmp_path.iterdir()) == [tmp_path / "save.db"]


def test_export_then_import_moves_a_whole_profile(tmp_path):
    src = SaveManager(tmp_path / "a.db")
    src.open()
    src.conn.execute("INSERT INTO profile(id, alias, xp, credits) VALUES (1, 'Mover', 700, 4321)")
    src.record_score("gauntlet-v1-normal", 77, 1500, 30, 40, "2026-12-01", 6)
    data = src.export_data()
    src.close()
    assert data["format"] == "cyberheist-save" and data["schema"] == LATEST_VERSION
    dst = SaveManager(tmp_path / "b.db")
    dst.open()
    dst.import_data(json.loads(json.dumps(data)))
    assert dst.load_profile().alias == "Mover" and dst.load_profile().credits == 4321
    assert dst.load_top_scores("gauntlet-v1-normal")[0]["depth"] == 6
    dst.close()


def test_a_bad_import_changes_nothing(tmp_path):
    sm = SaveManager(tmp_path / "save.db")
    sm.open()
    sm.conn.execute("INSERT INTO profile(id, alias, credits) VALUES (1, 'Keeper', 50)")
    good = sm.export_data()
    broken = json.loads(json.dumps(good))
    broken["tables"]["profile"][0]["credits"] = -5
    for bad in (broken, {"format": "something-else"}, {**good, "schema": LATEST_VERSION + 1},
                {**good, "tables": {"profile": [{"alias": "X", "evil); DROP TABLE profile; --": 1}]}}):
        with pytest.raises(SaveCorrupted):
            sm.import_data(bad)
        assert sm.load_profile().alias == "Keeper"
    sm.close()


def test_export_and_import_from_the_command_line(tmp_path, capsys):
    from cyberheist import main
    a, b, out = tmp_path / "a.db", tmp_path / "b.db", tmp_path / "profile.json"
    sm = SaveManager(a)
    sm.open()
    sm.conn.execute("INSERT INTO profile(id, alias, credits) VALUES (1, 'Mover', 4321)")
    sm.close()
    assert main.main(["--save-path", str(a), "--export-save", str(out)]) == 0
    assert "Exported" in capsys.readouterr().out and json.loads(out.read_text())["format"] == "cyberheist-save"
    sm = SaveManager(b)
    sm.open()
    sm.conn.execute("INSERT INTO profile(id, alias, credits) VALUES (1, 'Replaced', 1)")
    sm.close()
    assert main.main(["--save-path", str(b), "--import-save", str(out)]) == 0
    msg = capsys.readouterr().out
    assert "Imported Mover" in msg and "before-import" in msg
    sm = SaveManager(b)
    sm.open()
    assert sm.load_profile().alias == "Mover"
    sm.close()
    kept = next(tmp_path.glob("b.before-import-*.db"))
    old = sqlite3.connect(kept)
    assert old.execute("SELECT alias FROM profile").fetchone()[0] == "Replaced"
    old.close()


def test_a_broken_import_file_leaves_the_save_alone(tmp_path, capsys):
    from cyberheist import main
    save, bad = tmp_path / "s.db", tmp_path / "bad.json"
    sm = SaveManager(save)
    sm.open()
    sm.conn.execute("INSERT INTO profile(id, alias, credits) VALUES (1, 'Safe', 7)")
    sm.close()
    for content in ("not json at all", '{"format": "nope"}'):
        bad.write_text(content, encoding="utf-8")
        assert main.main(["--save-path", str(save), "--import-save", str(bad)]) == 1
        assert "Import failed" in capsys.readouterr().out
    assert not list(tmp_path.glob("*.before-import-*"))
    sm = SaveManager(save)
    sm.open()
    assert sm.load_profile().alias == "Safe"
    sm.close()
    assert main.main(["--save-path", str(save), "--import-save", str(tmp_path / "missing.json")]) == 1


def test_the_game_says_when_it_backed_up_an_old_save(tmp_path):
    from cyberheist.core.game import Game
    from cyberheist.interface.ui import ScriptedIO
    path = tmp_path / "save.db"
    make_v3_save(path)
    io = ScriptedIO(["8"])
    Game(io, path, seed=1, missions=[]).run()
    assert "save.backup-v3.db" in io.text() and "older version" in io.text()

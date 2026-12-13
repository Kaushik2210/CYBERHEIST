"""The one-file download: the whole game in a single cyberheist.pyz run with `python cyberheist.pyz`."""
import os
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import build_pyz  # noqa: E402

from cyberheist import __version__  # noqa: E402


@pytest.fixture(scope="module")
def pyz(tmp_path_factory):
    return build_pyz.build(tmp_path_factory.mktemp("dist") / "cyberheist.pyz")


def run(pyz, args, cwd, stdin=""):
    """Run the archive in a fresh interpreter from an empty folder, so nothing outside it is importable."""
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONHOME")}
    env.update(PYTHONIOENCODING="utf-8", NO_COLOR="1")
    return subprocess.run([sys.executable, "-I", str(pyz), *args], cwd=cwd, input=stdin, env=env,
                          capture_output=True, text=True, encoding="utf-8", timeout=120)


def test_the_archive_holds_only_the_game_and_its_data(pyz):
    names = zipfile.ZipFile(pyz).namelist()
    assert "__main__.py" in names
    for needed in ("cyberheist/config/settings.json", "cyberheist/database/schema.sql",
                   "cyberheist/missions/campaign/01-training.toml", "cyberheist/main.py"):
        assert needed in names
    assert not [n for n in names if "__pycache__" in n or n.endswith(".pyc") or n.startswith("tests/")]
    assert {n.split("/")[0] for n in names} == {"__main__.py", "cyberheist"}
    assert pyz.stat().st_size < 300_000


def test_it_reports_its_version(pyz, tmp_path):
    out = run(pyz, ["--version"], tmp_path)
    assert out.returncode == 0 and out.stdout.strip() == f"cyberheist {__version__}"


def test_it_finds_the_bundled_training_mission_inside_itself(pyz, tmp_path):
    out = run(pyz, ["--check-missions"], tmp_path)
    assert out.returncode == 0, out.stdout + out.stderr
    assert "Training Grid" in out.stdout and "TOO HARD" not in out.stdout


def test_a_game_runs_and_saves_from_the_archive(pyz, tmp_path):
    save = tmp_path / "save.db"
    out = run(pyz, ["--save-path", str(save), "--seed", "4"], tmp_path, "Zip_User\n3\nb\n8\n")
    assert out.returncode == 0, out.stderr
    assert "Identity Zip_User registered" in out.stdout and "Training Grid" in out.stdout
    assert "glitched" not in out.stdout and save.exists()
    again = run(pyz, ["--save-path", str(save)], tmp_path, "8\n")
    assert "Welcome back, Zip_User." in again.stdout


def test_its_code_really_loads_from_inside_the_archive(pyz, tmp_path):
    probe = ("import sys; sys.path.insert(0, sys.argv[1]); "
             "import cyberheist.core.state as s, cyberheist.missions.loader as l; "
             "print(s.__file__); print(len(s.load_config()['items'])); "
             "print([m.title for m in l.load_dirs(l.BUNDLED_DIR).missions])")
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONHOME")}
    out = subprocess.run([sys.executable, "-I", "-c", probe, str(pyz)], cwd=tmp_path, env=env,
                         capture_output=True, text=True, timeout=60)
    lines = out.stdout.split("\n")
    assert out.returncode == 0, out.stderr
    assert "cyberheist.pyz" in lines[0] and lines[1] == "7" and lines[2] == "['Training Grid']"


def test_release_notes_come_from_the_matching_changelog_section():
    import release_notes
    log = ("# Changelog\n\n## [0.4.0] - 2026-12-12\n\n### Added\n- New thing.\n\n"
           "## [0.3.0] - 2026-12-01\n\n- Old thing.\n\n[0.4.0]: https://x\n")
    text = release_notes.notes("0.4.0", log)
    assert text.startswith("### Added\n- New thing.") and "Old thing" not in text and "[0.4.0]:" not in text
    assert "pipx install cyberheist" in text and "cyberheist.pyz" in text
    assert "Old thing." in release_notes.notes("0.3.0", log) and "https://x" not in release_notes.notes("0.3.0", log)
    with pytest.raises(ValueError):
        release_notes.notes("9.9.9", log)
    assert "Gauntlet" in release_notes.notes("0.3.0") or "gauntlet" in release_notes.notes("0.3.0")

"""The Scoop manifest attached to releases."""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import scoop_manifest  # noqa: E402


def test_manifest_points_at_the_release_and_hashes_the_file(tmp_path):
    pyz = tmp_path / "cyberheist.pyz"
    pyz.write_bytes(b"not really a zip")
    m = scoop_manifest.manifest("1.2.3", pyz)
    assert m["url"].endswith("/releases/download/v1.2.3/cyberheist.pyz")
    assert m["hash"] == hashlib.sha256(b"not really a zip").hexdigest()
    assert m["depends"] == "python" and m["bin"] == "cyberheist.cmd"
    assert "cyberheist.pyz" in m["pre_install"]


def test_command_line_writes_json_and_strips_the_v(tmp_path):
    pyz = tmp_path / "cyberheist.pyz"
    pyz.write_bytes(b"x")
    subprocess.run([sys.executable, str(ROOT / "tools" / "scoop_manifest.py"), "v0.7.0", str(pyz)], check=True,
                   capture_output=True)
    assert json.loads((tmp_path / "cyberheist.json").read_text(encoding="utf-8"))["version"] == "0.7.0"

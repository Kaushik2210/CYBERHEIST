"""Build cyberheist.pyz: the whole game in one file, run with `python cyberheist.pyz`.

Uses only the standard library's zipapp. Usage: python tools/build_pyz.py [output path]
(default dist/cyberheist.pyz).
"""
from __future__ import annotations

import shutil
import sys
import tempfile
import zipapp
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def build(target: Path | str = ROOT / "dist" / "cyberheist.pyz") -> Path:
    """Write the archive to ``target`` and return its path."""
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copytree(ROOT / "cyberheist", Path(tmp) / "cyberheist",
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".gitkeep"))
        zipapp.create_archive(tmp, target, interpreter="/usr/bin/env python3",
                              main="cyberheist.main:main", compressed=True)
    return target


if __name__ == "__main__":
    out = build(*sys.argv[1:2])
    print(f"Built {out} ({out.stat().st_size // 1024} KB)")

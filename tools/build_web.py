"""Build the browser version: the pages in web/ plus the game as cyberheist.zip.

The result is a static site (it runs the game with Pyodide, in the player's browser).
Usage: python tools/build_web.py [output folder] (default build/web).
"""
from __future__ import annotations

import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKIP = {"__pycache__", ".gitkeep"}


def build(target: Path | str = ROOT / "build" / "web") -> Path:
    """Write the site to ``target`` and return its path."""
    target = Path(target)
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(ROOT / "web", target)
    with zipfile.ZipFile(target / "cyberheist.zip", "w", zipfile.ZIP_DEFLATED) as zf:
        for path in sorted((ROOT / "cyberheist").rglob("*")):
            if path.is_file() and not SKIP & set(path.parts) and path.suffix != ".pyc":
                zf.write(path, path.relative_to(ROOT).as_posix())
    (target / ".nojekyll").write_text("", encoding="utf-8")
    return target


if __name__ == "__main__":
    out = build(*sys.argv[1:2])
    size = sum(p.stat().st_size for p in out.rglob("*") if p.is_file())
    print(f"Built {out} ({size // 1024} KB)")

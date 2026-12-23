"""Build the browser version: the pages in web/ plus the game as cyberheist.zip.

The result is a static site (it runs the game with Pyodide, in the player's browser).
Usage: python tools/build_web.py [output folder] (default build/web).
"""
from __future__ import annotations

import shutil
import struct
import sys
import zipfile
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKIP = {"__pycache__", ".gitkeep"}


BG, FG = (5, 10, 6), (57, 226, 122)
# The ">_" prompt mark, as line segments on a 16 x 16 grid (the same shape as the favicon).
STROKES = [((3, 5), (6, 8)), ((6, 8), (3, 11)), ((8, 11), (13, 11))]


def _near(px: float, py: float, a: tuple[float, float], b: tuple[float, float], width: float) -> bool:
    (ax, ay), (bx, by) = a, b
    dx, dy = bx - ax, by - ay
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return (px - ax - t * dx) ** 2 + (py - ay - t * dy) ** 2 <= (width / 2) ** 2


def icon_png(size: int) -> bytes:
    """The app icon as a PNG: a green ">_" on the game's dark background."""
    rows = []
    for y in range(size):
        row = bytearray(b"\0")
        for x in range(size):
            gx, gy = (x + 0.5) * 16 / size, (y + 0.5) * 16 / size
            row += bytes(FG if any(_near(gx, gy, a, b, 1.6) for a, b in STROKES) else BG)
        rows.append(bytes(row))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(b"".join(rows), 9)) + chunk(b"IEND", b""))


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
    for size in (192, 512):
        (target / f"icon-{size}.png").write_bytes(icon_png(size))
    (target / ".nojekyll").write_text("", encoding="utf-8")
    return target


if __name__ == "__main__":
    out = build(*sys.argv[1:2])
    size = sum(p.stat().st_size for p in out.rglob("*") if p.is_file())
    print(f"Built {out} ({size // 1024} KB)")

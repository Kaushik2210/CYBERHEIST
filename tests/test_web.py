"""The browser build: the site has its pages and the whole game, and nothing else."""
from __future__ import annotations

import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import build_web  # noqa: E402


def test_site_has_the_pages_and_the_game(tmp_path):
    out = build_web.build(tmp_path / "site")
    for name in ("index.html", "style.css", "app.js", "worker.js", "sw.js", "cyberheist.zip", ".nojekyll",
                 "manifest.webmanifest", "icon-192.png", "icon-512.png"):
        assert (out / name).is_file(), name
    names = zipfile.ZipFile(out / "cyberheist.zip").namelist()
    package = {p.relative_to(ROOT).as_posix() for p in (ROOT / "cyberheist").rglob("*")
               if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc" and p.name != ".gitkeep"}
    assert set(names) == package
    assert "cyberheist/main.py" in names and "cyberheist/config/settings.json" in names


def test_pages_load_pinned_and_checked_scripts():
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    for tag in re.findall(r"<(?:script|link)[^>]+https://[^>]+>", html):
        assert "@" in tag and "integrity=" in tag, tag        # pinned version and subresource integrity
    assert re.search(r"pyodide/v\d+\.\d+\.\d+/full/", (ROOT / "web" / "worker.js").read_text(encoding="utf-8"))


def test_worker_resets_the_flag_before_saying_it_waits():
    js = (ROOT / "web" / "worker.js").read_text(encoding="utf-8")
    assert js.index("Atomics.store(control, 0, 0)") < js.index('post("waiting")') < js.index("Atomics.wait")


def test_icons_are_real_pngs_of_the_right_size(tmp_path):
    import struct
    for size in (192, 512):
        png = build_web.icon_png(size)
        assert png[:8] == b"\x89PNG\r\n\x1a\n" and struct.unpack(">II", png[16:24]) == (size, size)


def test_manifest_points_at_the_built_icons(tmp_path):
    import json
    out = build_web.build(tmp_path / "site")
    manifest = json.loads((out / "manifest.webmanifest").read_text(encoding="utf-8"))
    assert manifest["start_url"] == "./" and all((out / i["src"]).is_file() for i in manifest["icons"])


def test_page_links_only_open_known_runs():
    js = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    assert '/^[1-9]\\d{0,8}$/.test(seed)' in js and '/^\\d{4}-\\d{2}-\\d{2}$/.test(daily)' in js
    worker = (ROOT / "web" / "worker.js").read_text(encoding="utf-8")
    assert 'path.startsWith(HOME + "/upload/")' in worker       # uploads can't overwrite the save folder

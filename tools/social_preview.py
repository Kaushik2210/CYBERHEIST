"""Make docs/social-preview.png, the 1280x640 image GitHub shows when the repo is shared.

Usage: python tools/social_preview.py [path to chrome]
Writes docs/social-preview.html and, using Chrome in headless mode, renders it to PNG.
Upload the PNG under the repository's Settings -> General -> Social preview.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from cyberheist.interface.screens import LOGO, SUBTITLE  # noqa: E402

CHROME_PATHS = [r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
                "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                "google-chrome", "chromium", "chromium-browser"]


def page() -> str:
    """The preview card as a standalone HTML page sized 1280x640."""
    logo = escape("\n".join(LOGO))
    return f"""<!doctype html>
<html><head><meta charset="utf-8"><style>
  html, body {{ margin: 0; width: 1280px; height: 640px; background: #0b0f14; overflow: hidden; }}
  body {{ display: flex; flex-direction: column; justify-content: center; align-items: center;
         font-family: "Cascadia Mono", Consolas, "DejaVu Sans Mono", Menlo, monospace; color: #c9d1d9; }}
  pre {{ color: #3fff8b; font-size: 30px; line-height: 1.05; margin: 0 0 18px;
        text-shadow: 0 0 18px rgba(63, 255, 139, .35); }}
  .sub {{ color: #f0f6fc; font-size: 30px; letter-spacing: 6px; margin-bottom: 34px; }}
  .tag {{ color: #8b949e; font-size: 22px; margin-bottom: 44px; }}
  .cmd {{ background: #161b22; border: 1px solid #30363d; border-radius: 10px; padding: 14px 26px;
         font-size: 26px; color: #ffd866; }}
  .cmd span {{ color: #6e7681; }}
  .foot {{ position: absolute; bottom: 26px; font-size: 18px; color: #6e7681; }}
</style></head><body>
<pre>{logo}</pre>
<div class="sub">{escape(SUBTITLE)}</div>
<div class="tag">A terminal puzzle game: firewalls, ciphers, networks and a daily challenge</div>
<div class="cmd"><span>$</span> pipx install cyberheist</div>
<div class="foot">Python 3.11+ &middot; standard library only &middot; Windows, macOS, Linux</div>
</body></html>
"""


def find_chrome(explicit: str | None = None) -> str | None:
    for candidate in ([explicit] if explicit else []) + CHROME_PATHS:
        if candidate and (Path(candidate).exists() or shutil.which(candidate)):
            return candidate
    return None


def build(chrome: str | None = None) -> Path:
    html = ROOT / "docs" / "social-preview.html"
    html.write_text(page(), encoding="utf-8")
    out = ROOT / "docs" / "social-preview.png"
    exe = find_chrome(chrome)
    if exe is None:
        raise SystemExit(f"Chrome not found. Open {html} in a browser at 1280x640 and screenshot it.")
    with tempfile.TemporaryDirectory() as profile:
        subprocess.run([exe, "--headless=new", "--disable-gpu", "--hide-scrollbars", f"--user-data-dir={profile}",
                        "--window-size=1280,640", f"--screenshot={out}", html.as_uri()],
                       check=True, capture_output=True, timeout=60)
    return out


if __name__ == "__main__":
    path = build(*sys.argv[1:2])
    print(f"Wrote {path} ({path.stat().st_size // 1024} KB)")

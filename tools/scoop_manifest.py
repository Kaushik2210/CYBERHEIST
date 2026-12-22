"""Write a Scoop manifest for a built cyberheist.pyz (attached to each GitHub release).

Usage: python tools/scoop_manifest.py VERSION PYZ [OUTPUT]   (default output: next to the pyz)
Install with: scoop install https://github.com/Kaushik2210/CYBERHEIST/releases/latest/download/cyberheist.json
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

REPO = "https://github.com/Kaushik2210/CYBERHEIST"


def manifest(version: str, pyz: Path) -> dict[str, object]:
    """The manifest as a dict: download the pyz, add a cyberheist command that runs it with Python."""
    digest = hashlib.sha256(Path(pyz).read_bytes()).hexdigest()
    return {
        "version": version,
        "description": "A cyberpunk terminal puzzle game: fictional networks, real puzzles.",
        "homepage": REPO,
        "license": "MIT",
        "depends": "python",
        "url": f"{REPO}/releases/download/v{version}/cyberheist.pyz",
        "hash": digest,
        "pre_install": "Set-Content -Path \"$dir\\cyberheist.cmd\" -Value '@python \"%~dp0cyberheist.pyz\" %*'"
                       " -Encoding ascii",
        "bin": "cyberheist.cmd",
        "checkver": {"github": REPO},
        "autoupdate": {"url": f"{REPO}/releases/download/v$version/cyberheist.pyz"},
    }


if __name__ == "__main__":
    version, pyz = sys.argv[1], Path(sys.argv[2])
    out = Path(sys.argv[3]) if len(sys.argv) > 3 else pyz.with_name("cyberheist.json")
    out.write_text(json.dumps(manifest(version.lstrip("v"), pyz), indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {out}")

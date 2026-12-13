"""Print the GitHub release notes for a version: its CHANGELOG section plus install lines.

Usage: python tools/release_notes.py 0.4.0
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO = "https://github.com/Kaushik2210/CYBERHEIST"


def notes(version: str, changelog: str | None = None) -> str:
    """The notes for ``version``. Raises ValueError if the changelog has no section for it."""
    text = changelog if changelog is not None else (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    match = re.search(rf"^## \[{re.escape(version)}\][^\n]*\n(.*?)(?=^## \[|^\[[^\]]+\]: |\Z)", text, re.M | re.S)
    if not match or not match.group(1).strip():
        raise ValueError(f"CHANGELOG.md has no section for {version}")
    return f"""{match.group(1).strip()}

### Install

```bash
pipx install cyberheist
```

No pip? Download `cyberheist.pyz` below and run `python cyberheist.pyz` (Python 3.11 or newer).

Full history: [CHANGELOG.md]({REPO}/blob/main/CHANGELOG.md)
"""


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python tools/release_notes.py VERSION")
    sys.stdout.write(notes(sys.argv[1].removeprefix("v")))

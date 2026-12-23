"""Check that CHANGELOG.md has a dated, non-empty section for a version, with its compare link.

The release workflow runs this on a tag, so a version can't ship without its notes:
    python tools/check_changelog.py 0.9.0
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

CHANGELOG = Path(__file__).resolve().parent.parent / "CHANGELOG.md"


def problems(text: str, version: str) -> list[str]:
    """What's wrong with the changelog for ``version``; empty when it's ready to release."""
    found: list[str] = []
    v = re.escape(version)
    head = re.search(rf"^## \[{v}\](.*)$", text, re.MULTILINE)
    if head is None:
        return [f"there's no '## [{version}] - YYYY-MM-DD' section"]
    if not re.fullmatch(r" - \d{4}-\d{2}-\d{2}\s*", head.group(1)):
        found.append(f"the [{version}] heading needs a date: '## [{version}] - YYYY-MM-DD'")
    rest = text[head.end():]
    nxt = re.search(r"^## \[", rest, re.MULTILINE)
    body = rest[:nxt.start()] if nxt else rest
    if not re.search(r"^\s*[-*] \S", body, re.MULTILINE):
        found.append(f"the [{version}] section has no entries")
    if not re.search(rf"^\[{v}\]: https://\S+$", text, re.MULTILINE):
        found.append(f"there's no '[{version}]: URL' link at the bottom")
    return found


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("usage: check_changelog.py VERSION")
        return 2
    version = argv[0].removeprefix("v")
    found = problems(CHANGELOG.read_text(encoding="utf-8"), version)
    for problem in found:
        print(f"CHANGELOG.md: {problem}")
    if not found:
        print(f"CHANGELOG.md has notes for {version}.")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

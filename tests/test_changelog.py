"""tools/check_changelog.py: a release needs a dated, filled-in changelog section and its link."""
import importlib.util
from pathlib import Path

import cyberheist

TOOL = Path(__file__).parent.parent / "tools" / "check_changelog.py"
spec = importlib.util.spec_from_file_location("check_changelog", TOOL)
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)

GOOD = """# Changelog

## [Unreleased]

## [1.2.0] - 2027-01-05

### Added
- A thing.

## [1.1.0] - 2026-12-01

### Fixed
- Another thing.

[Unreleased]: https://example.com/compare/v1.2.0...HEAD
[1.2.0]: https://example.com/releases/tag/v1.2.0
[1.1.0]: https://example.com/releases/tag/v1.1.0
"""


def test_a_ready_section_passes():
    assert check.problems(GOOD, "1.2.0") == []
    assert check.problems(GOOD, "1.1.0") == []


def test_missing_section():
    assert check.problems(GOOD, "1.3.0") == ["there's no '## [1.3.0] - YYYY-MM-DD' section"]


def test_undated_empty_and_unlinked():
    text = GOOD.replace("## [1.2.0] - 2027-01-05", "## [1.2.0]").replace("- A thing.", "")
    text = text.replace("[1.2.0]: https://example.com/releases/tag/v1.2.0\n", "")
    found = check.problems(text, "1.2.0")
    assert len(found) == 3 and "needs a date" in found[0] and "no entries" in found[1] and "link" in found[2]


def test_the_current_version_has_notes():
    text = (Path(__file__).parent.parent / "CHANGELOG.md").read_text(encoding="utf-8")
    assert check.problems(text, cyberheist.__version__) == []


def test_main_strips_the_tag_prefix(capsys):
    assert check.main(["v" + cyberheist.__version__]) == 0
    assert check.main([]) == 2

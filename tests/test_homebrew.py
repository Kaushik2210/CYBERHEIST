"""The Homebrew formula points at the PyPI source release with the right checksum."""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import homebrew_formula  # noqa: E402


def test_formula_names_the_sdist_and_its_hash(tmp_path):
    sdist = tmp_path / "cyberheist-1.2.3.tar.gz"
    sdist.write_bytes(b"pretend source release")
    rb = homebrew_formula.formula("1.2.3", sdist)
    assert 'url "https://files.pythonhosted.org/packages/source/c/cyberheist/cyberheist-1.2.3.tar.gz"' in rb
    assert f'sha256 "{hashlib.sha256(b"pretend source release").hexdigest()}"' in rb
    assert "class Cyberheist < Formula" in rb and "virtualenv_install_with_resources" in rb
    assert '#{bin}/cyberheist --version' in rb
    desc = rb.split('desc "')[1].split('"')[0]
    assert len(desc) < 80 and not desc.lower().startswith(("a ", "an ", "the ")) and "cyberheist" not in desc.lower()

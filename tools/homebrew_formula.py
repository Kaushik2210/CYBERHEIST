"""Write a Homebrew formula for a released cyberheist sdist (attached to each GitHub release).

Usage: python tools/homebrew_formula.py VERSION SDIST [OUTPUT]   (default output: next to the sdist)
The formula installs the PyPI source release into its own virtualenv. Put it in a tap repository
named homebrew-cyberheist (as Formula/cyberheist.rb), then: brew install Kaushik2210/cyberheist/cyberheist
"""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path

REPO = "https://github.com/Kaushik2210/CYBERHEIST"
PYTHON = "python@3.13"


def sdist_url(version: str) -> str:
    """PyPI's stable address for a source release."""
    return f"https://files.pythonhosted.org/packages/source/c/cyberheist/cyberheist-{version}.tar.gz"


def formula(version: str, sdist: Path) -> str:
    """The formula's Ruby source."""
    digest = hashlib.sha256(Path(sdist).read_bytes()).hexdigest()
    return f'''class Cyberheist < Formula
  include Language::Python::Virtualenv

  desc "Terminal puzzle game set in a fictional cyberpunk city"
  homepage "{REPO}"
  url "{sdist_url(version)}"
  sha256 "{digest}"
  license "MIT"

  depends_on "{PYTHON}"

  def install
    virtualenv_install_with_resources
  end

  test do
    assert_match version.to_s, shell_output("#{{bin}}/cyberheist --version")
  end
end
'''


if __name__ == "__main__":
    version, sdist = sys.argv[1].lstrip("v"), Path(sys.argv[2])
    out = Path(sys.argv[3]) if len(sys.argv) > 3 else sdist.with_name("cyberheist.rb")
    out.write_text(formula(version, sdist), encoding="utf-8")
    print(f"Wrote {out}")

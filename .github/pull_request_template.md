## What this changes

<!-- A sentence or two: what changes for players or contributors, and why. -->

## Checklist

- [ ] `python -m pytest -q` passes (CI also runs it with `CYBERHEIST_FULL_TESTS=1`)
- [ ] `ruff check cyberheist tests tools` and `mypy` pass
- [ ] New or changed behaviour has tests
- [ ] If puzzle generation changed: `DAILY_VERSION` or `GAUNTLET_VERSION` is bumped
- [ ] Screens still fit 80 columns
- [ ] `CHANGELOG.md` has an entry under "Unreleased"

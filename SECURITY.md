# Security

CYBERHEIST is an offline game. It makes no network connections, and everything in it,
from networks to passwords, is generated game data. It reads and writes only its own save
file, settings, recorded runs and mission files under `~/.cyberheist/` (or the path you
give with `--save-path`).

## Supported versions

Only the latest release gets fixes. Upgrade with `pipx upgrade cyberheist`, or download the
newest `cyberheist.pyz` from the
[releases page](https://github.com/Kaushik2210/CYBERHEIST/releases/latest).

## Reporting a problem

Please report security problems privately through
[GitHub's private reporting](https://github.com/Kaushik2210/CYBERHEIST/security/advisories/new),
not as a public issue. Include the version (`cyberheist --version`) and steps to
reproduce. You should hear back within a week.

Things worth reporting include a crafted save file, mission file or recorded run that
makes the game read or write outside its own files, or run code.

## Checking a download

Release files are built by GitHub Actions and carry signed build provenance. To check
that a `cyberheist.pyz` you downloaded was built from this repository:

```bash
gh attestation verify cyberheist.pyz --repo Kaushik2210/CYBERHEIST
```

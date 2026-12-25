# Changelog

All notable changes to CYBERHEIST are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added
- **Streak shields:** every seven days of daily streak earns a shield (up to two held).
  Each one covers a missed day, so the streak survives when you come back. The login
  briefing says when a shield will be used, and `d cal` shows how many you hold.
- **Training bests in the profile:** HACKER PROFILE has a table of your fastest training
  clear for each challenge on each difficulty.
- **Three achievements:** Iron Habit (a 30-day daily streak), Second Wind (save a daily
  streak with a shield) and Drill Sergeant (a training best in every challenge type).

### Fixed
- HACKER PROFILE showed a broken daily streak as if it were still going. It now shows 0
  once the streak has lapsed, and lists the streak shields you hold.

## [0.9.2] - 2026-12-25

### Added
- **Daily form:** after a daily, a line compares your score with your average over the
  last 28 days (once you have played three of them).
- **What's new:** after an update, a returning player sees a short box of what changed
  since they last played, once.
- **Training bests:** the training range and weak-spot drills keep your fastest clear of
  each challenge per difficulty. TRAINING RANGE shows it beside each drill, and a faster
  clear announces a new best.
- **Gauntlet rank:** after a gauntlet run, once you've played three seeds on a difficulty,
  a line says where the score ranks, e.g. "That score ranks #3 of your 14 gauntlet seeds."
- **Next daily countdown:** after a daily, the game says how long until the next one
  unlocks at midnight, local time.
- **Keep a run:** `k 2` in the replay library keeps run 2, so it's never deleted to make
  room for new recordings (only the newest 20 are stored). Kept runs are marked `*` and
  always listed; `k 2` again stops keeping it.
- **Replay speed:** in the replay library, `2 slow` or `2 fast` picks how fast the run plays.

## [0.9.1] - 2026-12-24

### Added
- **Replay library:** `r` in MISSION DATABASE lists your ten newest recorded runs and plays
  the one you pick, without leaving the game.
- **Weekly log:** `w log` lists your last eight weekly gauntlets: the twist each week and
  your best depth and score.
- **Calendar averages:** `d cal` has an AVG column per week and says whether this week's
  average is up or down on last week's.
- **"Closer" line:** after a run, any locked achievement that run moved, and that is at
  least half done, is named with its progress, e.g. "Closer: Polymath 7/8."
- **Main-menu shortcuts:** `d`, `d cal`, `g`, `w`, `w log`, `t`, `t w` and `r` work straight
  from the main menu. `?` there lists them.

## [0.9.0] - 2026-12-24

### Added
- **Weak-spot drills:** `t w` in MISSION DATABASE drills the challenge you do worst at,
  starting on Easy, stepping up a level after each clear and back down after a miss.
- **Weekly twist achievements:** reach depth 10 in a Heat Wave, Short Fuse, Cold Snap or
  Hot Start week for its Survivor achievement, and under all four for All Weathers.
- The browser version plays a short beep on alarms when Sound is on in SETTINGS, and turning
  Sound on now plays the alarm once so you know what to listen for.
- "Play a mission file" in the browser playtests a `.toml` mission (or drop one on the
  terminal).
- A release now stops if CHANGELOG.md has no dated, filled-in section for its version.
- **Daily calendar:** `d cal` in MISSION DATABASE shows the last four weeks of dailies: your
  best score each day, days you played but never cleared, and days you missed.

- **Login briefing:** returning players hear whether today's daily is waiting, whether their
  daily streak needs today's clear, and this week's gauntlet twist.
- **NEXT UP:** the achievements screen opens with the three you're closest to unlocking.
- **Profile card:** `c` in HACKER PROFILE copies a short summary to paste into a chat.

### Fixed
- The achievements table and warning lines now fit 80 columns (some were up to 99 wide).
- Copying a share card with `c` works in the browser version (with a fallback for browsers that
  refuse the modern clipboard call). It always failed there before,
  because the browser has no clipboard program to run.

### Changed
- Saves now record whether each daily was cleared (save format 6). Older saves upgrade on
  their own, with a backup kept first.

## [0.8.1] - 2026-12-23

### Added
- **Race a friend's ghost:** `--ghost FILE` (or "Race a ghost" in the browser) opens the daily
  from someone's recorded run and compares your time after each stage.
- Daily recordings now note their puzzle version, so ghosts work across game updates that
  don't change the daily.
- The release installs and tests the Homebrew formula on macOS before publishing anything.
- The live-site check also reloads the page offline and opens it at phone size.

## [0.8.0] - 2026-12-23

### Added
- **Ghost runs:** replaying a daily you've played shows your best run's time after each stage.
- **Weekly twists:** each weekly gauntlet has one modifier (Heat Wave, Short Fuse, Cold Snap
  or Hot Start), the same for everyone that week.
- **Challenge stats:** HACKER PROFILE shows clear rate, average ticks, wrong guesses and
  hints for each challenge type, and names your weak spot.
- **`--start` and `--screen-reader`:** open a run straight after boot, or use screen-reader
  mode for one session.
- **Browser version:** starts with a splash at once, keeps a copy so later visits are faster
  and work offline, installs as an app, opens runs from links (`?seed=46`, `?daily`,
  `?weekly`, `?training`), has on-screen keys for phones, a screen-reader mode, save import,
  and a replay viewer for recorded runs.
- Daily and weekly share cards end with a link that opens the same run in a browser.
- A Homebrew formula is attached to each release.
- After each Pages deploy, CI opens the live site in a headless browser and plays the first
  moments.

### Changed
- Weekly gauntlet scores start a new board, since weekly runs now have a twist.

## [0.7.0] - 2026-12-22

### Added
- **Play in the browser:** the real game runs in a web page with Pyodide, published to
  GitHub Pages. Saves stay in that browser, and can be downloaded as a save file.
- **Training range:** practise any one challenge type with nothing at stake.
- **"Show me how":** after losing a campaign mission or a drill, watch the solver clear
  the same stage, with its method explained first.
- **Two new challenges:** the logic lock (order relays from clues) and the patch circuit
  (route every pair of terminals without crossing). Both appear in the gauntlet.
- **Recorded runs and `--replay`:** mission, daily and gauntlet runs are recorded and can
  be played back exactly.
- **`--doctor`:** checks Python, the terminal, the save file and mission files.
- **Mastery achievements:** an Adept badge per challenge type, and Polymath.
- **Two more audit rules:** lines out of time order, and a connection closed twice.
- **Scoop manifest** attached to each release, and signed build provenance for release files.
- Issue and pull request templates, a security policy, a code of conduct, and CodeQL scanning.

### Changed
- The daily run gains a log audit stage (daily puzzles are now version 2, with new boards).
- Gauntlet blocks are eight depths long (version 3), and Normal and Hard threat was retuned.
- The firewall solver is about five times faster.

## [0.6.1] - 2026-12-19

### Fixed
- **Images and links on the PyPI page:** the README pointed to its screenshots, demo and
  docs with relative paths, which only work on GitHub. They now use full URLs, so they
  show on PyPI too. A test keeps it that way.

## [0.6.0] - 2026-12-14

### Added
- **Log audit**, a new challenge type: a short, made-up system log and the rules it must
  follow. Exactly one line breaks a rule; type its number. Logs grow from 8 lines and 2
  rules to 16 lines and 4. `hint` names the kind of rule broken, the Quantum Decoder
  marks three clean lines, and the Emergency Override adds an attempt. Every log is
  built to have exactly one answer, checked on 500 seeds per size.
- Audits work in mission files (`type = "audit"`), `--new-mission`, first-time tips, the
  debrief and statistics.

### Changed
- **The gauntlet** now includes a log audit in every block (six stages per block).
  `GAUNTLET_VERSION` is 2, so gauntlet and weekly boards start fresh. Normal and Hard
  threat rates rose slightly (0.15 and 0.07 per depth) to keep run lengths where they were.
- The README demo now shows a log audit.

## [0.5.0] - 2026-12-13

### Added
- **Save safety:** before a game update changes the save format, the old save is copied
  to `save.backup-v<N>.db`.
- **`--export-save` and `--import-save`:** move a profile between computers as one JSON
  file. Imports are checked first and the current save is kept.
- **`--new-mission`:** three questions write a commented starter mission with the next free
  id and a tick budget, then check and playtest it. **`--play-mission FILE`** plays one
  file on its own.
- **Share cards** after daily and weekly runs, copied with `c` through the system's
  clipboard tool.
- **Past dailies** as practice (`d 2026-12-01`), **daily streaks**, and the **Daily
  Devotion** achievement for a 7-day streak.
- **Perk builds** on the gauntlet result card and board, and the risky **Overdrive** perk.
- **Accessibility:** high-contrast and colour-blind-safe themes, and a screen-reader mode.
- **Smarter input:** `!!` repeats your last answer, commands and menus take unique
  prefixes, and typos get a "did you mean…?" suggestion.

### Changed
- Save files move to schema v5 (perk builds on the score board). Existing saves are
  backed up, then upgraded.
- Local test runs use 50 seeds per solvability check; CI uses 500.
- CI adds a quality job (ruff, mypy, coverage of at least 90%), pins every GitHub Action
  to a commit, and Dependabot keeps them current.

## [0.4.0] - 2026-12-13

### Added
- **Training Grid:** a bundled tutorial mission (id 1), so new players can press CONTINUE
  and start playing. Campaign missions now start at id 2.
- **First-time tips:** before a player's first stage of each challenge type, a short box
  explains how it works. Tips stop once that type has been cleared.
- **The weekly gauntlet:** press `w` in MISSION DATABASE. One run for everyone from Monday
  to Sunday, with its own board. The first run each week pays out.
- **One-file download:** every release attaches `cyberheist.pyz`, the whole game in one
  file. Run it with `python cyberheist.pyz`, no pip needed.
- **Animated demo** at the top of the README (`docs/demo.svg`), recorded from a real run.
- Releases are now created automatically when a version tag is pushed, with notes from
  this changelog.

### Changed
- The game reads its settings, save schema and bundled missions through
  `importlib.resources`, so it runs from a zip file.

## [0.3.0] - 2026-12-01

### Added
- **The gauntlet:** an endless run that gets harder at every depth. Take one of three
  perks after each stage or cash out; getting caught halves the payout. Each
  difficulty has its own threat rate and top-five board. Start it with `g` in MISSION
  DATABASE.
- **Gauntlet seeds:** `g SEED` replays a run's stages as practice, with no rewards or gear.
- **Deep Diver** achievement for clearing depth 10, and gauntlet figures in the
  statistics. Gauntlet runs don't affect mission win rates, streaks or adaptive difficulty.
- Screenshot of the gauntlet (`docs/screenshots/13-gauntlet.svg`).

### Changed
- Without a campaign, CONTINUE opens MISSION DATABASE and points to the daily challenge
  and the gauntlet.
- Save files move to schema v4, which adds depth to scores. Existing scores are kept.

### Fixed
- **Save loss:** a mission file with an id above 10 made the game treat the save as
  damaged on the next start, move it aside and begin a new profile.
- Quitting in the middle of a stage no longer shows a "FAILED" debrief.
- Being caught while still scanning the network no longer gives a tip about routing too
  early.

## [0.2.0] - 2026-11-18

### Added
- **Mission files:** write campaign missions as TOML files in `cyberheist/missions/campaign/` or
  `~/.cyberheist/missions/`. See `docs/mission-format.md` and the example mission.
- **`--check-missions`:** reports every problem in every mission file, then playtests
  each mission with the autopilot on all three difficulties. Exits with 1 on problems.
- Bad mission files are skipped and counted in the mission database instead of
  stopping the game.
- **Run debrief:** after each stage, a report of ticks, detection and wrong guesses, how
  your probes compared with the solver's par, the exact guess that contradicted an
  earlier clue, and one tip. Runs with several stages end with a summary table and
  the biggest detection leak. A new Debrief setting turns it off.
- Screenshot of the debrief (`docs/screenshots/12-debrief.svg`).

### Changed
- **One package:** all modules now live under a single `cyberheist` package, so
  installing the game no longer adds generic top-level modules like `core` or
  `config`. Run it with `cyberheist` or `python -m cyberheist`. Any custom
  `mission_data.py` imports need the `cyberheist.` prefix.
- **PyPI:** a release workflow publishes tagged versions to PyPI with trusted
  publishing (`pipx install cyberheist`). CI now builds the wheel, checks it with
  twine, and runs the installed command on every OS.

## [0.1.0] - 2026-11-18

First public release. The engine, every challenge type except data extraction, all
game systems and the full menu are complete. The ten-mission campaign is not included
yet. The daily challenge is the complete game loop for now.

### Added
- **Game loop:** boot sequence, CYBERHEIST logo with ASCII fallback, alias
  registration, and the 01–08 main menu (new game, continue, mission database, black
  market, profile, achievements, settings, exit).
- **Challenges**, each solvable on 500 seeds and tougher on Normal and Hard:
  - **Network mapping:** layer-by-layer scans, hidden nodes and route risk ratings.
    Scans cost detection, and the safest route is behind a locked node.
  - **Firewall:** a Mastermind-style rule chain. Attempts are the solver's par plus a
    margin, and Hard allows repeated rules.
  - **Cipher lab:** Caesar, Vigenère, substitution, binary, hex, pattern locks and a
    layered hex-over-Caesar cipher. The Vigenère key is hidden, and lab tools cost
    detection.
  - **Password:** pattern clues with per-position feedback, a digit-sum clue, and a
    hidden word list on Hard.
  - **Escape:** memory, sequence and clue rounds against a tick countdown.
  - **Tutorial shell:** help, scan, connect, ls, cat and status.
- **Systems:** tick clock, detection meter, black market with seven items and a
  two-slot equip limit, seven seeded random events, seven achievements and a statistics
  dashboard.
- **Replay:** a daily challenge seeded by date and puzzle version, a best score per
  day and difficulty, and an adaptive difficulty setting.
- **Careful probes:** a wrong guess that fits every clue so far costs half detection.
- **Saves:** SQLite with migrations (schema v3), integrity and range checks,
  quarantine of corrupt files, checkpoints between stages, and saving on Ctrl+C.
- **Options:** `--seed`, `--reset-save`, `--save-path` and `--version`; green, amber
  and cyan themes; `NO_COLOR` support; an optional terminal bell.
- **Install:** `pipx install` provides a `cyberheist` command.
- **Project:** MIT license, contributing guide, 11 screenshots taken from real runs, and
  CI on Windows, Linux and macOS with Python 3.11–3.13.

### Known gaps
- The ten campaign missions are not written.
- The data-extraction challenge (`challenges/extraction.py`) is not written.

[Unreleased]: https://github.com/Kaushik2210/CYBERHEIST/compare/v0.9.2...HEAD
[0.9.2]: https://github.com/Kaushik2210/CYBERHEIST/releases/tag/v0.9.2
[0.9.1]: https://github.com/Kaushik2210/CYBERHEIST/releases/tag/v0.9.1
[0.9.0]: https://github.com/Kaushik2210/CYBERHEIST/releases/tag/v0.9.0
[0.8.1]: https://github.com/Kaushik2210/CYBERHEIST/releases/tag/v0.8.1
[0.8.0]: https://github.com/Kaushik2210/CYBERHEIST/releases/tag/v0.8.0
[0.7.0]: https://github.com/Kaushik2210/CYBERHEIST/releases/tag/v0.7.0
[0.6.1]: https://github.com/Kaushik2210/CYBERHEIST/releases/tag/v0.6.1
[0.6.0]: https://github.com/Kaushik2210/CYBERHEIST/releases/tag/v0.6.0
[0.5.0]: https://github.com/Kaushik2210/CYBERHEIST/releases/tag/v0.5.0
[0.4.0]: https://github.com/Kaushik2210/CYBERHEIST/releases/tag/v0.4.0
[0.3.0]: https://github.com/Kaushik2210/CYBERHEIST/releases/tag/v0.3.0
[0.2.0]: https://github.com/Kaushik2210/CYBERHEIST/releases/tag/v0.2.0
[0.1.0]: https://github.com/Kaushik2210/CYBERHEIST/releases/tag/v0.1.0

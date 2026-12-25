# CYBERHEIST: THE TERMINAL BREAK-IN

[![Play in your browser](https://img.shields.io/badge/play-in%20your%20browser-39e27a?style=for-the-badge)](https://kaushik2210.github.io/CYBERHEIST/)

[![tests](https://github.com/Kaushik2210/CYBERHEIST/actions/workflows/tests.yml/badge.svg)](https://github.com/Kaushik2210/CYBERHEIST/actions/workflows/tests.yml)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)
![No dependencies](https://img.shields.io/badge/dependencies-stdlib%20only-brightgreen)
[![License: MIT](https://img.shields.io/badge/license-MIT-yellow)](https://github.com/Kaushik2210/CYBERHEIST/blob/main/LICENSE)
[![PyPI](https://img.shields.io/pypi/v/cyberheist)](https://pypi.org/project/cyberheist/)
[![Release](https://img.shields.io/github/v/release/Kaushik2210/CYBERHEIST)](https://github.com/Kaushik2210/CYBERHEIST/releases)

**THINK LIKE A HACKER. MOVE LIKE A GHOST. LEAVE NO TRACE.**

An ASCII cyberpunk puzzle game for the terminal. Everything is fictional and runs
locally: every "network", password and file is generated game data. There is no
networking and no real tool or target anywhere in the code.

<p align="center">
  <img src="https://raw.githubusercontent.com/Kaushik2210/CYBERHEIST/main/docs/demo.svg" alt="Animated demo: a gauntlet run with a firewall, a cipher, a perk choice and a cash-out" width="720">
</p>
<p align="center"><sub>A real recorded session, replayed. Regenerate it with <code>python tools/demo.py</code>.</sub></p>

> **Status:** the engine, every challenge type except data extraction, all game systems,
> a training mission, the daily challenge and the gauntlet are built and tested. The
> campaign missions and data extraction (`cyberheist/challenges/extraction.py`) are
> **not written yet**. Missions are plain TOML files (see
> [Adding the campaign](#adding-the-campaign)). See [Known limitations](#known-limitations).

## Screenshots

Captured from real game runs with `python tools/screenshots.py`.

| | |
|---|---|
| ![Main menu](https://raw.githubusercontent.com/Kaushik2210/CYBERHEIST/main/docs/screenshots/02-main-menu.svg) | ![Firewall puzzle](https://raw.githubusercontent.com/Kaushik2210/CYBERHEIST/main/docs/screenshots/03-firewall.svg) |
| **Main menu** | **Firewall:** Mastermind-style rule chain with the detection HUD |
| ![Cipher lab](https://raw.githubusercontent.com/Kaushik2210/CYBERHEIST/main/docs/screenshots/04-cipher-lab.svg) | ![Password recovery](https://raw.githubusercontent.com/Kaushik2210/CYBERHEIST/main/docs/screenshots/06-password.svg) |
| **Cipher lab:** hints and the `apply KEY` tool | **Password:** pattern clues and per-position marks |
| ![Network mapping](https://raw.githubusercontent.com/Kaushik2210/CYBERHEIST/main/docs/screenshots/05-network-map.svg) | ![Escape sequence](https://raw.githubusercontent.com/Kaushik2210/CYBERHEIST/main/docs/screenshots/07-escape.svg) |
| **Network:** scan layer by layer, then pick a route | **Escape:** memorise, the screen clears, answer before the countdown ends |
| ![Black market](https://raw.githubusercontent.com/Kaushik2210/CYBERHEIST/main/docs/screenshots/08-black-market.svg) | ![Hacker profile](https://raw.githubusercontent.com/Kaushik2210/CYBERHEIST/main/docs/screenshots/09-profile.svg) |
| **Black market** | **Profile and statistics** |

| ![Mission complete](https://raw.githubusercontent.com/Kaushik2210/CYBERHEIST/main/docs/screenshots/10-mission-complete.svg) | ![Daily challenge](https://raw.githubusercontent.com/Kaushik2210/CYBERHEIST/main/docs/screenshots/11-daily-challenge.svg) |
|---|---|
| **Mission complete:** itemised rewards and an achievement | **Daily challenge:** score card and your daily bests |

<p align="center">
  <img src="https://raw.githubusercontent.com/Kaushik2210/CYBERHEIST/main/docs/screenshots/12-debrief.svg" alt="Run debrief after a firewall stage, and the run summary" width="720">
</p>
<p align="center"><b>Run debrief:</b> the guess that ignored a clue, your probes against the solver's, and where detection came from</p>

<p align="center">
  <img src="https://raw.githubusercontent.com/Kaushik2210/CYBERHEIST/main/docs/screenshots/13-gauntlet.svg" alt="Choosing a gauntlet perk, then cashing out" width="720">
</p>
<p align="center"><b>The gauntlet:</b> take a perk and go deeper, or cash out while you can</p>

## Replay features

- **The gauntlet.** In MISSION DATABASE, press `g`. It's an endless run: every block of
  eight depths has one of each challenge type in a shuffled order. Puzzles grow up to a
  ceiling, while detection rises faster at every depth. After each stage, take one of
  three perks (eight in total) or cash out. Getting caught keeps your score but halves
  the payout. Your top five runs per difficulty are saved, and once you've played three
  seeds each run says where it ranks among them. Every permanent perk has a
  cap, and a test checks that runs end on every difficulty, whichever perk you favour.
- **Perk builds and Overdrive.** Each gauntlet run's perks appear on its result card and
  on the board, like `DMP3 KEY1`. About one break in four offers **Overdrive**: double
  points for three depths, but detection rises 50% faster meanwhile.
- **Share cards.** After a daily or weekly run, a spoiler-free card shows how far you got,
  not how, plus a link that opens the same run in the browser version. Press `c` to copy
  it with your system's clipboard tool (in the browser version, the page copies it). Nothing
  goes online.
- **Past dailies and streaks.** `d 2026-12-01` replays that day's daily as practice.
  Clearing the daily on consecutive days builds a streak. Seven days in a row unlocks
  Daily Devotion. Every seven days of streak also earns a streak shield (hold up to two):
  if you miss a day, your next clear uses one and the streak carries on. `d cal` shows the last four weeks: your best score each day, the days you
  played but never cleared, and the days you missed, with each week's average and whether
  this week is up or down on last week. After each daily, the game says how your score
  compares with your 28-day average and when the next daily unlocks.
- **The weekly gauntlet.** Press `w` in MISSION DATABASE. Everyone on a difficulty gets
  the same gauntlet run from Monday to Sunday, with its own board. The first run each
  week pays out. Later runs can still raise your best. Each week has one twist: Heat Wave
  (detection 25% faster, points x1.5), Short Fuse (half the quiet ticks, points x1.25),
  Cold Snap (cool off twice after each stage) or Hot Start (begin in Overdrive). Reaching
  depth 10 under a twist unlocks its Survivor achievement; all four unlock All Weathers.
  `w log` lists your last eight weeks: each week's twist and how deep you got.
- **Ghost runs.** Play a daily again and your best recorded run of it races you: after
  each stage you see how far ahead or behind its time you are. To race a friend instead,
  get their run's `.json` from their `~/.cyberheist/replays` folder and start with
  `cyberheist --ghost FILE` (or use "Race a ghost" in the browser). It opens that day's
  daily, as practice if the day has passed. You need the same difficulty.
- **Replay library.** Every run is recorded. `r` in MISSION DATABASE lists your last ten
  (when, what, how it went); pick one to watch it again, optionally slow or fast (`2 slow`).
  Only the newest 20 runs are stored, so `k 2` keeps run 2 for good (a kept run is marked
  `*` and always listed). Nothing in your save changes.
- **Shortcuts.** The MISSION DATABASE commands also work straight from the main menu:
  `d` (daily), `d cal`, `g` (gauntlet), `w` (weekly), `w log`, `t` (training), `t w` and `r`.
- **What's new.** After an update, a returning player sees a short box of what changed,
  once. New players don't.
- **Coming back.** When you log in, the game says if today's daily is waiting, if your
  daily streak needs today's clear to survive, and what this week's gauntlet twist is.
  ACHIEVEMENTS opens with the three you're closest to. After a run, any locked achievement
  it moved that is now at least half done is named, e.g. "Closer: Polymath 7/8." In HACKER
  PROFILE, `c` copies a short profile card (level, achievements, streaks, deepest gauntlet)
  to paste anywhere.
- **Challenge stats.** HACKER PROFILE lists clear rate, average ticks, wrong guesses and
  hints for each challenge type and names your weak spot. `t w` in MISSION DATABASE drills
  it: the first drill is on Easy, a clear steps up a level and a miss steps back down.
  Under it, TRAINING BESTS lists your fastest drill clear per challenge and difficulty.
- **Share a run.** The result card shows the run's seed. `g SEED` plays the same stages
  again, or a friend can play them on the same difficulty and game version. A chosen
  seed is practice only: it pays nothing, sets no record and uses no gear.
- **Run debrief.** Each stage ends with a short report: ticks, detection added and wrong
  guesses. It compares your probes with the solver's par and names the exact guess
  that ignored an earlier clue ("probe 3 contradicted the feedback from probe 1"). It
  also gives one tip: a safer route you skipped, a cheaper lab tool, or how to handle
  the escape round you missed. Runs with several stages end with a summary table and
  the stage that leaked the most detection. Turn it off in SETTINGS.
- **Daily challenge.** In MISSION DATABASE, press `d`. Every player gets the same
  six-stage run each day (network, firewall, cipher, password, log audit, escape), built from the
  date plus a puzzle version (seed `2026111801` is 18 Nov 2026, version 1). It works even
  before the campaign is installed.
- **Versioned daily puzzles.** If an update changes which puzzles a date produces,
  `DAILY_VERSION` in `cyberheist/systems/daily.py` goes up. Each version gets new seeds and its own
  score boards, so scores only compare runs that faced the same puzzles. A fingerprint
  test fails with a reminder if generation changes without a bump.
- **Best score per seed.** Each daily run is scored: 1000 base, minus 5 per tick over
  par, 4 per % of peak detection and 30 per wrong guess, plus 200 for beating par and
  300 for a ghost run. Your best per day and difficulty is saved and shown as a board.
  Daily runs pay out XP and credits based on the score.
- **Training range.** Press `t` in MISSION DATABASE to practise any one challenge type
  as often as you like. Nothing is at stake: no detection or time failure, no rewards.
  Only your fastest clear of each drill per difficulty is kept; the menu shows it next to
  the drill, and beating it says so.
- **"Show me how."** After you lose a campaign mission or a training drill, press `s` and
  the solver replays that same stage on the same seed, explaining its method first. It
  isn't offered on daily, weekly or gauntlet runs, which have score boards.
- **Recorded runs.** Every mission, daily and gauntlet run is recorded (the seed plus
  what you typed; the last 20 are kept next to your save). `cyberheist --replay last`
  plays the most recent one back exactly as it happened.
- **Mastery.** An Adept achievement for clearing each challenge type 25 times, and
  Polymath for clearing all eight. Drill Sergeant asks for a training best in every type,
  Iron Habit for a 30-day daily streak, and Second Wind for saving one with a shield.
- **Adaptive difficulty.** Turn it on in SETTINGS. Two failures in a row step the
  difficulty down. Three clean wins in a row (peak detection under 40%) step it up.

## Install and play

**No install at all:** [play in your browser](https://kaushik2210.github.io/CYBERHEIST/).
It runs the real game with [Pyodide](https://pyodide.org/) in the page. The first load
downloads about 12 MB; after that it starts from a saved copy and works offline, and the
browser can install it as an app. Progress is saved in that browser only; "Load a save file"
brings in a terminal save. On phones there are on-screen keys, and the page has a
screen-reader mode. Links open a run directly, so they're easy to share:
[`?seed=46`](https://kaushik2210.github.io/CYBERHEIST/?seed=46) (a gauntlet seed),
`?daily` (today's daily), `?daily=2026-12-01`, `?weekly` or `?training`. The page also plays
back recorded runs (drop a `.json` from `~/.cyberheist/replays` on it), playtests a mission
file you wrote ("Play a mission file", or drop the `.toml`), and beeps on alarms when Sound is
on in SETTINGS.

To play in a terminal you need Python 3.11 or newer. No other dependencies.

The quickest way is [pipx](https://pipx.pypa.io/), which installs the game in its own
environment and gives you a `cyberheist` command:

```bash
pipx install cyberheist
```
```bash
cyberheist
```

Plain `pip install cyberheist` in a virtual environment works too, and so does
`python -m cyberheist`. Everything lives in one `cyberheist` package, so it won't clash
with other installed packages. To update later:

```bash
pipx upgrade cyberheist
```

**No pip?** Download `cyberheist.pyz` from the
[latest release](https://github.com/Kaushik2210/CYBERHEIST/releases/latest) and run it with any
Python 3.11 or newer:

```bash
python cyberheist.pyz
```

It's the whole game in one file. Saves go to the same place as an installed copy.
To check that a downloaded file was built by this repository's release workflow:
`gh attestation verify cyberheist.pyz --repo Kaushik2210/CYBERHEIST`.

**Windows with [Scoop](https://scoop.sh/):**

```bash
scoop install https://github.com/Kaushik2210/CYBERHEIST/releases/latest/download/cyberheist.json
```

(There's no winget package: winget needs a Windows installer or executable, and the game
ships as Python.)

**macOS or Linux with [Homebrew](https://brew.sh/):**

```bash
brew install Kaushik2210/cyberheist/cyberheist
```

Each release also attaches the formula, `cyberheist.rb`, after a macOS CI job has installed
and tested it.

To install the latest code from GitHub instead of PyPI:

```bash
pipx install git+https://github.com/Kaushik2210/CYBERHEIST
```

## Development setup

pytest is the only extra needed, and only to run the tests.

Windows (PowerShell or CMD):

```bash
python -m venv .venv
```
```bash
.venv\Scripts\activate
```
```bash
pip install -r requirements-dev.txt
```

Linux / macOS:

```bash
python3 -m venv .venv
```
```bash
source .venv/bin/activate
```
```bash
pip install -r requirements-dev.txt
```

## Launch

```bash
python -m cyberheist
```

(or `cyberheist` if you installed with pipx; the flags are the same)

| Flag | What it does |
|---|---|
| `--version` | Print the installed version. |
| `--seed N` | Reproducible run. The seed of each mission is shown on the profile screen; include it in bug reports. |
| `--reset-save` | Moves the current save to `save.reset-<timestamp>.db` and starts fresh. Nothing is deleted. |
| `--save-path PATH` | Use a different save file. Default: `~/.cyberheist/save.db`. |
| `--export-save FILE` | Write your whole profile to a JSON file, to move it to another computer. |
| `--import-save FILE` | Load an exported profile. It's checked first; your current save is kept as `save.before-import-<timestamp>.db`. |
| `--new-mission [DIR]` | Answer three questions to write a starter mission file (default folder `~/.cyberheist/missions`), checked and playtested. |
| `--play-mission FILE` | Play one mission file on its own, with no rewards or progress. |
| `--check-missions [DIR]` | Check every mission file and playtest each with the autopilot. |
| `--replay last` / `--replay FILE` | Play back a recorded run. `--replay-speed 0` shows it instantly (default 0.03 s a letter). |
| `--start COMMAND` | Run a MISSION DATABASE command right after boot: `g 46` (a gauntlet seed), `d`, `d 2026-12-01`, `w` or `t`. |
| `--ghost FILE` | Race someone's recorded daily: opens that day's daily and compares your time after each stage. |
| `--screen-reader` | Screen-reader mode for this session only, without changing your settings. |
| `--doctor` | Check Python, the terminal, colour, Unicode, the save file and mission files, changing nothing. Paste its output into bug reports. |

When a game update changes the save format, the old file is copied to
`save.backup-v<N>.db` first, so an older version of the game can still open it.

Set `NO_COLOR=1` to turn colour off. A terminal of at least 80×24 is recommended; the
game warns if it is smaller.

**Accessibility (SETTINGS):** a high-contrast theme, a colour-blind-safe theme (blue and
orange, never red and green), and a screen-reader mode. Screen-reader mode writes plain
text with no frames, bars or ASCII art, and reads the status line out in words, like
"Detection 38 percent, ELEVATED. Ticks 12 of 120."

## Controls

Everywhere: type a menu number (`1` or `01`) or the start of its name (`black` for
BLACK MARKET), `b` to go back, `?` for help. Commands take unique prefixes too (`sc` for
`scan`), and a typo gets a "did you mean…?" suggestion.

In a mission, at any prompt:

| Command | Effect |
|---|---|
| `status` | Show the HUD (detection bar, status, ticks, objective) |
| `inv` | List equipped gear and consumables |
| `use toolkit` / `use decoder` / `use override` | Use a consumable on the current puzzle (a charge is only spent if it has an effect) |
| `use intel` | Spend intel banked from a random event |
| `?` | Help for the current stage |
| `!!` | Repeat your last answer |

Between stages: ENTER continues, `P` opens the pause menu (resume or abort).

| Stage | Commands |
|---|---|
| Tutorial shell | `help`, `scan`, `connect <host>`, `ls`, `cat <file>`, `status` |
| Network | `scan`, `map`, `routes`, `route N` (a locked node on the route asks for its access chain first) |
| Firewall | rule numbers in order, e.g. `1 4 2 6` (on Hard a rule may repeat: `1 1 4 2`) |
| Cipher lab | the plaintext; `hint`, `shift N` (Caesar, layered), `apply KEY` (Vigenère), `unhex` (layered) |
| Password | a full guess matching the pattern; marks are `+` right place, `~` elsewhere, `.` absent |
| Log audit | the number of the one log line that breaks a listed rule; `hint` names the kind of rule |
| Logic lock | the relays in slot order, e.g. `C A D B`; `hint` places one relay |
| Patch circuit | a terminal letter and its moves, e.g. `A RRDDL`; `board`, `clear A`, `hint` |
| Escape | an option number or lane name, a code, or a lane sequence from memory (names or initials: `B R G`) |

Black market: `buy N`, `equip N`, `unequip N`, `b`. Up to 2 passives equipped.

## Features (mapped to the spec)

| Spec | Where | Status |
|---|---|---|
| §0 stdlib only, Windows ANSI, never crash on bad input | `cyberheist/interface/theme.py`, `cyberheist/core/game.py` (`_guarded`) | Done |
| §1 layout, settings.json balance | `cyberheist/config/settings.json` | Done |
| §2 tick clock, seeded RNG, detection meter, solvability, difficulty | `cyberheist/missions/mission_runner.py`, `cyberheist/core/rng.py`, `cyberheist/challenges/detection.py` | Done |
| §3 boot, logo with ASCII fallback, registration, 01–08 menu, briefing, HUD, map, results, stats, pause, `b`/`?`, themes, `NO_COLOR`, size warning, optional bell | `cyberheist/interface/`, `cyberheist/core/game.py` | Done |
| §4 profile, 8 ranks, rewards, Ghost/Speed bonuses | `cyberheist/core/player.py`, `cyberheist/core/progression.py` | Done |
| §5A network mapping | `cyberheist/challenges/network.py` | Done |
| §5B firewall | `cyberheist/challenges/firewall.py` | Done |
| §5C encryption lab (6 types, plus a layered hex-over-Caesar cipher) | `cyberheist/challenges/encryption.py` | Done |
| §5D password | `cyberheist/challenges/password.py` | Done |
| §5E detection monitor | `cyberheist/challenges/detection.py` | Done |
| §5F data extraction | `cyberheist/challenges/extraction.py` | **Not written** |
| §5G escape sequence | `cyberheist/challenges/escape.py` | Done |
| Extra: log audit (find the line that breaks a rule) | `cyberheist/challenges/audit.py` | Done |
| §6 10-mission campaign | `cyberheist/missions/campaign/*.toml` | **Not written** (file format, loader, checker, runner, rewards and unlock order are ready) |
| §7 black market, inventory, equip limit | `cyberheist/systems/black_market.py`, `cyberheist/systems/inventory.py` | Done |
| §8 random events (fair) | `cyberheist/systems/random_events.py` | Done |
| §9 achievements | `cyberheist/systems/achievements.py` | Done |
| §10 SQLite save, migrations, integrity check, quarantine, Ctrl+C save, manual save | `cyberheist/database/` | Done |
| §11 tests | `tests/` | Done for everything that exists |

## Adding the campaign

The game ships one mission: **Training Grid** (id 1), a short tutorial run that new
players reach straight from CONTINUE. Campaign missions start at id 2. The first time a
player meets each challenge type, a short tip explains how it works.

Missions are plain TOML files, one per mission, so you can write them without touching
Python. The game reads `cyberheist/missions/campaign/` and then `~/.cyberheist/missions/`:

```toml
id = 1
title = "Practice Run"
# ...story text, tick budget and rewards...

[[stages]]
type = "firewall"
label = "Perimeter lock"
params = { pool = 6, length = 4 }
```

Check them before playing:

```bash
cyberheist --check-missions
```

The quickest start is `cyberheist --new-mission`. It asks for a title, the challenges
and how hard it should be, writes a commented file with the next free id and a sensible
tick budget, and playtests it. Try your mission with `cyberheist --play-mission FILE`.

The checker lists every problem in every file. It then plays each mission with the
autopilot on all three difficulties and flags any the autopilot can't clear on Easy.
Bad files are skipped, never crash the game. The full format, with every stage param
and its range, is in [docs/mission-format.md](https://github.com/Kaushik2210/CYBERHEIST/blob/main/docs/mission-format.md). A working
example is in [docs/examples/example-mission.toml](https://github.com/Kaushik2210/CYBERHEIST/blob/main/docs/examples/example-mission.toml).

## Tests

```bash
python -m pytest -q
```

The suite includes solvability checks for every challenge type, save corruption,
migration, backup and import tests, and scripted end-to-end runs through every main-menu
option. Locally the seed checks use 50 seeds to stay quick; set
`CYBERHEIST_FULL_TESTS=1` for the full 500, as CI does. CI also runs ruff, mypy and a
coverage check (at least 90%).

## Known limitations


- **No campaign yet.** Only the Training Grid ships. Campaign missions (id 2 onwards)
  aren't written, so after training CONTINUE points players to the daily challenge and the
  gauntlet. The scripted campaign test from §11 can't run until they exist.
- **No data extraction.** Missions 4, 5, 8 and 10 need it. Until it exists, the Data
  Scanner reveals hidden network nodes instead of hidden files.
- Sound is the terminal bell only, and off by default.
- Time is measured in ticks, not seconds; nothing happens while you think.
- Box-drawing characters fall back to ASCII when the terminal encoding can't print
  them, but colour support depends on the terminal.

## Contributing

Contributions are welcome, especially the campaign missions and the data-extraction
challenge. See [CONTRIBUTING.md](https://github.com/Kaushik2210/CYBERHEIST/blob/main/CONTRIBUTING.md) for setup, rules and how to open a
pull request.

## License

[MIT](https://github.com/Kaushik2210/CYBERHEIST/blob/main/LICENSE) © 2026 Kaushik

## Engineering decisions

- **Careful probes cost half.** A wrong firewall or password guess normally adds 8%
  detection. If the guess fits every clue you've seen so far, it's a *careful probe*
  and adds only 4% (`careful_probe` in `settings.json`). A guess that contradicts
  earlier feedback still costs the full 8%, and the game tells you which kind you made.
  This rewards logic over guessing. Before this change, a logic-perfect autopilot
  cleared only 7 of 30 Hard daily runs; now it clears 26 of 30 (average peak detection
  74%), and Easy and Normal stay at 30 of 30. `tests/test_replay.py` guards the balance.

- **Memory-based escape on Normal and Hard.** Rounds no longer show you the answer:
  a code (5 characters, 6 on Hard) or a lane sequence (3 lanes, 4 on Hard) appears,
  the screen clears when you press ENTER, and you type it from memory. Clue rounds
  ask for "the only warm-coloured lane" or "the lane that comes last alphabetically",
  and each clue fits exactly one lane. A missed round shows the item again but costs
  ticks and detection. Easy keeps the original rounds.

- **Tougher passwords on Normal and Hard.** Normal widens each digit range to 6 values,
  adds a "the digits add up to N" clue, and gives the solver's guess count plus 2
  attempts. Hard hides the word list: you get 2–5 letter clues ("Contains E", "Ends
  with N", "No letter appears twice") that narrow the game's dictionary to a few
  words, never to one. Hard also uses 7-value digit ranges and par + 1 attempts. The
  game shows your guesses against the solver's par. Settings are in `settings.json`
  (`password_*`) or per stage.

- **Network trade-offs on Normal and Hard.** Each `scan` adds 3% detection, and a
  deep scan that turns up a hidden node adds 6%. The safest route always runs through
  a locked node, and taking it means cracking that node's 3-rule access chain first.
  At least one route is always unlocked, so you choose: crack the lock (ticks, and
  detection for every wrong probe) or take a riskier open route (+5% to +20%). Set
  per stage with `tough` and `locks`.

- **Tight firewall on Normal and Hard.** Each lock is played first by the built-in
  solver, and its guess count is the lock's *par*. Easy gives at least the mission's
  attempt count. Normal gives par + 2, Hard gives par + 1 and lets a rule appear more
  than once in the chain (about 5× more possible chains). When you crack it, the game
  shows your probes against the solver's par. Set per difficulty in `settings.json`
  (`firewall_margin`, `firewall_repeats`) or per stage (`margin`, `repeats`).

- **Tough cipher lab on Normal and Hard.** The Vigenère keyword is hidden: you get
  the first word of the message and the key length, and work the key out yourself.
  Caesar loses its "the shift is N" hint, hex and binary carry longer words with no
  first-letter hint, pattern locks add alternating and cube sequences, and every
  `shift`, `apply` or `unhex` adds 2% detection. Easy keeps the gentler lab. A stage can
  force either mode with `"tough": true/false`.

- **Stage cooldown.** Clearing a stage lowers detection by 12 (`stage_cooldown`).
  Without it, back-to-back puzzles at +8 per wrong guess push late missions to 100%
  almost every run.
- **Solvability by construction.** Firewall and password generators run a solver on
  each puzzle and raise the attempt limit to what it needed, so no seed is unwinnable.
  Cipher puzzles are checked by decoding them from what the player is shown.
- **Firewall update event** costs ticks but leaves the answer unchanged. Reshuffling
  the rules would throw away everything the player had already deduced.
- **Random events** can't push detection above 80% or spend the last tick of the
  budget, and roll at most once per 10-tick block. They are off unless a mission
  enables them.
- **Speed Demon** requires strictly fewer ticks than par.
- **Firewall tokens never repeat** in a chain, which keeps feedback easy to read.
- **Abort** from the pause menu counts as a failed infiltration. Quitting with Ctrl+C
  instead keeps a checkpoint you can resume.
- **End of input** (a closed pipe) saves and quits rather than being read as a command.

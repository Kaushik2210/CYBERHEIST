"""Top-level game: boot, registration, the main menu and every screen behind it."""
from __future__ import annotations

import contextlib
import datetime as dt
import shutil
import time
from pathlib import Path
from typing import Any
from collections.abc import Callable, Iterator

from cyberheist.core.player import Player, validate_alias
from cyberheist.core.progression import compute_rewards
from cyberheist.core.rng import GameRNG
from cyberheist.core.state import MissionAborted, ScriptExhausted, Settings, load_config
from cyberheist.database.database import SaveManager
from cyberheist.interface import animations, commands, screens
from cyberheist.interface.menus import Menu
from cyberheist.interface.theme import Theme
from cyberheist.interface.ui import UI, ConsoleIO, ScriptedIO
from cyberheist.missions.mission_runner import Mission, MissionContext, run_mission
from cyberheist import __version__
from cyberheist.systems import adaptive, gauntlet, news, recording
from cyberheist.systems.achievements import AchievementTracker, notify
from cyberheist.systems.daily import DAILY_KEY, DAILY_VERSION, build_daily, daily_seed, run_seed, score_run
from cyberheist.systems.black_market import BlackMarket
from cyberheist.systems.inventory import Inventory
from cyberheist.systems.statistics import SHIELD_EVERY, SHIELD_MAX, STAGE_KEYS, Statistics

SHORTCUTS = ("d", "g", "w", "t", "r")    # MISSION DATABASE commands that also work at the main menu
REPLAY_LIST = 10
REPLAY_SPEEDS = {"slow": 0.06, "normal": 0.01, "fast": 0.0}     # seconds per typed letter
DAILY_FORM_DAYS, DAILY_FORM_MIN = 28, 3       # the daily score is compared with this many past days
WEEKLY_LOG = 8


def _plural(n: int, word: str) -> str:
    """'1 streak shield', '2 streak shields'; a count of one or two is spelled out."""
    count = {1: "One", 2: "Two"}.get(n, str(n))
    return f"{count} {word}" + ("" if n == 1 else "s")


def _ticks(n: float) -> str:
    """'1 tick', '13 ticks', '12.5 ticks'."""
    return f"{n:g} tick" + ("" if n == 1 else "s")


def next_daily(now: dt.datetime) -> str:
    """When tomorrow's daily unlocks, from ``now`` (local time)."""
    left = dt.datetime.combine(now.date() + dt.timedelta(days=1), dt.time()) - now
    hours, minutes = divmod(max(1, -(-int(left.total_seconds()) // 60)), 60)
    return f"The next daily unlocks at midnight, in {hours}h {minutes:02d}m."


def _trend(last: int | None, now: int | None) -> str:
    """One phrase comparing this week's daily average with last week's."""
    if now is None:
        return "Nothing played this week yet."
    if last is None:
        return f"This week's average: {now:,}."
    if now == last:
        return f"This week's average matches last week's: {now:,}."
    word = "up" if now > last else "down"
    return f"This week's average is {word} {abs(now - last):,} on last week ({last:,} to {now:,})."
MAIN_OPTIONS = [
    ("new", "NEW GAME"), ("continue", "CONTINUE OPERATION"), ("database", "MISSION DATABASE"),
    ("market", "BLACK MARKET"), ("profile", "HACKER PROFILE"), ("achievements", "ACHIEVEMENTS"),
    ("settings", "SETTINGS"), ("exit", "EXIT"),
]


def load_campaign() -> tuple[list[Mission], list[str]]:
    """Load the campaign and any problems found while loading it.

    missions/mission_data.py wins if it exists. Otherwise the TOML mission files are read
    from cyberheist/missions/campaign/ and ~/.cyberheist/missions/ (see docs/mission-format.md).
    """
    try:
        from cyberheist.missions.mission_data import MISSIONS  # type: ignore[import-not-found]
    except ImportError:
        from cyberheist.missions.loader import BUNDLED_DIR, USER_DIR, load_dirs
        res = load_dirs(BUNDLED_DIR, USER_DIR)
        return res.missions, res.problems
    return list(MISSIONS), []


def checkpoint_start(checkpoint: dict[str, Any] | None) -> int:
    """The stage index a run resumed from (0 for a fresh run)."""
    return int(checkpoint.get("stage", 0)) if checkpoint else 0


class Game:
    """Owns the save, the player state and the menu loop."""

    def __init__(self, io: ConsoleIO | ScriptedIO, save_path: Path | str, seed: int | None = None,
                 missions: list[Mission] | None = None, cfg: dict[str, Any] | None = None,
                 clock: Callable[[], float] = time.monotonic,
                 today: Callable[[], dt.date] = dt.date.today, start: str = "",
                 screen_reader: bool = False, ghost: Path | str | None = None) -> None:
        """Create the game. Nothing touches disk until :meth:`run` or :meth:`load`.

        ``start`` is a MISSION DATABASE command to run right after boot (e.g. "g 46" or "d");
        ``screen_reader`` turns on screen-reader mode for this session only;
        ``ghost`` is someone's recorded daily to race (it opens that daily after boot).
        """
        self.io = io
        self.start = start
        self.ghost_path = Path(ghost) if ghost else None
        self.ghost_run: dict[str, Any] | None = None
        self.force_screen_reader = screen_reader
        self.today = today
        self.now = dt.datetime.now          # for "the next daily unlocks in ..."; tests replace it
        self.cfg = cfg or load_config()
        self.rng = GameRNG(seed)
        self.save = SaveManager(save_path)
        self.missions, self.mission_problems = load_campaign() if missions is None else (list(missions), [])
        self.clock = clock
        self._last_clock = clock()
        self.player: Player | None = None
        self.settings = Settings(self.cfg["defaults"])
        self.inventory = Inventory(self.cfg["items"], self.cfg["max_equipped"])
        self.stats = Statistics()
        self.tracker = AchievementTracker()
        self._seen = self.tracker.snapshot(self.stats)      # achievement progress at the last check
        self.progress: dict[int, dict[str, Any]] = {}
        self.market = BlackMarket(self.cfg["items"])
        self.ui = self._build_ui()
        self.running = True

    # -- state & persistence ---------------------------------------------------------
    def _build_ui(self) -> UI:
        s = self.settings
        sr = s.get("screen_reader") or getattr(self, "force_screen_reader", False)
        theme = Theme(s.get("theme"), color=False, unicode=False) if sr else Theme(s.get("theme"))
        return UI(self.io, theme, typewriter=s.get("typewriter") and not sr, speed=s.get("animation_speed"),
                  animations=s.get("animations") and not sr, sound=s.get("sound"), plain=sr)

    def load(self) -> None:
        """Open the save (quarantining a corrupt one) and restore all state."""
        report = self.save.open()
        self.settings = Settings(self.cfg["defaults"], self.save.load_settings())
        self.ui = self._build_ui()
        if report.backup is not None:
            self.ui.info(f"Your save was upgraded. A copy for older versions is in {report.backup.name}.")
        if report.corrupt_backup is not None:
            self.ui.error(f"Save file was damaged ({report.reason}).")
            self.ui.warn(f"It was moved to {report.corrupt_backup.name}. Starting a fresh profile.")
        self.player = self.save.load_profile()
        if self.player:
            self.player.refresh_level(self.cfg["progression"]["xp_thresholds"])
        self.inventory = Inventory(self.cfg["items"], self.cfg["max_equipped"], self.save.load_inventory())
        self.stats = Statistics(self.save.load_statistics())
        self.tracker = AchievementTracker(self.save.load_achievements())
        self._seen = self.tracker.snapshot(self.stats)
        self.progress = self.save.load_missions()
        self._ensure_progress()

    def _ensure_progress(self) -> None:
        for i, m in enumerate(self.missions):
            self.progress.setdefault(m.mid, {"status": "available" if i == 0 else "locked", "attempts": 0,
                                             "clears": 0, "best_ticks": None, "best_detection": None,
                                             "optional_done": [], "checkpoint": None})

    def persist(self) -> None:
        """Save everything in one transaction, adding wall-clock playtime since the last save."""
        if self.save.conn is None:
            return
        now = self.clock()
        if self.player:
            self.player.play_seconds += max(0.0, now - self._last_clock)
        self._last_clock = now
        self.save.save_all(self.player, self.progress, self.inventory.to_rows(), self.tracker.to_rows(),
                           self.settings.as_dict(), self.stats.to_rows())

    # -- entry point -----------------------------------------------------------------
    def run(self) -> None:
        """Boot, register if needed, then loop the main menu until EXIT."""
        try:
            self.load()
            animations.boot_sequence(self.ui, self.cfg["ui"]["boot_seconds"])
            screens.logo(self.ui)
            self._size_check()
            if self.player is None:
                self.register()
                self.stats.values["seen_version"] = news.code(__version__)
            else:
                self.ui.ok(f"Welcome back, {self.player.alias}.")
                self._whats_new()
                self._briefing()
            if self.ghost_path:
                self._load_ghost()
            if self.start:
                self._guarded(lambda: self._start_command(self.start))
            while self.running:
                self._guarded(self.main_menu)
        except (KeyboardInterrupt, EOFError) as exc:
            self.ui.blank()
            self.ui.warn(("Input closed" if isinstance(exc, EOFError) else "Interrupt received")
                         + ". Saving progress...")
            self.persist()
            self.ui.ok("Saved. Disconnecting.")
        finally:
            self.save.close()

    def _load_ghost(self) -> None:
        """Load the --ghost recording and open its daily, unless --start already chose something."""
        assert self.ghost_path is not None
        data, problem = recording.load_ghost(self.ghost_path)
        if data is None:
            self.ui.warn(f"No ghost to race: {problem}")
            return
        difficulty = self.settings.get("difficulty")
        if data["difficulty"] != difficulty:
            self.ui.warn(f"That ghost ran the daily on {data['difficulty'].upper()}; you're on {difficulty.upper()}. "
                         f"Change the difficulty in SETTINGS to race it.")
            return
        day = dt.date.fromisoformat(data["day"])
        if day > self.today():
            self.ui.warn(f"That ghost is from {data['day']}, which hasn't happened yet here.")
            return
        self.ghost_run = data
        self.ui.ok(f"Ghost loaded from {self.ghost_path.name}: the daily from {data['day']}, "
                   f"scored {data['score']:,}.")
        if not self.start:
            self.start = "d" if day == self.today() else f"d {data['day']}"

    def _start_command(self, raw: str) -> None:
        """Run the --start command; if it doesn't start anything, open the database to explain why."""
        if self.database_command(raw) == "again":
            self.mission_database()

    def _guarded(self, fn: Callable[[], None]) -> None:
        """Run one menu action; any unexpected error is reported, saved past, and the loop continues."""
        try:
            fn()
        except (KeyboardInterrupt, EOFError, ScriptExhausted):
            raise
        except Exception as exc:  # loop boundary: never crash on bad input
            self.ui.error(f"Something glitched: {exc.__class__.__name__}: {exc}")
            self.ui.info(f"Your progress is safe. Include seed {self.rng.seed} in a bug report.")
            self.persist()

    def _size_check(self) -> None:
        size = shutil.get_terminal_size((80, 24))
        need_w, need_h = self.cfg["ui"]["min_width"], self.cfg["ui"]["min_height"]
        if size.columns < need_w or size.lines < need_h:
            self.ui.warn(f"Terminal is {size.columns}x{size.lines}; {need_w}x{need_h} or larger is recommended.")

    def register(self) -> None:
        """Create a new hacker identity."""
        self.ui.box("IDENTITY REGISTRATION", ["Choose an alias: 3-16 characters, letters, digits, '_' or '-'."])
        while True:
            alias = self.ui.prompt("alias")
            err = validate_alias(alias)
            if err is None:
                break
            self.ui.warn(err)
        self.player = Player(alias=alias.strip(), credits=self.cfg["progression"]["starting_credits"],
                             created_at=time.strftime("%Y-%m-%d %H:%M"))
        self.persist()
        self.ui.ok(f"Identity {self.player.alias} registered. {self.player.credits:,} cr loaded.")

    # -- main menu -----------------------------------------------------------------
    def main_menu(self) -> None:
        """Show the main menu once and run the chosen option."""
        choice = Menu("MAIN MENU", MAIN_OPTIONS, allow_back=False, shortcuts=SHORTCUTS,
                      help_text="Type an option number. Shortcuts: d = daily, d cal = calendar, g = gauntlet, w log, "
                                "w = weekly, t = training, t w = weak spot, r = replays.").choose(self.ui)
        if choice and choice.startswith("cmd:"):
            self.database_command(choice[4:])
            return
        {"new": self.new_game, "continue": self.continue_operation, "database": self.mission_database,
         "market": self.black_market, "profile": self.hacker_profile, "achievements": self.achievements,
         "settings": self.settings_menu, "exit": self.exit}[choice or "exit"]()

    def new_game(self) -> None:
        """Start over with a new identity (after confirmation if progress exists)."""
        if self.player and (self.player.xp or self.player.missions_completed or self.inventory.rows):
            if not self.ui.confirm(f"Erase {self.player.alias}'s progress and start over?"):
                self.ui.info("Kept your current profile.")
                return
        self.save.wipe_progress()
        self.player = None
        self.inventory = Inventory(self.cfg["items"], self.cfg["max_equipped"])
        self.stats, self.tracker, self.progress = Statistics(), AchievementTracker(), {}
        self._seen = self.tracker.snapshot(self.stats)
        self._ensure_progress()
        self.register()
        if self.missions:
            self.play(self.missions[0])

    def continue_operation(self) -> None:
        """Resume a checkpoint, or start the next unlocked mission."""
        if not self.missions:
            self.ui.info("There's no campaign yet. Play the daily challenge or the gauntlet instead.")
            self.mission_database()
            return
        for m in self.missions:
            cp = self.progress[m.mid].get("checkpoint")
            if cp and self.ui.confirm(f"Resume {m.title} from stage {cp['stage'] + 1}?"):
                self.play(m, checkpoint=cp)
                return
        for m in self.missions:
            if self.progress[m.mid]["status"] == "available":
                self.play(m)
                return
        self.ui.ok("You've cleared every installed mission. Replay one from MISSION DATABASE, "
                   "or try the daily challenge and the gauntlet there.")

    def mission_database(self) -> None:
        """List missions, the daily challenge and the gauntlet; pick one to play."""
        while True:
            if self.missions:
                screens.mission_database(self.ui, self.missions, self.progress)
            else:
                from cyberheist.missions.loader import FORMAT_URL, USER_DIR
                self.ui.warn(f"No missions are installed. Add mission files to {USER_DIR}.")
                self.ui.info(f"Format: {FORMAT_URL}")
            if self.mission_problems:
                self.ui.warn(f"{len(self.mission_problems)} problem(s) in mission files kept some out. "
                             "Run 'cyberheist --check-missions' for details.")
            difficulty = self.settings.get("difficulty")
            screens.daily_board(self.ui, self.save.load_scores(f"{DAILY_KEY}-{difficulty}"),
                                daily_seed(self.today()), difficulty)
            screens.gauntlet_board(self.ui, self.save.load_top_scores(f"{gauntlet.GAUNTLET_KEY}-{difficulty}"),
                                   difficulty)
            day = self.today()
            week = self.save.get_score(f"{gauntlet.WEEKLY_KEY}-{difficulty}", gauntlet.week_key(day))
            self.ui.info(f"Weekly gauntlet {gauntlet.week_code(day)}: "
                         + (f"your best {week['best']:,} (depth {week['depth']})." if week else "not played yet."))
            raw = self.ui.prompt("mission #, d = daily, g = gauntlet, w = weekly, t = training, b = back")
            if self.database_command(raw) != "again":
                return

    def database_command(self, raw: str) -> str:
        """Run one MISSION DATABASE command. Returns "back", "done" (a run was played) or "again"."""
        if raw.lower() in ("b", "back", ""):
            return "back"
        verb, _, arg = raw.lower().partition(" ")
        if verb == "r" and not arg:
            self.replay_library()
            return "again"
        if verb == "t" and arg.strip() in ("", "w"):
            if arg.strip() == "w":
                self.weak_spot_drills()
            else:
                self.training_range()
            return "again"
        if verb == "d":
            if not arg:
                self.play_daily()
                return "done"
            if arg.strip() in ("cal", "calendar"):
                self.daily_calendar()
                return "again"
            try:
                day = dt.date.fromisoformat(arg.strip())
            except ValueError:
                self.ui.warn("Dates look like 2026-12-01. Example: d 2026-12-01")
                return "again"
            if day > self.today():
                self.ui.warn(f"{day.isoformat()} hasn't happened yet. Pick today or an earlier day.")
                return "again"
            self.play_daily(day if day != self.today() else None)
            return "done"
        if verb == "w" and arg.strip() in ("log", "history"):
            self.weekly_log()
            return "again"
        if verb == "w" and not arg:
            self.play_gauntlet(weekly=True)
            return "done"
        if verb == "g":
            chosen = gauntlet.parse_seed(arg.strip()) if arg.strip() else None
            if arg.strip() and chosen is None:
                self.ui.warn(f"Seeds are whole numbers from 1 to {gauntlet.MAX_SEED}. Example: g 12345")
                return "again"
            self.play_gauntlet(chosen)
            return "done"
        if raw == "?":
            self.ui.info("Type a mission number to see its briefing and play it.")
            self.ui.info("d: the daily challenge. Everyone gets the same run; your best is kept.")
            self.ui.info("d DATE: practise a past daily, e.g. 'd 2026-12-01'. No rewards.")
            self.ui.info("d cal: your last four weeks of dailies: cleared, failed or missed.")
            self.ui.info("w log: your last eight weekly gauntlets, with each week's twist.")
            self.ui.info("g: the gauntlet, an endless run with perks. 'g SEED' practises a seed.")
            self.ui.info("w: the weekly gauntlet. One run for everyone all week; the first run pays.")
            self.ui.info("t: the training range. Practise one challenge; no rewards, no risk.")
            self.ui.info("t w: drill your weak spot, starting easy and getting harder as you clear.")
            self.ui.info("r: your recorded runs. Pick one to watch it again.")
            return "again"
        m = next((x for x in self.missions if raw.isdigit() and x.mid == int(raw)), None)
        if m is None:
            self.ui.warn("No mission with that number.")
        elif self.progress[m.mid]["status"] == "locked":
            self.ui.warn("Locked. Clear the previous mission first.")
        else:
            self.play(m)
            return "done"
        return "again"

    def black_market(self) -> None:
        """Buy, equip and unequip gear."""
        help_text = "Commands: buy N, equip N, unequip N, b. Max 2 passives equipped."
        while True:
            self.ui.box("BLACK MARKET", [f"Credits: {self.player.credits:,}", help_text])
            rows = [r[:6] for r in self.market.listing(self.inventory)]
            self.ui.table(["#", "ITEM", "PRICE", "KIND", "USES", "OWNED"], rows)
            raw = self.ui.prompt("market")
            verb, _, arg = raw.lower().partition(" ")
            if verb in ("b", "back", ""):
                return
            if verb == "?":
                self.ui.info(help_text)
                for _, name, _, _, _, _, desc in self.market.listing(self.inventory):
                    self.ui.say(f"  {name}: {desc}")
                continue
            typed, verb = verb, commands.match(verb, ["buy", "equip", "unequip"])
            if verb is None:
                self.ui.warn(commands.unknown(typed, ["buy", "equip", "unequip"]))
                continue
            iid = self.market.resolve(arg)
            if iid is None:
                self.ui.warn(help_text)
                continue
            if verb == "buy":
                ok, msg = self.market.buy(self.player, self.inventory, iid)
                if ok:
                    self.stats.bump("items_bought")
                    self._achievements()
            elif verb == "equip":
                ok, msg = self.inventory.equip(iid)
            else:
                ok, msg = self.inventory.unequip(iid)
            (self.ui.ok if ok else self.ui.warn)(msg)
            if ok:
                self.persist()

    def hacker_profile(self) -> None:
        """Profile card and statistics dashboard, with a manual save."""
        screens.profile(self.ui, self.player, self.cfg, self.inventory)
        screens.statistics(self.ui, self.stats, self.today())
        while True:
            raw = self.ui.prompt("profile (s = save now, c = copy a profile card, b = back)").lower()
            if raw == "c":
                self._copy_profile_card()
            elif raw == "s":
                self.persist()
                self.ui.ok("Game saved.")
            elif raw in ("b", "back", ""):
                return
            else:
                self.ui.info("Type 's' to save now, 'c' to copy a profile card or 'b' to go back.")

    def _copy_profile_card(self) -> None:
        from cyberheist.systems import share
        from cyberheist.systems.achievements import ACHIEVEMENTS
        pl, today = self.player, self.today()
        text = share.profile_card(pl.alias, pl.level, pl.title(self.cfg["progression"]["level_titles"]),
                                  len(self.tracker.unlocked), len(ACHIEVEMENTS), self.stats.daily_streak_on(today),
                                  int(self.stats["best_daily_streak"]), int(self.stats["gauntlet_best_depth"]),
                                  unicode=self.ui.theme.unicode)
        screens.share_card(self.ui, text, "YOUR PROFILE CARD", "Only these numbers: nothing else from your save.")
        self._report_copy(share.copy(text), "Profile card copied to the clipboard.")

    def _report_copy(self, result: bool | None, done: str) -> None:
        if result is None:
            self.ui.info("Copying it: the note under the terminal says if the browser allowed it.")
        elif result:
            self.ui.ok(done)
        else:
            self.ui.warn("Couldn't reach the clipboard. Select the card and copy it yourself.")

    def achievements(self) -> None:
        """Achievement list."""
        screens.achievements(self.ui, self.tracker, self.stats)
        self.ui.wait()

    def settings_menu(self) -> None:
        """Change settings; each change is saved immediately."""
        cycles = {"difficulty": ["easy", "normal", "hard"],
                  "theme": ["green", "amber", "cyan", "contrast", "colorblind"],
                  "animation_speed": [0.5, 1.0, 2.0]}
        while True:
            s = self.settings
            opts = [(k, f"{k.replace('_', ' ').title():<16} {s.get(k)}") for k in Settings.KEYS]
            opts.append(("reset", "Reset to defaults"))
            key = Menu("SETTINGS", opts, "Pick a setting to change it.").choose(self.ui)
            if key is None:
                return
            if key == "reset":
                s.reset()
            elif key in cycles:
                vals = cycles[key]
                cur = s.get(key)
                s.set(key, vals[(vals.index(cur) + 1) % len(vals)] if cur in vals else vals[0])
            else:
                s.set(key, not s.get(key))
            self.ui = self._build_ui()
            self.persist()
            if key == "sound" and s.get("sound"):
                self.ui.alert()                         # a sample of the alarm sound
                self.ui.ok("Setting saved. That was the alarm sound.")
            else:
                self.ui.ok("Setting saved.")

    def exit(self) -> None:
        """Save and leave."""
        self.persist()
        self.ui.ok("Progress saved. Stay invisible.")
        self.running = False

    # -- missions ------------------------------------------------------------------
    def play(self, m: Mission, checkpoint: dict[str, Any] | None = None) -> None:
        """Brief, run and settle one mission."""
        p = self.progress[m.mid]
        difficulty = self.settings.get("difficulty")
        screens.briefing(self.ui, m, difficulty)
        if not self.ui.confirm("Begin infiltration?", lambda: "y"):
            self.ui.info("Mission postponed.")
            return
        seed = int(checkpoint["seed"]) if checkpoint else self.rng.fork(f"m{m.mid}-{p['attempts']}").seed
        self.player.last_seed = seed

        def between(ctx: MissionContext, n: int) -> None:
            p["checkpoint"] = {"stage": n + 1, "ticks": ctx.ticks, "detection": ctx.meter.level,
                               "peak": ctx.meter.peak, "wrong": ctx.wrong_guesses, "seed": seed}
            self.persist()
            self._stage_break()

        tips = self._new_kinds()
        with self._recording("mission", seed, difficulty, tips, mission=None if checkpoint else m) as rec:
            result = run_mission(self.ui, GameRNG(seed), self.cfg, m, difficulty, self.inventory, checkpoint,
                                 between, debrief=self.settings.get("debrief"), tips=tips)
            rec["summary"] = recording.mission_summary(result)
        self._settle(m, result, difficulty)
        if not result.success and not result.aborted and result.stages and not result.stages[-1].cleared:
            failed = m.stages[min(len(m.stages) - 1, checkpoint_start(checkpoint) + len(result.stages) - 1)]
            self._offer_walkthrough(seed, failed, difficulty)

    def _offer_walkthrough(self, seed: int, stage: dict[str, Any], difficulty: str) -> None:
        """After a failed stage, show the solver clearing the same puzzle, if the player wants."""
        from cyberheist.systems import training
        if self.ui.prompt("s = see how the solver clears that stage, ENTER = continue", lambda: "").lower() == "s":
            training.walkthrough(self.ui, seed, self.cfg, stage, difficulty)
            self.ui.wait()

    def training_range(self) -> None:
        """Practise one challenge type: no rewards, no detection failure, no clock."""
        from cyberheist.systems import training
        while True:
            difficulty = self.settings.get("difficulty")
            options = [(kind, training.LABELS[kind] + self._best_note(kind, difficulty)) for kind in training.TYPES]
            menu = Menu(f"TRAINING RANGE ({difficulty.upper()})", options,
                        "Pick a challenge to practise. Nothing is paid; only your fastest clears are kept.")
            kind = menu.choose(self.ui)
            if kind is None:
                return
            self._drills = getattr(self, "_drills", 0) + 1
            seed = self.rng.fork(f"training-{self._drills}").seed
            stage = training.stage(kind, GameRNG(seed).fork("drill"))
            log = training.drill(self.ui, seed, self.cfg, stage, difficulty)
            self.ui.info("Cleared." if log.cleared else "Not cleared.")
            self._note_training(kind, difficulty, log)
            if self.ui.prompt("s = see how the solver clears it, ENTER = back to the range", lambda: "").lower() == "s":
                training.walkthrough(self.ui, seed, self.cfg, stage, difficulty)
                self.ui.wait()

    def _best_note(self, kind: str, level: str) -> str:
        """' (best 14 ticks)' for a training menu label, or nothing."""
        best = self.stats.training_best(kind, level)
        return f"  (best {_ticks(best)})" if best else ""

    def _note_training(self, kind: str, level: str, log: Any) -> None:
        """Keep a drill's time if it's your fastest clear of that challenge on that difficulty."""
        if not log.cleared:
            return
        old = self.stats.record_training(kind, level, log.ticks)
        from cyberheist.systems.statistics import KIND_NAMES
        name = f"{KIND_NAMES.get(kind, kind)} on {level.upper()}"
        if old is None:
            self.ui.info(f"{_ticks(log.ticks)}. Your best for {name}: {_ticks(self.stats.training_best(kind, level))}.")
            return
        self.ui.ok(f"New training best for {name}: {_ticks(log.ticks)}" + (f" (was {old:g})." if old else "."))
        self.persist()
        self._achievements()

    def _daily_form(self, key: str, day: dt.date, score: int) -> str | None:
        """How a daily score compares with your average over the days before it, if you have enough."""
        first = day - dt.timedelta(days=DAILY_FORM_DAYS)
        past = [r["best"] for seed, r in self.save.scores_between(
            key, daily_seed(first), daily_seed(day - dt.timedelta(days=1))).items()]
        if len(past) < DAILY_FORM_MIN:
            return None
        avg = round(sum(past) / len(past))
        gap = score - avg
        where = (f"{gap:,} above" if gap > 0 else f"{-gap:,} below" if gap < 0 else "right on")
        return f"That's {where} your {DAILY_FORM_DAYS}-day average of {avg:,} ({len(past)} dailies played)."

    def daily_calendar(self) -> None:
        """The last four weeks of dailies on this difficulty, Monday to Sunday."""
        difficulty = self.settings.get("difficulty")
        today = self.today()
        start = today - dt.timedelta(days=today.weekday() + 21)
        days = [start + dt.timedelta(days=i) for i in range(28)]
        key = f"{DAILY_KEY}-{difficulty}"
        played = self.save.scores_between(key, daily_seed(days[0]), daily_seed(days[-1]))
        rows, missed, averages = [], [], []
        for week in range(4):
            cells, scores = [], []
            for day in days[week * 7:(week + 1) * 7]:
                r = played.get(daily_seed(day))
                if day > today:
                    cells.append("")
                elif r is None:
                    cells.append("-")
                    missed.append(day)
                else:
                    scores.append(r["best"])
                    cells.append(f"{r['best']:,}x" if r["cleared"] == 0 else f"{r['best']:,}")
            averages.append(round(sum(scores) / len(scores)) if scores else None)
            rows.append([f"{days[week * 7]:%d %b}"] + cells + [f"{averages[-1]:,}" if scores else "-"])
        self.ui.say(f"DAILY CALENDAR ({difficulty.upper()}): the last four weeks", "accent")
        self.ui.table(["WEEK OF", "MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN", "AVG"], rows)
        self.ui.info("A number is your best score that day; x means you never cleared it; - is a missed day.")
        self.ui.info(f"Played {len(played)} of the last {(today - days[0]).days + 1} days.")
        self.ui.info(_trend(averages[-2], averages[-1]))
        streak = self.stats.daily_streak_on(today)
        self.ui.info(f"Daily streak: {streak} day{'s' if streak != 1 else ''}. "
                     f"Best: {int(self.stats['best_daily_streak'])}. "
                     f"Shields: {int(self.stats['streak_shields'])} (one per {SHIELD_EVERY} days, "
                     f"up to {SHIELD_MAX}).")
        past = [d for d in missed if d != today]
        if past:
            self.ui.info(f"Replay a missed day as practice, e.g. 'd {past[-1].isoformat()}'.")
        self.ui.wait()

    def weekly_log(self) -> None:
        """The last eight weekly gauntlets on this difficulty: the twist and how deep you got."""
        difficulty = self.settings.get("difficulty")
        key, today = f"{gauntlet.WEEKLY_KEY}-{difficulty}", self.today()
        rows, played = [], 0
        for back in range(WEEKLY_LOG):
            day = today - dt.timedelta(weeks=back)
            r = self.save.get_score(key, gauntlet.week_key(day))
            played += r is not None
            result = (f"depth {r['depth']}, {r['best']:,} pts" if r else
                      "not played yet" if back == 0 else "-")
            rows.append([gauntlet.week_code(day) + (" (now)" if back == 0 else ""),
                         gauntlet.MODIFIERS[gauntlet.weekly_modifier(day)].name, result])
        self.ui.say(f"WEEKLY GAUNTLETS ({difficulty.upper()}): the last {WEEKLY_LOG} weeks", "accent")
        self.ui.table(["WEEK", "TWIST", "YOUR BEST"], rows)
        self.ui.info(f"Played {played} of {WEEKLY_LOG}. A week's twist and seed are the same for everyone; "
                     "'w' plays this week's.")
        self.ui.wait()

    def weak_spot_drills(self) -> None:
        """Drills of the challenge the stats call the weak spot, easy first and harder after each clear."""
        from cyberheist.systems import training
        from cyberheist.systems.statistics import KIND_NAMES, WEAK_MIN_TRIES
        kind = self.stats.weak_kind()
        if kind is None:
            self.ui.info(f"No weak spot yet: each challenge type needs {WEAK_MIN_TRIES} tries in missions, "
                         "dailies or gauntlet runs first. The training range ('t') is open meanwhile.")
            return
        self.ui.box(f"WEAK SPOT: {KIND_NAMES[kind].upper()}",
                    [(self.stats.weak_spot() or "").split(" Drill it")[0], "",
                     "Drills start on EASY. A clear steps up a level and a miss steps back down.",
                     "Nothing is paid; only your fastest clears are kept."], role="info")
        level, cleared_on = "easy", {lvl: 0 for lvl in training.LEVELS}
        while True:
            self._drills = getattr(self, "_drills", 0) + 1
            seed = self.rng.fork(f"training-{self._drills}").seed
            stage = training.stage(kind, GameRNG(seed).fork("drill"))
            self.ui.info(f"Level: {level.upper()}")
            log = training.drill(self.ui, seed, self.cfg, stage, level)
            self._note_training(kind, level, log)
            if log.cleared:
                cleared_on[level] += 1
            new = training.next_level(level, log.cleared)
            self.ui.info(("Cleared. " if log.cleared else "Not cleared. ")
                         + (f"Next drill: {new.upper()}." if new != level else f"Staying on {level.upper()}."))
            raw = self.ui.prompt("ENTER = next drill, s = see the solver, b = back", lambda: "b").lower()
            if raw == "s":
                training.walkthrough(self.ui, seed, self.cfg, stage, level)
                raw = self.ui.prompt("ENTER = next drill, b = back", lambda: "b").lower()
            if raw in ("b", "back"):
                done = ", ".join(f"{n} on {lvl.upper()}" for lvl, n in cleared_on.items() if n)
                self.ui.ok(f"Session over. Cleared: {done}." if done else "Session over.")
                return
            level = new

    def _stage_break(self) -> None:
        raw = self.ui.prompt("stage clear: ENTER to continue, P to pause", lambda: "")
        if raw.lower() != "p":
            return
        choice = Menu("PAUSED", [("resume", "Resume mission"), ("abort", "Abort mission (counts as failed)")],
                      allow_back=False).choose(self.ui)
        if choice == "abort":
            raise MissionAborted()

    def _settle(self, m: Mission, r: Any, difficulty: str) -> None:
        prog = self.cfg["progression"]
        p = self.progress[m.mid]
        pl = self.player
        p["attempts"] = p.get("attempts", 0) + 1
        p["checkpoint"] = None
        pl.play_ticks += r.ticks
        speed = r.success and r.ticks < m.par_ticks
        if r.success:
            first = p["status"] != "completed"
            rewards = compute_rewards(m, r.optional_done, r.ghost, speed, r.bonus_credits, prog,
                                      self.cfg["difficulty"][difficulty]["reward_mult"], replay=not first)
            leveled = pl.add_xp(rewards.xp, prog["xp_thresholds"])
            pl.add_credits(rewards.credits)
            pl.adjust_reputation(prog["reputation_success"] + prog["reputation_optional"] * len(r.optional_done))
            pl.record_success(first)
            p["status"] = "completed"
            p["clears"] = p.get("clears", 0) + 1
            p["best_ticks"] = r.ticks if p.get("best_ticks") is None else min(p["best_ticks"], r.ticks)
            p["best_detection"] = r.peak if p.get("best_detection") is None else min(p["best_detection"], r.peak)
            p["optional_done"] = sorted(set(p.get("optional_done", [])) | set(r.optional_done))
            idx = [x.mid for x in self.missions].index(m.mid)
            if idx + 1 < len(self.missions):
                nxt = self.progress[self.missions[idx + 1].mid]
                if nxt["status"] == "locked":
                    nxt["status"] = "available"
            self.ui.alert()
            screens.completion(self.ui, m, r, rewards)
            if leveled:
                self.ui.ok(f"RANK UP: {pl.level} {pl.title(prog['level_titles'])}")
            credits = rewards.credits
        else:
            pl.record_failure()
            pl.adjust_reputation(prog["reputation_fail"])
            self.ui.alert()
            screens.game_over(self.ui, m, r.reason)
            credits = 0
        self.stats.record_stages(r.stages)
        self.stats.record_mission(m.mid, r.success, r.ticks, m.par_ticks, r.peak, r.wrong, r.solved,
                                  len(r.items_used), credits)
        self._adapt()
        self._achievements()
        self.persist()
        self.ui.wait()

    def playtest_file(self, path: Path) -> None:
        """Play one mission file on its own (``--play-mission``): no rewards, no progress."""
        from cyberheist.missions.loader import MissionFileError, load_file
        try:
            self.load()
            if self.player is None:
                self.register()
            try:
                m = load_file(Path(path))
            except MissionFileError as exc:
                self.ui.error(f"{Path(path).name} can't be played:")
                for problem in exc.problems:
                    self.ui.warn(f"  {problem}")
                return
            difficulty = self.settings.get("difficulty")
            screens.briefing(self.ui, m, difficulty)
            self.ui.info("PLAYTEST: nothing is saved, and there are no rewards.")
            r = run_mission(self.ui, self.rng.fork(f"playtest-{m.mid}"), self.cfg, m, difficulty, None, None,
                            None, debrief=self.settings.get("debrief"), tips=self._new_kinds())
            verdict = (f"Playtest complete in {r.ticks:.0f} ticks (par {m.par_ticks}), "
                       f"peak detection {r.peak:.0f}%, {r.wrong} wrong guess(es).") if r.success else r.reason
            self.ui.box("PLAYTEST", [verdict], role="ok" if r.success else "danger")
            self.ui.wait()
        finally:
            self.save.close()

    def _whats_new(self) -> None:
        """Once per update: a box of what changed since this player last saw one."""
        current = news.code(__version__)
        seen = int(self.stats["seen_version"])
        if seen >= current:
            return
        lines = news.since(seen, __version__)
        self.stats.values["seen_version"] = current
        self.persist()
        if lines:
            self.ui.box(f"NEW IN {__version__}", [*lines, "", "Full changelog:", news.CHANGELOG], role="info")

    def _briefing(self) -> None:
        """One or two lines on what's waiting today, said once when a returning player logs in."""
        difficulty, today = self.settings.get("difficulty"), self.today()
        daily = self.save.get_score(f"{DAILY_KEY}-{difficulty}", daily_seed(today))
        streak = self.stats.daily_streak_on(today)
        cleared_today = self.stats["last_daily_day"] == today.toordinal()
        if streak and not cleared_today:
            self.ui.warn(f"Clear today's daily ('d' in MISSION DATABASE) to keep your {streak}-day streak.")
            need = self.stats.shields_needed(today)
            if need:
                self.ui.info(f"{_plural(need, 'streak shield')} will cover the "
                             f"{'day' if need == 1 else 'days'} you missed.")
        elif daily is None:
            self.ui.info("Today's daily is waiting: 'd' in MISSION DATABASE.")
        if self.save.get_score(f"{gauntlet.WEEKLY_KEY}-{difficulty}", gauntlet.week_key(today)) is None:
            mod = gauntlet.MODIFIERS[gauntlet.weekly_modifier(today)]
            self.ui.info(f"This week's gauntlet is a {mod.name} week: 'w' in MISSION DATABASE.")

    def offer_share(self, text: str) -> None:
        """Show the share card; 'c' copies it to the clipboard."""
        from cyberheist.systems import share
        screens.share_card(self.ui, text)
        if self.ui.prompt("c = copy share card, ENTER = continue", lambda: "").lower() == "c":
            self._report_copy(share.copy(text), "Copied to the clipboard.")

    def play_daily(self, past: dt.date | None = None) -> None:
        """Play today's daily challenge and keep the best score per day and difficulty.

        A past day is practice: same puzzles as that day, but nothing is recorded or paid.
        """
        from cyberheist.systems import share
        practice = past is not None
        day = past or self.today()
        seed = run_seed(day)
        m = build_daily(day)
        difficulty = self.settings.get("difficulty")
        screens.briefing(self.ui, m, difficulty)
        if practice:
            self.ui.info(f"PRACTICE: the daily from {day.isoformat()}. No rewards, no record, no streak.")
        else:
            self.ui.info(f"Seed {seed} (puzzle version {DAILY_VERSION}). Everyone on {difficulty.upper()} "
                         "gets this exact run today.")
        if not self.ui.confirm("Begin the daily run?", lambda: "y"):
            self.ui.info("Daily run postponed.")
            return
        self.player.last_seed = seed
        if self.ghost_run and self.ghost_run["day"] == day.isoformat() and self.ghost_run["difficulty"] == difficulty:
            ghost, whose = self.ghost_run, "the ghost"
            self.ui.info(f"Racing the ghost from {self.ghost_path.name if self.ghost_path else 'a file'}: "
                         f"it scored {ghost['score']:,}. You'll see how you compare after each stage.")
        else:
            ghost, whose = recording.best_daily(self._replay_folder(), day.isoformat(), difficulty), "your best run"
            if ghost:
                self.ui.info(f"Ghost loaded: your best run of this daily scored {ghost['score']:,}. "
                             "You'll see how you compare after each stage.")
        splits: list[float] = []

        def between(ctx: MissionContext, n: int) -> None:
            splits.append(round(ctx.ticks, 3))
            if ghost and n < len(ghost["splits"]):
                g = ghost["splits"][n]
                gap = ctx.ticks - g
                self.ui.info(f"Ghost: {whose} finished stage {n + 1} at T {g:.0f}. You're at T "
                             f"{ctx.ticks:.0f}, " + (f"{-gap:.0f} ahead." if gap < 0 else
                                                     f"{gap:.0f} behind." if gap > 0 else "level."))
            self._stage_break()

        tips = self._new_kinds()
        with self._recording("daily", seed, difficulty, tips, day=day.isoformat(), keep=not practice) as rec:
            r = run_mission(self.ui, GameRNG(seed), self.cfg, m, difficulty, self.inventory, None, between,
                            debrief=self.settings.get("debrief"), tips=tips)
            rec["summary"] = recording.mission_summary(r)
            rec["splits"] = splits + [round(r.ticks, 3)] if r.success else splits
            rec["daily_version"] = DAILY_VERSION
            rec["score"] = score_run(r, m.par_ticks).total
        if not r.success:
            screens.game_over(self.ui, m, r.reason)
        breakdown = score_run(r, m.par_ticks)
        if practice:
            screens.daily_score(self.ui, breakdown, breakdown.total, False, practice=True)
            self.persist()
            self.ui.wait()
            return
        best, new_best = self.save.record_score(f"{DAILY_KEY}-{difficulty}", daily_seed(day), breakdown.total,
                                                r.ticks, r.peak, day.isoformat())
        self.save.note_cleared(f"{DAILY_KEY}-{difficulty}", daily_seed(day), r.success)
        screens.daily_score(self.ui, breakdown, best, new_best)
        form = self._daily_form(f"{DAILY_KEY}-{difficulty}", day, breakdown.total)
        if form:
            self.ui.info(form)
        self.ui.info(next_daily(self.now()))
        pl = self.player
        pl.play_ticks += r.ticks
        credits = breakdown.total // 10
        if r.success:
            leveled = pl.add_xp(breakdown.total // 20, self.cfg["progression"]["xp_thresholds"])
            pl.add_credits(credits)
            self.ui.ok(f"Payout: +{breakdown.total // 20} XP, +{credits:,} cr.")
            if leveled:
                self.ui.ok(f"RANK UP: {pl.level} {pl.title(self.cfg['progression']['level_titles'])}")
        self.stats.bump("daily_runs")
        self.stats.values["daily_best"] = max(self.stats["daily_best"], breakdown.total)
        if r.success:
            used, earned = self.stats.record_daily_clear(day)
            n = self.stats.daily_streak_on(day)
            self.ui.ok(f"Daily streak: {n} day{'s' if n != 1 else ''}.")
            if used:
                self.ui.info(f"{_plural(used, 'streak shield')} covered the "
                             f"{'day' if used == 1 else 'days'} you missed. "
                             f"Shields left: {int(self.stats['streak_shields'])}.")
            if earned:
                self.ui.ok(f"Streak shield earned ({int(self.stats['streak_shields'])} held): "
                           "it covers one missed day.")
        self.stats.record_stages(r.stages)
        self.stats.record_mission(0, r.success, r.ticks, m.par_ticks, r.peak, r.wrong, r.solved,
                                  len(r.items_used), credits if r.success else 0)
        self.ui.alert()
        self._adapt()
        self._achievements()
        self.persist()
        cleared = sum(1 for st in r.stages if st.cleared)
        self.offer_share(share.card(f"daily {day.isoformat()}", difficulty, breakdown.total, cleared, r.peak,
                                    total=len(m.stages), unicode=self.ui.theme.unicode,
                                    link=share.play_link(f"daily={day.isoformat()}")))

    def play_gauntlet(self, chosen_seed: int | None = None, weekly: bool = False) -> None:
        """Play the gauntlet.

        A chosen seed is practice: its puzzles can be learned in advance, so it pays
        nothing, sets no record, and neither uses nor benefits from gear. The weekly run
        is the same seed for everyone all week; only the first run each week pays, and
        later runs can still raise the week's best.
        """
        practice = chosen_seed is not None
        difficulty = self.settings.get("difficulty")
        day = self.today()
        modifier = gauntlet.weekly_modifier(day) if weekly else None
        if weekly:
            seed, key, board_seed = (gauntlet.weekly_seed(day), f"{gauntlet.WEEKLY_KEY}-{difficulty}",
                                     gauntlet.week_key(day))
            paid = self.save.get_score(key, board_seed) is None
            mod = gauntlet.MODIFIERS[modifier]
            screens.gauntlet_intro(self.ui, seed, difficulty, False, f"WEEKLY GAUNTLET {gauntlet.week_code(day)}",
                                   f"This week's twist, {mod.name}: {mod.desc} "
                                   + ("First run this week: it pays out." if paid else
                                      "You've claimed this week's reward. Play on to raise your best."))
        else:
            seed = chosen_seed or self.rng.fork(f"gauntlet-{int(self.stats['gauntlet_runs'])}").seed
            key, board_seed, paid = f"{gauntlet.GAUNTLET_KEY}-{difficulty}", seed, not practice
            screens.gauntlet_intro(self.ui, seed, difficulty, practice)
        if not self.ui.confirm("Enter the gauntlet?", lambda: "y"):
            self.ui.info("Gauntlet postponed.")
            return
        self.player.last_seed = seed
        tips = self._new_kinds()
        with self._recording("weekly" if weekly else "gauntlet", seed, difficulty, tips,
                             no_items=practice) as rec:
            rec["modifier"] = modifier
            r = gauntlet.run_gauntlet(self.ui, seed, self.cfg, difficulty, None if practice else self.inventory,
                                      debrief=self.settings.get("debrief"), tips=tips, modifier=modifier)
            rec["summary"] = {"depth": r.depth, "score": r.score, "cashed_out": r.cashed_out}
        xp = int(r.score * self.cfg["gauntlet"]["xp_rate"])
        new_best = leveled = False
        pl, prog = self.player, self.cfg["progression"]
        if weekly:
            # Record even a depth-0 run, so the week's reward counts as claimed.
            _, new_best = self.save.record_score(key, board_seed, r.score, r.ticks, r.peak, day.isoformat(), r.depth,
                                                 gauntlet.build_code(r.perks))
            new_best = new_best and r.depth > 0
        elif not practice and r.depth:
            top = self.save.load_top_scores(key, limit=1)
            new_best = not top or r.score > top[0]["best"]
            self.save.record_score(key, board_seed, r.score, r.ticks, r.peak, day.isoformat(), r.depth,
                                   gauntlet.build_code(r.perks))
        if not practice:
            if paid:
                leveled = pl.add_xp(xp, prog["xp_thresholds"])
                pl.add_credits(r.credits)
            pl.play_ticks += r.ticks
            self.stats.record_stages(r.stages)
            self.stats.record_gauntlet(r.depth, r.ticks, r.peak, r.wrong, r.solved, len(r.items_used),
                                       r.credits if paid else 0, twist=modifier)
        self.ui.alert()
        screens.gauntlet_result(self.ui, r, seed, xp, practice, new_best, paid=paid, weekly=weekly)
        if not weekly and not practice and r.depth:
            place, runs = self.save.rank_of(key, r.score)
            if runs >= 3:
                self.ui.info(f"That score ranks #{place} of your {runs} gauntlet seeds on {difficulty.upper()}.")
        if leveled:
            self.ui.ok(f"RANK UP: {pl.level} {pl.title(prog['level_titles'])}")
        self._achievements()
        self.persist()
        if weekly:
            from cyberheist.systems import share
            self.offer_share(share.card(f"weekly {gauntlet.week_code(day)}", difficulty, r.score, r.depth, r.peak,
                                        unicode=self.ui.theme.unicode, link=share.play_link("weekly")))
        else:
            self.ui.wait()

    @contextlib.contextmanager
    def _recording(self, kind: str, seed: int, difficulty: str, tips: set[str], mission: Any = None,
                   day: str = "", keep: bool = True, no_items: bool = False) -> Iterator[dict[str, Any]]:
        """Record the answers typed during a run, then save them so the run can be replayed."""
        if kind == "mission" and mission is None:          # a resumed checkpoint can't replay from the start
            keep = False
        data: dict[str, Any] = {"kind": kind, "seed": seed, "difficulty": difficulty, "tips": sorted(tips),
                                "debrief": self.settings.get("debrief"), "theme": self.settings.get("theme"),
                                "inventory": None if no_items else self.inventory.to_rows(), "day": day,
                                "mission": recording.mission_data(mission) if mission is not None else None}
        original = self.ui.io
        recorder = recording.RecordingIO(original)
        self.ui.io = recorder
        try:
            yield data
        finally:
            self.ui.io = original
        if keep and "summary" in data:
            data["inputs"] = recorder.inputs
            try:
                recording.save(self._replay_folder(), data)
            except OSError:
                self.ui.warn("Couldn't save a recording of this run.")

    def replay_library(self) -> None:
        """The newest recorded runs and the kept ones, newest first; pick one to watch it again."""
        folder = self._replay_folder()
        runs = recording.library(folder, REPLAY_LIST)
        if not runs:
            self.ui.info("No recorded runs yet. Every mission, daily and gauntlet run is recorded.")
            return
        show = True
        while True:
            if show:
                rows = [(f"{n:02d}" + ("*" if recording.is_kept(path) else ""), *recording.describe(path))
                        for n, path in enumerate(runs, 1)]
                self.ui.say("RECORDED RUNS (newest first)", "accent")
                self.ui.table(["#", "WHEN", "RUN", "RESULT"], rows)
                self.ui.info(f"* = kept: never deleted. Only the newest {recording.KEEP} other runs are stored.")
                self.ui.info("'k 2' keeps run 2 (again to stop). '2 slow' or '2 fast' sets the speed.")
                show = False
            raw = self.ui.prompt("number to watch, k N = keep, b = back", lambda: "b").strip().lower()
            if raw in ("b", "back", ""):
                return
            pick, _, pace = raw.partition(" ")
            if pick == "k" and pace.strip().isdigit() and 1 <= int(pace) <= len(runs):
                n = int(pace) - 1
                keep = not recording.is_kept(runs[n])
                try:
                    runs[n] = recording.set_kept(runs[n], keep)
                except OSError:
                    self.ui.warn("Couldn't change that recording.")
                    continue
                self.ui.ok(f"Run {n + 1:02d} " + ("kept: it won't be deleted to make room." if keep else
                                                   "is no longer kept; it goes when it's older than "
                                                   f"the newest {recording.KEEP}."))
                show = True
                continue
            if pick.isdigit() and 1 <= int(pick) <= len(runs) and pace.strip() in ("", *REPLAY_SPEEDS):
                break
            self.ui.warn(f"Pick 1-{len(runs)} (add 'slow' or 'fast'), 'k N' to keep one, or 'b'.")
        path = runs[int(pick) - 1]
        speed = REPLAY_SPEEDS[pace.strip() or ("normal" if self.settings.get("animations") else "fast")]
        try:
            recording.replay(path, self.ui.io, speed)
        except (ValueError, KeyError, TypeError) as exc:
            self.ui.warn(f"{path.name} can't be replayed: {exc}")
            return
        except KeyboardInterrupt:
            self.ui.blank()
            self.ui.info("Replay stopped.")
            return
        self.ui.ok("Replay finished. Nothing in your save changed.")
        self.ui.wait()

    def _replay_folder(self) -> Path:
        """Where recorded runs are kept: a ``replays`` folder next to the save."""
        return Path(self.save.path).parent / "replays"

    def _new_kinds(self) -> set[str]:
        """Stage types the player has never cleared, so they get a first-time tip."""
        return {kind for kind, key in STAGE_KEYS.items() if not self.stats[key]}

    def _adapt(self) -> None:
        """With adaptive difficulty on, step the setting after repeated failures or clean wins."""
        if not self.settings.get("adaptive"):
            return
        current = self.settings.get("difficulty")
        new = adaptive.suggest(current, self.stats)
        if new is None:
            return
        self.settings.set("difficulty", new)
        self.stats.values["fail_streak"] = 0
        self.stats.values["clean_streak"] = 0
        direction = "down" if adaptive.ORDER.index(new) < adaptive.ORDER.index(current) else "up"
        self.ui.info(f"Adaptive difficulty: stepping {direction} to {new.upper()}.")

    def _achievements(self) -> None:
        new = self.tracker.evaluate(self.stats)
        if new:
            notify(self.ui, new)
            self.persist()
        closer = self.tracker.closer(self._seen, self.stats)
        if closer:
            self.ui.info("Closer: " + ", ".join(f"{a.name} {cur}/{tgt}" for a, cur, tgt in closer) + ".")
        self._seen = self.tracker.snapshot(self.stats)

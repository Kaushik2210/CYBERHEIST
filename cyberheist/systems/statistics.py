"""Lifetime statistics counters, saved as key/value rows."""
from __future__ import annotations

import datetime as dt
from collections.abc import Iterable, Mapping
from typing import Any

KEYS = (
    "missions_attempted", "missions_won", "missions_failed", "streak", "best_streak",
    "ciphers_solved", "firewalls_cracked", "passwords_cracked", "networks_mapped", "escapes",
    "wrong_guesses", "items_bought", "items_used", "ticks_total", "ghost_runs", "speed_runs",
    "credits_earned", "highest_detection", "mission10_clears",
    "fail_streak", "clean_streak", "daily_runs", "daily_best",
    "gauntlet_runs", "gauntlet_best_depth",
    "daily_streak", "best_daily_streak", "last_daily_day", "audits_cleared", "logic_locks_opened", "circuits_routed",
    "seen_version",         # the game version whose "what's new" note was last shown (news.code)
    "streak_shields",       # held shields: each covers one missed day of the daily streak
    "shields_used",         # shields ever spent keeping a daily streak alive
)
SHIELD_EVERY = 7            # a streak earns a shield every this many days
SHIELD_MAX = 2
CLEAN_PEAK = 40
STAGE_KEYS = {"cipher": "ciphers_solved", "firewall": "firewalls_cracked", "password": "passwords_cracked",
              "network": "networks_mapped", "escape": "escapes", "audit": "audits_cleared",
              "logic": "logic_locks_opened", "circuit": "circuits_routed"}
KIND_NAMES = {"cipher": "Cipher", "firewall": "Firewall", "password": "Password", "network": "Network",
              "escape": "Escape", "audit": "Log audit", "logic": "Logic lock", "circuit": "Circuit"}
KIND_FIELDS = ("tried", "cleared", "ticks", "wrong", "hints")
KIND_KEYS = tuple(f"kind_{k}_{f}" for k in STAGE_KEYS for f in KIND_FIELDS)
# The weekly gauntlet's twists (gauntlet.MODIFIERS; a test keeps the two in step).
TWISTS = {"heat_wave": "Heat Wave", "short_fuse": "Short Fuse", "cold_snap": "Cold Snap", "hot_start": "Hot Start"}
TWIST_KEYS = tuple(f"twist_{t}_depth" for t in TWISTS)
TWIST_GOAL = 10             # the depth a twist achievement asks for
# Training range bests: fewest ticks to clear each challenge type per difficulty (0 = none yet).
TRAIN_LEVELS = ("easy", "normal", "hard")
TRAIN_KEYS = tuple(f"train_{k}_{lvl}_ticks" for k in STAGE_KEYS for lvl in TRAIN_LEVELS)
WEAK_MIN_TRIES = 3          # a challenge needs this many attempts before it can be called a weak spot


class Statistics:
    """Counters for the dashboard and for achievement progress."""

    def __init__(self, rows: Mapping[str, float] | None = None) -> None:
        """Start from saved rows; unknown keys are ignored, missing ones start at zero."""
        self.values: dict[str, float] = {k: 0.0 for k in KEYS + KIND_KEYS + TWIST_KEYS + TRAIN_KEYS}
        for k, v in (rows or {}).items():
            if k in self.values:
                self.values[k] = max(0.0, float(v))

    def __getitem__(self, key: str) -> float:
        if key == "twists_weathered":
            return float(sum(1 for k in TWIST_KEYS if self.values[k] >= TWIST_GOAL))
        if key == "challenge_types_cleared":
            return float(sum(1 for k in STAGE_KEYS.values() if self.values[k] > 0))
        if key == "training_types":
            return float(sum(1 for k in STAGE_KEYS if any(self.training_best(k, lvl) for lvl in TRAIN_LEVELS)))
        return self.values[key]

    def training_best(self, kind: str, level: str) -> float:
        """Fewest ticks you've cleared this drill in on this difficulty, or 0 if never."""
        return self.values.get(f"train_{kind}_{level}_ticks", 0.0)

    def record_training(self, kind: str, level: str, ticks: float) -> float | None:
        """Note a cleared drill. Returns the old best if this beat it (0 if it was the first), else None."""
        key = f"train_{kind}_{level}_ticks"
        if key not in self.values or ticks <= 0:
            return None
        old = self.values[key]
        if old and ticks >= old:
            return None
        self.values[key] = round(ticks, 1)
        return old

    def bump(self, key: str, amount: float = 1) -> None:
        """Increase a counter."""
        self.values[key] += amount

    def record_mission(self, mission_id: int, success: bool, ticks: float, par_ticks: float,
                       peak_detection: float, wrong_guesses: int, solved: Mapping[str, int],
                       items_used: int, credits_earned: int = 0) -> None:
        """Fold one finished mission (won or lost) into the counters."""
        v = self.values
        v["missions_attempted"] += 1
        v["ticks_total"] += ticks
        v["wrong_guesses"] += wrong_guesses
        v["items_used"] += items_used
        v["highest_detection"] = max(v["highest_detection"], peak_detection)
        for stage, n in solved.items():
            if stage in STAGE_KEYS:
                v[STAGE_KEYS[stage]] += n
        if success:
            v["missions_won"] += 1
            v["streak"] += 1
            v["fail_streak"] = 0
            v["clean_streak"] = v["clean_streak"] + 1 if peak_detection < CLEAN_PEAK else 0
            v["best_streak"] = max(v["best_streak"], v["streak"])
            v["credits_earned"] += credits_earned
            if peak_detection == 0:
                v["ghost_runs"] += 1
            if ticks < par_ticks:
                v["speed_runs"] += 1
            if mission_id == 10:
                v["mission10_clears"] += 1
        else:
            v["missions_failed"] += 1
            v["streak"] = 0
            v["fail_streak"] += 1
            v["clean_streak"] = 0

    def record_daily_clear(self, day: dt.date) -> tuple[int, bool]:
        """Count a cleared daily toward the streak of consecutive days.

        Missed days are covered by held shields, one each, if there are enough. Returns (shields
        used, whether this clear earned one).
        """
        v, today = self.values, day.toordinal()
        if v["last_daily_day"] == today:
            return 0, False
        missed = today - int(v["last_daily_day"]) - 1
        used = 0
        if v["last_daily_day"] and 0 <= missed <= v["streak_shields"]:
            used = missed
            v["streak_shields"] -= used
            v["shields_used"] += used
            v["daily_streak"] += 1
        else:
            v["daily_streak"] = 1
        v["last_daily_day"] = today
        v["best_daily_streak"] = max(v["best_daily_streak"], v["daily_streak"])
        earned = v["daily_streak"] % SHIELD_EVERY == 0 and v["streak_shields"] < SHIELD_MAX
        if earned:
            v["streak_shields"] += 1
        return used, earned

    def daily_streak_on(self, day: dt.date) -> int:
        """The streak as of ``day``: alive if the days missed since the last clear can all be covered."""
        v = self.values
        missed = day.toordinal() - int(v["last_daily_day"]) - 1
        return int(v["daily_streak"]) if v["last_daily_day"] and missed <= v["streak_shields"] else 0

    def shields_needed(self, day: dt.date) -> int:
        """Shields a clear on ``day`` would use (0 if it was played yesterday or today)."""
        return max(0, day.toordinal() - int(self.values["last_daily_day"]) - 1) if self.values["last_daily_day"] else 0

    def record_gauntlet(self, depth: int, ticks: float, peak_detection: float, wrong_guesses: int,
                        solved: Mapping[str, int], items_used: int, credits_earned: int,
                        twist: str | None = None) -> None:
        """Fold in one gauntlet run.

        Nearly every run ends in capture, so it never counts as a mission won or lost:
        that would wreck the win rate, the streaks and adaptive difficulty.
        """
        v = self.values
        v["gauntlet_runs"] += 1
        v["gauntlet_best_depth"] = max(v["gauntlet_best_depth"], depth)
        if twist in TWISTS:
            key = f"twist_{twist}_depth"
            v[key] = max(v[key], depth)
        v["ticks_total"] += ticks
        v["wrong_guesses"] += wrong_guesses
        v["items_used"] += items_used
        v["credits_earned"] += credits_earned
        v["highest_detection"] = max(v["highest_detection"], peak_detection)
        for stage, n in solved.items():
            if stage in STAGE_KEYS:
                v[STAGE_KEYS[stage]] += n

    def record_stages(self, logs: Iterable[Any]) -> None:
        """Fold per-challenge results (debrief StageLogs) into the challenge stats.

        Ticks only count for cleared stages, so the average is "how long a clear takes".
        """
        v = self.values
        for log in logs:
            if log.kind not in STAGE_KEYS:
                continue
            key = f"kind_{log.kind}_"
            v[key + "tried"] += 1
            v[key + "wrong"] += log.wrong
            v[key + "hints"] += log.hints
            if log.cleared:
                v[key + "cleared"] += 1
                v[key + "ticks"] += log.ticks

    def challenge_rows(self) -> list[tuple[str, str, str, str, str, str]]:
        """One row per challenge played: name, tried, clear rate, average ticks, wrong and hints per try."""
        v, rows = self.values, []
        for kind, name in KIND_NAMES.items():
            key = f"kind_{kind}_"
            tried, cleared = int(v[key + "tried"]), int(v[key + "cleared"])
            if not tried:
                continue
            rows.append((name, str(tried), f"{100 * cleared / tried:.0f}%",
                         f"{v[key + 'ticks'] / cleared:.0f}" if cleared else "-",
                         f"{v[key + 'wrong'] / tried:.1f}", f"{v[key + 'hints'] / tried:.1f}"))
        return rows

    def weak_kind(self) -> str | None:
        """The challenge type that goes worst (lowest clear rate, then most wrong guesses), or None."""
        found = self._weakest()
        return found[1] if found else None

    def _weakest(self) -> tuple[tuple[float, float], str, str] | None:
        v, worst = self.values, None
        for kind, name in KIND_NAMES.items():
            key = f"kind_{kind}_"
            tried = v[key + "tried"]
            if tried < WEAK_MIN_TRIES:
                continue
            rank = (v[key + "cleared"] / tried, -v[key + "wrong"] / tried)
            if worst is None or rank < worst[0]:
                worst = (rank, kind, name)
        return worst

    def weak_spot(self) -> str | None:
        """Advice about the challenge that goes worst, or None until there's enough play to say."""
        found = self._weakest()
        if found is None:
            return None
        (rate, neg_wrong), _, name = found
        return (f"Weak spot: {name}. You clear {100 * rate:.0f}% of them with {-neg_wrong:.1f} wrong guesses "
                f"a try. Drill it with 't w' in the mission database.")

    def training_rows(self) -> list[tuple[str, ...]]:
        """One row per challenge with a training best: its name, then the best per difficulty ('-' if none)."""
        rows = []
        for kind, name in KIND_NAMES.items():
            bests = [self.training_best(kind, lvl) for lvl in TRAIN_LEVELS]
            if any(bests):
                rows.append((name, *(f"{b:.0f}" if b else "-" for b in bests)))
        return rows

    def dashboard_rows(self, day: dt.date | None = None) -> list[tuple[str, str]]:
        """Label/value pairs for the statistics screen. With ``day``, a broken daily streak shows as 0."""
        v = self.values
        daily = self.daily_streak_on(day) if day else int(v["daily_streak"])
        won, tried = int(v["missions_won"]), int(v["missions_attempted"])
        rate = f"{100 * won / tried:.0f}%" if tried else "-"
        return [
            ("Missions won / attempted", f"{won} / {tried} ({rate})"),
            ("Current / best no-fail streak", f"{int(v['streak'])} / {int(v['best_streak'])}"),
            ("Ciphers solved", str(int(v["ciphers_solved"]))),
            ("Firewalls cracked", str(int(v["firewalls_cracked"]))),
            ("Passwords recovered", str(int(v["passwords_cracked"]))),
            ("Networks mapped", str(int(v["networks_mapped"]))),
            ("Escapes", str(int(v["escapes"]))),
            ("Logs audited", str(int(v["audits_cleared"]))),
            ("Logic locks opened", str(int(v["logic_locks_opened"]))),
            ("Circuits routed", str(int(v["circuits_routed"]))),
            ("Wrong guesses", str(int(v["wrong_guesses"]))),
            ("Ghost runs / speed runs", f"{int(v['ghost_runs'])} / {int(v['speed_runs'])}"),
            ("Items bought / used", f"{int(v['items_bought'])} / {int(v['items_used'])}"),
            ("Highest detection reached", f"{v['highest_detection']:.0f}%"),
            ("Total mission ticks", f"{v['ticks_total']:.0f}"),
            ("Credits earned", f"{int(v['credits_earned']):,}"),
            ("Daily runs / best daily score", f"{int(v['daily_runs'])} / {int(v['daily_best'])}"),
            ("Daily streak / best", f"{daily} / {int(v['best_daily_streak'])}"),
            ("Streak shields held", f"{int(v['streak_shields'])} of {SHIELD_MAX}"),
            ("Gauntlet runs / deepest", f"{int(v['gauntlet_runs'])} / {int(v['gauntlet_best_depth'])}"),
        ]

    def to_rows(self) -> dict[str, float]:
        """Copy for saving."""
        return dict(self.values)

"""Lifetime statistics counters, saved as key/value rows."""
from __future__ import annotations

import datetime as dt
from collections.abc import Mapping

KEYS = (
    "missions_attempted", "missions_won", "missions_failed", "streak", "best_streak",
    "ciphers_solved", "firewalls_cracked", "passwords_cracked", "networks_mapped", "escapes",
    "wrong_guesses", "items_bought", "items_used", "ticks_total", "ghost_runs", "speed_runs",
    "credits_earned", "highest_detection", "mission10_clears",
    "fail_streak", "clean_streak", "daily_runs", "daily_best",
    "gauntlet_runs", "gauntlet_best_depth",
    "daily_streak", "best_daily_streak", "last_daily_day", "audits_cleared", "logic_locks_opened", "circuits_routed",
)
CLEAN_PEAK = 40
STAGE_KEYS = {"cipher": "ciphers_solved", "firewall": "firewalls_cracked", "password": "passwords_cracked",
              "network": "networks_mapped", "escape": "escapes", "audit": "audits_cleared",
              "logic": "logic_locks_opened", "circuit": "circuits_routed"}


class Statistics:
    """Counters for the dashboard and for achievement progress."""

    def __init__(self, rows: Mapping[str, float] | None = None) -> None:
        """Start from saved rows; unknown keys are ignored, missing ones start at zero."""
        self.values: dict[str, float] = {k: 0.0 for k in KEYS}
        for k, v in (rows or {}).items():
            if k in self.values:
                self.values[k] = max(0.0, float(v))

    def __getitem__(self, key: str) -> float:
        if key == "challenge_types_cleared":
            return float(sum(1 for k in STAGE_KEYS.values() if self.values[k] > 0))
        return self.values[key]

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

    def record_daily_clear(self, day: dt.date) -> None:
        """Count a cleared daily toward the streak of consecutive days."""
        v, today = self.values, day.toordinal()
        if v["last_daily_day"] == today:
            return
        v["daily_streak"] = v["daily_streak"] + 1 if v["last_daily_day"] == today - 1 else 1
        v["last_daily_day"] = today
        v["best_daily_streak"] = max(v["best_daily_streak"], v["daily_streak"])

    def daily_streak_on(self, day: dt.date) -> int:
        """The streak as of ``day``: still alive if the last clear was today or yesterday."""
        v = self.values
        return int(v["daily_streak"]) if day.toordinal() - v["last_daily_day"] in (0, 1) else 0

    def record_gauntlet(self, depth: int, ticks: float, peak_detection: float, wrong_guesses: int,
                        solved: Mapping[str, int], items_used: int, credits_earned: int) -> None:
        """Fold in one gauntlet run.

        Nearly every run ends in capture, so it never counts as a mission won or lost:
        that would wreck the win rate, the streaks and adaptive difficulty.
        """
        v = self.values
        v["gauntlet_runs"] += 1
        v["gauntlet_best_depth"] = max(v["gauntlet_best_depth"], depth)
        v["ticks_total"] += ticks
        v["wrong_guesses"] += wrong_guesses
        v["items_used"] += items_used
        v["credits_earned"] += credits_earned
        v["highest_detection"] = max(v["highest_detection"], peak_detection)
        for stage, n in solved.items():
            if stage in STAGE_KEYS:
                v[STAGE_KEYS[stage]] += n

    def dashboard_rows(self) -> list[tuple[str, str]]:
        """Label/value pairs for the statistics screen."""
        v = self.values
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
            ("Daily streak / best", f"{int(v['daily_streak'])} / {int(v['best_daily_streak'])}"),
            ("Gauntlet runs / deepest", f"{int(v['gauntlet_runs'])} / {int(v['gauntlet_best_depth'])}"),
        ]

    def to_rows(self) -> dict[str, float]:
        """Copy for saving."""
        return dict(self.values)

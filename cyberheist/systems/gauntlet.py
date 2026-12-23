"""Gauntlet: an endless run that keeps getting harder, with a perk after every stage."""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from typing import Any
from collections.abc import Iterable

from cyberheist.core.rng import GameRNG
from cyberheist.core.state import MissionFailed
from cyberheist.interface import screens
from cyberheist.interface.ui import UI
from cyberheist.missions.mission_runner import MissionContext, play_stage
from cyberheist.systems.debrief import StageLog, biggest_leak
from cyberheist.systems.inventory import Inventory

# Bump this when stages, perks or balance change enough that old scores aren't comparable.
# Each version keeps its own score boards.
GAUNTLET_VERSION = 3       # 2: log audits joined every block; 3: logic locks and circuits too
GAUNTLET_KEY = f"gauntlet-v{GAUNTLET_VERSION}"
WEEKLY_KEY = f"weekly-v{GAUNTLET_VERSION}m"      # "m": weekly runs have a modifier
MAX_SEED = 0x7FFFFFFF

BLOCK = ("network", "firewall", "cipher", "password", "audit", "logic", "circuit", "escape")
LABELS = {"network": "Grid sector", "firewall": "Barrier", "cipher": "Signal",
          "password": "Vault login", "audit": "Audit trail", "logic": "Relay lock",
          "circuit": "Patch bay", "escape": "Lockdown"}
# Cipher kinds by tier: quick ones first, then the ones that need real analysis.
CIPHER_TIERS = (("caesar", "hex", "binary"), ("pattern", "substitution", "vigenere"),
                ("vigenere", "layered", "substitution", "pattern"))


def parse_seed(text: str) -> int | None:
    """A typed-in seed, or None if it isn't a whole number from 1 to MAX_SEED."""
    if not (text.isascii() and text.isdigit() and len(text) <= 10):
        return None
    seed = int(text)
    return seed if 1 <= seed <= MAX_SEED else None


def week_code(day: dt.date) -> str:
    """The ISO week a day falls in, e.g. '2026-W50'. Weeks run Monday to Sunday."""
    year, week, _ = day.isocalendar()
    return f"{year}-W{week:02d}"


def week_key(day: dt.date) -> int:
    """The week as a number for the score board, e.g. 202650."""
    year, week, _ = day.isocalendar()
    return year * 100 + week


def weekly_seed(day: dt.date) -> int:
    """The seed everyone plays this week: the week plus the gauntlet version, e.g. 20265001."""
    return week_key(day) * 100 + GAUNTLET_VERSION


@dataclass(frozen=True)
class Modifier:
    """The weekly gauntlet's twist for the week. Defaults change nothing."""

    name: str
    desc: str
    threat_mult: float = 1.0      # detection rises this much faster at every depth
    grace_mult: float = 1.0       # share of the usual quiet ticks per stage
    cool_twice: bool = False      # cool off twice after each stage
    overdrive_start: int = 0      # depths of Overdrive the run starts with
    points_mult: float = 1.0


MODIFIERS: dict[str, Modifier] = {
    "heat_wave": Modifier("Heat Wave", "Detection rises 25% faster at every depth. Points x1.5.",
                          threat_mult=1.25, points_mult=1.5),
    "short_fuse": Modifier("Short Fuse", "Half the quiet ticks on every stage. Points x1.25.",
                           grace_mult=0.5, points_mult=1.25),
    "cold_snap": Modifier("Cold Snap", "Detection cools off twice after every stage.", cool_twice=True),
    "hot_start": Modifier("Hot Start", "The run starts in Overdrive: double points and faster "
                          "detection for the first three depths.", overdrive_start=3),
}


def weekly_modifier(day: dt.date) -> str:
    """This week's modifier id, the same for everyone."""
    return GameRNG(weekly_seed(day)).fork("modifier").choice(sorted(MODIFIERS))


def stage_for(seed: int, depth: int) -> dict[str, Any]:
    """The stage at ``depth`` (1-based). Depends only on the seed and depth.

    Each block of depths holds every stage type once, in a shuffled order. Puzzles
    get bigger each block up to a ceiling; after that only the threat keeps rising.
    """
    tier, slot = divmod(depth - 1, len(BLOCK))
    kinds = list(BLOCK)
    GameRNG(seed).fork(f"block-{tier}").shuffle(kinds)
    kind = kinds[slot]
    if kind == "network":
        params: dict[str, Any] = {"hidden": min(2, 1 + tier)}
    elif kind == "firewall":
        params = {"pool": min(7, 6 + tier), "length": 4}
    elif kind == "cipher":
        options = CIPHER_TIERS[min(tier, len(CIPHER_TIERS) - 1)]
        params = {"kind": GameRNG(seed).fork(f"cipher-{depth}").choice(options)}
    elif kind == "password":
        params = {"digits": min(3, 2 + tier)}
    elif kind == "audit":
        params = {"lines": min(16, 8 + 4 * tier), "rules": min(4, 2 + tier)}
    elif kind == "logic":
        params = {"size": min(5, 3 + tier)}
    elif kind == "circuit":
        params = {"size": min(7, 5 + tier), "pairs": min(4, 2 + tier)}
    else:
        params = {"rounds": min(6, 3 + tier)}
    return {"type": kind, "label": LABELS[kind], "params": params}


# -- perks ------------------------------------------------------------------------------
@dataclass(frozen=True)
class Perk:
    """One perk. ``limit`` caps how often it can be taken in a run (None = no cap).

    Every permanent perk is capped, so no build can outgrow the rising threat.
    """

    name: str
    desc: str
    limit: int | None = None
    code: str = ""


PERKS: dict[str, Perk] = {
    "cold_trail": Perk("Cold Trail", "Detection -{cold_trail} right now.", code="CLD"),
    "intel": Perk("Intel Cache", "+{intel_reveals} reveals ('use intel' on a lock or cipher).", code="INT"),
    "decoy": Perk("Decoy Beacon", "Absorbs the next security patrol alarm.", code="DCY"),
    "dampener": Perk("Signal Dampener", "All detection gains x{dampener_mult}.", 3, "DMP"),
    "overclock": Perk("Overclock", "All tick costs x{overclock_mult}.", 3, "OVC"),
    "slow_clock": Perk("Slow Clock", "+{slow_clock_ticks} grace ticks every stage.", 3, "SLW"),
    "deep_freeze": Perk("Deep Freeze", "Cool off {deep_freeze} more after every stage.", 3, "FRZ"),
    "spare_key": Perk("Spare Key", "+1 attempt on firewalls, ciphers, passwords.", 2, "KEY"),
}
# Offered now and then instead of a third perk; it trades safety for points.
OVERDRIVE = Perk("Overdrive", "RISKY: double points for {overdrive_depths} depths, "
                 "detection x{overdrive_threat} meanwhile.", code="OVD")
ALL_PERKS = {**PERKS, "overdrive": OVERDRIVE}


def build_text(perks: dict[str, int]) -> str:
    """A run's perks in full, for the result card."""
    parts = [ALL_PERKS[p].name + (f" x{n}" if n > 1 else "") for p, n in perks.items() if p in ALL_PERKS]
    return ", ".join(parts) or "no perks"


def build_code(perks: dict[str, int]) -> str:
    """A run's perks in a few characters, for the score board."""
    return " ".join(f"{ALL_PERKS[p].code}{n}" for p, n in perks.items() if p in ALL_PERKS) or "-"


def risk_offer(seed: int, depth: int, active: bool) -> bool:
    """Whether the break after ``depth`` offers Overdrive (about one break in four, never while active)."""
    return depth >= 2 and not active and GameRNG(seed).fork(f"risk-{depth}").chance(0.25)


def offers(seed: int, depth: int, owned: dict[str, int]) -> list[str]:
    """Three different perk ids to choose from after clearing ``depth``, skipping maxed ones."""
    order = list(PERKS)
    GameRNG(seed).fork(f"perks-{depth}").shuffle(order)
    return [pid for pid in order if (cap := PERKS[pid].limit) is None or owned.get(pid, 0) < cap][:3]


# -- the run ----------------------------------------------------------------------------
@dataclass
class GauntletResult:
    """Outcome of one gauntlet run. ``depth`` counts cleared stages."""

    depth: int
    score: int
    credits: int
    cashed_out: bool
    reason: str
    ticks: float
    peak: float
    wrong: int
    bonus_credits: int
    perks: dict[str, int]
    solved: dict[str, int]
    items_used: list[str]
    stages: list[StageLog] = field(default_factory=list)

    @property
    def build(self) -> str:
        """The perks taken, in full."""
        return build_text(self.perks)


def new_context(ui: UI, seed: int, cfg: dict[str, Any], difficulty: str,
                inventory: Inventory | None = None) -> MissionContext:
    """A mission context for a gauntlet run (the clock limits are set per stage)."""
    return MissionContext(ui, GameRNG(seed), cfg, difficulty, inventory=inventory, events=True)


class Run:
    """Applies the rising threat and the chosen perks to a mission context."""

    def __init__(self, ctx: MissionContext, seed: int, modifier: str | None = None) -> None:
        """Remember the starting modifiers, which every later depth scales from."""
        self.ctx, self.seed = ctx, seed
        self.cfg = ctx.cfg["gauntlet"]
        self.mod = MODIFIERS[modifier] if modifier else Modifier("", "")
        self.perks: dict[str, int] = {}
        self.base_mult, self.base_tick = ctx.meter.mult, ctx.tick_mult
        self.overdrive = self.mod.overdrive_start        # depths of Overdrive left

    def take(self, pid: str) -> None:
        """Take a perk. Instant perks act now; the rest apply when the next stage starts."""
        self.perks[pid] = self.perks.get(pid, 0) + 1
        if pid == "cold_trail":
            self.ctx.meter.reduce(self.cfg["cold_trail"])
        elif pid == "intel":
            self.ctx.free_reveals += self.cfg["intel_reveals"]
        elif pid == "decoy":
            self.ctx.meter.mask_charges += 1
        elif pid == "overdrive":
            self.overdrive = self.cfg["overdrive_depths"]

    def threat(self, depth: int) -> float:
        """How much faster detection rises at ``depth``, before perks."""
        return (1 + self.cfg["threat_per_depth"][self.ctx.difficulty] * (depth - 1)) * self.mod.threat_mult

    def enter(self, depth: int) -> None:
        """Set up the stage at ``depth``: its own puzzles and clock, and the current threat.

        The stage players fork their puzzles by stage type, so without a fresh RNG here
        every firewall in a run would be the same firewall.
        """
        ctx, cfg = self.ctx, self.cfg
        stacks = {pid: self.perks.get(pid, 0) for pid in PERKS}
        ctx.rng = GameRNG(self.seed).fork(f"depth-{depth}")
        ctx.meter.mult = self.base_mult * self.threat(depth) * cfg["dampener_mult"] ** stacks["dampener"]
        if self.overdrive:
            ctx.meter.mult *= cfg["overdrive_threat"]
        ctx.tick_mult = self.base_tick * cfg["overclock_mult"] ** stacks["overclock"]
        ctx.extra_attempts = stacks["spare_key"]
        grace = cfg["base_grace"] + ctx.diff["grace_bonus"] - cfg["grace_drop_per_depth"] * (depth - 1)
        ctx.grace = (ctx.ticks + max(cfg["min_grace"], grace) * self.mod.grace_mult
                     + cfg["slow_clock_ticks"] * stacks["slow_clock"])
        ctx.max_ticks = round(ctx.ticks + cfg["stage_tick_limit"])

    def cool(self) -> None:
        """Cool off after a cleared stage."""
        self.ctx.cooldown()
        if self.mod.cool_twice:
            self.ctx.cooldown()
        self.ctx.meter.reduce(self.cfg["deep_freeze"] * self.perks.get("deep_freeze", 0))

    def points(self, depth: int, wrong: int) -> int:
        """Points for clearing ``depth`` (doubled while Overdrive is on)."""
        base = (self.cfg["score_base"] + self.cfg["score_step"] * (depth - 1)
                + (self.cfg["clean_bonus"] if wrong == 0 else 0))
        return round(base * (2 if self.overdrive else 1) * self.mod.points_mult)

    def cleared(self) -> None:
        """A stage was cleared: Overdrive counts down."""
        self.overdrive = max(0, self.overdrive - 1)


    def payout(self, score: int, caught: bool) -> int:
        """Credits for ending the run now: a share of the score plus anything found on the way."""
        full = int(score * self.cfg["payout_rate"]) + self.ctx.bonus_credits
        return int(full * self.cfg["caught_payout"]) if caught else full


def _choose(ui: UI, run: Run, depth: int, score: int) -> str | None:
    """The break after a stage: returns a perk id, or None to cash out."""
    choices = offers(run.seed, depth, run.perks)
    if risk_offer(run.seed, depth, active=bool(run.overdrive)):
        choices = choices[:2] + ["overdrive"]
    bank, kept = run.payout(score, caught=False), run.payout(score, caught=True)
    lines = [f"Score {score:,}  |  Detection {run.ctx.meter.level:.0f}%  |  "
             f"Next: depth {depth + 1}, threat x{run.threat(depth + 1):.2f}", ""]
    for i, pid in enumerate(choices, 1):
        perk, have = ALL_PERKS[pid], run.perks.get(pid, 0)
        owned = f" [{have}/{perk.limit}]" if perk.limit else ""
        text = f"{i}. {perk.name}: {perk.desc.format(**run.cfg)}{owned}"
        lines.append(ui.paint(text, "warn") if pid == "overdrive" else text)
    lines += ["", f"X. Cash out: leave now with {bank:,} cr (caught now would pay {kept:,})."]
    ui.box(f"DEPTH {depth} CLEARED", lines, role="ok")
    while True:
        raw = ui.prompt("perk 1-3, x = cash out", lambda: "1").lower()
        if raw == "x":
            return None
        if raw in ("1", "2", "3"):
            return choices[int(raw) - 1]
        ui.warn("Pick 1, 2 or 3 to take a perk and go deeper, or x to cash out.")


def run_gauntlet(ui: UI, seed: int, cfg: dict[str, Any], difficulty: str = "normal",
                 inventory: Inventory | None = None, debrief: bool = True,
                 tips: Iterable[str] = (), modifier: str | None = None) -> GauntletResult:
    """Play stages until the player cashes out or gets caught. ``modifier`` is a MODIFIERS id."""
    ctx = new_context(ui, seed, cfg, difficulty, inventory)
    ctx.debrief = debrief
    ctx.tips = set(tips)
    run = Run(ctx, seed, modifier)
    if modifier:
        ui.box(f"THIS WEEK: {run.mod.name.upper()}", [run.mod.desc], role="warn")
    depth = score = 0
    cashed_out, reason = False, "Cashed out."
    while True:
        run.enter(depth + 1)
        ui.info(f"Threat x{run.threat(depth + 1):.2f}. {ctx.grace - ctx.ticks:.0f} quiet ticks, "
                "then every tick adds detection.")
        try:
            play_stage(ctx, stage_for(seed, depth + 1), f"DEPTH {depth + 1}")
        except MissionFailed as exc:
            reason = exc.reason
            break
        depth += 1
        score += run.points(depth, ctx.logs[-1].wrong)
        run.cleared()
        run.cool()
        pid = _choose(ui, run, depth, score)
        if pid is None:
            cashed_out = True
            break
        run.take(pid)
        ui.ok(f"{ALL_PERKS[pid].name} active.")
    if debrief and len(ctx.logs) > 1:
        screens.run_summary(ui, ctx.logs, biggest_leak(ctx.logs), cfg["detection"])
    return GauntletResult(depth, score, run.payout(score, not cashed_out), cashed_out, reason, ctx.ticks,
                          ctx.meter.peak,
                          ctx.wrong_guesses, ctx.bonus_credits, run.perks, dict(ctx.solved),
                          list(ctx.items_used), list(ctx.logs))

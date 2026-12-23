"""Training range and solver walkthroughs.

A drill is one challenge with no rewards, no detection failure and no clock: only
running out of attempts ends it. A walkthrough replays the same puzzle (same seed)
with the logic-perfect solver answering, so the player can watch how it is cleared.
"""
from __future__ import annotations

from collections.abc import Callable
from typing import Any

from cyberheist.challenges import encryption
from cyberheist.core.rng import GameRNG
from cyberheist.core.state import MissionFailed
from cyberheist.interface.ui import UI
from cyberheist.missions.mission_runner import MissionContext, play_stage
from cyberheist.systems.debrief import StageLog

TYPES = ("network", "firewall", "cipher", "password", "audit", "logic", "circuit", "escape")
LABELS = {"network": "Network drill", "firewall": "Firewall drill", "cipher": "Cipher drill",
          "password": "Password drill", "audit": "Audit drill", "logic": "Logic drill", "circuit": "Circuit drill",
          "escape": "Escape drill"}
EXPLAIN = {
    "network": "The solver scans until the map is complete, then takes the route with the lowest risk. "
               "It cracks a lock first when the safest route needs it.",
    "firewall": "Every guess the solver makes fits every result so far, so each probe is careful. "
                "It never repeats an idea that earlier feedback has already ruled out.",
    "cipher": "The solver works only from what is on screen: the cipher type, the hints and the crib. "
              "It decodes with the matching method and submits once.",
    "password": "Every guess the solver makes fits every result so far: right letters stay, ruled-out "
                "letters never come back, and the digits respect the range and the digit-sum clue.",
    "audit": "The solver checks every line against every listed rule, one rule at a time, "
             "and answers with the only line that breaks one.",
    "logic": "The solver tries every possible order and keeps only those that fit all the clues. "
             "Exactly one survives.",
    "circuit": "The solver lays each route along a path known to fit, one pair at a time, "
               "so no route ever blocks another.",
    "escape": "The solver answers each round from what was shown: the beacon, the code or the clue. "
              "It never guesses, so the countdown only loses the ticks each round costs.",
}


LEVELS = ("easy", "normal", "hard")


def next_level(level: str, cleared: bool) -> str:
    """Weak-spot drills step up a difficulty after a clear and down after a miss."""
    i = LEVELS.index(level) + (1 if cleared else -1)
    return LEVELS[max(0, min(len(LEVELS) - 1, i))]


def stage(kind: str, rng: GameRNG) -> dict[str, Any]:
    """A drill stage of ``kind``, with a random cipher type for cipher drills."""
    params: dict[str, Any] = {}
    if kind == "cipher":
        params["kind"] = rng.choice(list(encryption.KINDS))
    return {"type": kind, "label": LABELS[kind], "params": params}


class _AutoIO:
    """Shows everything on the player's screen, but the solver answers every prompt."""

    def __init__(self, io: Any) -> None:
        self.io = io

    def write(self, text: str = "", end: str = "\n") -> None:
        self.io.write(text, end)

    def read(self, prompt: str, auto: Callable[[], str] | None = None) -> str:
        answer = auto() if auto else ""
        self.io.write(f"{prompt}{answer}")
        return answer

    def sleep(self, seconds: float) -> None:
        pass

    def bell(self) -> None:
        pass

    def clear(self) -> None:
        self.io.write("   (the screen clears here in a real run)")


def _context(ui: UI, seed: int, cfg: dict[str, Any], difficulty: str) -> MissionContext:
    ctx = MissionContext(ui, GameRNG(seed), cfg, difficulty, grace_ticks=10_000, max_ticks=10_000)
    ctx.practice = True
    ctx.debrief = True
    return ctx


def drill(ui: UI, seed: int, cfg: dict[str, Any], stage_: dict[str, Any], difficulty: str) -> StageLog:
    """Play one stage as practice. Only running out of attempts can end it."""
    ctx = _context(ui, seed, cfg, difficulty)
    try:
        play_stage(ctx, stage_, "DRILL")
    except MissionFailed as exc:
        ui.warn(exc.reason)
    return ctx.logs[-1]


def walkthrough(ui: UI, seed: int, cfg: dict[str, Any], stage_: dict[str, Any], difficulty: str) -> StageLog:
    """Replay the same stage with the solver answering, after a short explanation of its method."""
    ui.box("SOLVER WALKTHROUGH", [EXPLAIN[stage_["type"]], "", "Same puzzle, same seed. Watch each answer."],
           role="info")
    solver_ui = UI(_AutoIO(ui.io), ui.theme, typewriter=False, animations=False, plain=ui.plain)
    ctx = _context(solver_ui, seed, cfg, difficulty)
    ctx.debrief = False
    play_stage(ctx, stage_, "WALKTHROUGH")
    return ctx.logs[-1]

"""Logic-grid lock: put relays A, B, C... into numbered slots using clues.

The generator picks a hidden order, adds true clues until exactly one order fits, then
removes every clue that isn't needed. So each puzzle has one answer and no spare clues.
"""
from __future__ import annotations

import itertools
import re
from dataclasses import dataclass, field

from cyberheist.core.rng import GameRNG

LETTERS = "ABCDE"
Order = tuple[str, ...]


@dataclass(frozen=True)
class Clue:
    """One clue. ``kind`` is at, not_at, left_of, next_to or not_next_to."""

    kind: str
    a: str
    b: str = ""
    slot: int = 0

    def holds(self, order: Order) -> bool:
        pos = {x: i + 1 for i, x in enumerate(order)}
        if self.kind == "at":
            return pos[self.a] == self.slot
        if self.kind == "not_at":
            return pos[self.a] != self.slot
        if self.kind == "left_of":
            return pos[self.a] < pos[self.b]
        if self.kind == "next_to":
            return abs(pos[self.a] - pos[self.b]) == 1
        return abs(pos[self.a] - pos[self.b]) != 1

    def text(self) -> str:
        return {"at": f"Relay {self.a} is in slot {self.slot}.",
                "not_at": f"Relay {self.a} is not in slot {self.slot}.",
                "left_of": f"Relay {self.a} is somewhere left of relay {self.b}.",
                "next_to": f"Relay {self.a} is right next to relay {self.b}.",
                "not_next_to": f"Relay {self.a} is not next to relay {self.b}."}[self.kind]


CLUE_RE = [
    (re.compile(r"^Relay (\w) is in slot (\d)\.$"), lambda m: Clue("at", m[1], slot=int(m[2]))),
    (re.compile(r"^Relay (\w) is not in slot (\d)\.$"), lambda m: Clue("not_at", m[1], slot=int(m[2]))),
    (re.compile(r"^Relay (\w) is somewhere left of relay (\w)\.$"), lambda m: Clue("left_of", m[1], m[2])),
    (re.compile(r"^Relay (\w) is right next to relay (\w)\.$"), lambda m: Clue("next_to", m[1], m[2])),
    (re.compile(r"^Relay (\w) is not next to relay (\w)\.$"), lambda m: Clue("not_next_to", m[1], m[2])),
]


def orders(size: int) -> list[Order]:
    """Every possible order of the first ``size`` relays."""
    return list(itertools.permutations(LETTERS[:size]))


def solutions(size: int, clues: list[Clue]) -> list[Order]:
    """Every order that fits all the clues."""
    return [o for o in orders(size) if all(c.holds(o) for c in clues)]


def solve_text(size: int, lines: list[str]) -> Order:
    """The one order the clue text allows, read only from what the player sees."""
    clues = []
    for line in lines:
        text = line.split(". ", 1)[1] if re.match(r"^\d+\. ", line) else line
        clues.append(next(build(m) for rx, build in CLUE_RE if (m := rx.match(text))))
    found = solutions(size, clues)
    if len(found) != 1:
        raise ValueError(f"expected one answer, found {len(found)}")
    return found[0]


def parse(text: str, size: int) -> Order | None:
    """Read 'C A D B', 'c,a,d,b' or 'cadb' as an order; None if it isn't one."""
    letters = [ch for ch in text.upper() if ch.isalpha()]
    if sorted(letters) != sorted(LETTERS[:size]):
        return None
    return tuple(letters)


def _random_clue(rng: GameRNG, answer: Order) -> Clue:
    size = len(answer)
    pos = {x: i + 1 for i, x in enumerate(answer)}
    kind = rng.choice(["at", "not_at", "not_at", "left_of", "left_of", "next_to", "not_next_to"])
    a, b = rng.sample(list(answer), 2)
    if kind == "at":
        return Clue("at", a, slot=pos[a])
    if kind == "not_at":
        return Clue("not_at", a, slot=rng.choice([s for s in range(1, size + 1) if s != pos[a]]))
    if kind == "left_of":
        return Clue("left_of", a, b) if pos[a] < pos[b] else Clue("left_of", b, a)
    if kind == "next_to":
        partners = [x for x in answer if abs(pos[x] - pos[a]) == 1]
        return Clue("next_to", a, rng.choice(partners))
    far = [x for x in answer if x != a and abs(pos[x] - pos[a]) != 1]
    if far:
        return Clue("not_next_to", a, rng.choice(far))
    first, second = (a, b) if pos[a] < pos[b] else (b, a)
    return Clue("left_of", first, second)


@dataclass
class LogicPuzzle:
    """One lock: the clues, the hidden order, and the guesses so far."""

    size: int
    clues: list[Clue]
    answer: Order
    attempts: int
    wrong: int = 0
    revealed: list[str] = field(default_factory=list)
    solved: bool = False

    def clue_lines(self) -> list[str]:
        return [f"{i}. {c.text()}" for i, c in enumerate(self.clues, 1)]

    @property
    def remaining(self) -> int:
        return self.attempts - self.wrong

    def guess(self, text: str) -> tuple[bool, int] | None:
        """(solved, relays in the right slot), or None if the text isn't an order."""
        order = parse(text, self.size)
        if order is None:
            return None
        right = sum(1 for x, y in zip(order, self.answer) if x == y)
        self.solved = order == self.answer
        if not self.solved:
            self.wrong += 1
        return self.solved, right

    def reveal(self) -> tuple[str, int] | None:
        """Name one relay's slot that hasn't been revealed yet (hint, Quantum Decoder)."""
        for slot, relay in enumerate(self.answer, 1):
            if relay not in self.revealed:
                self.revealed.append(relay)
                return relay, slot
        return None

    def add_attempt(self) -> None:
        """Emergency Override: one extra attempt."""
        self.attempts += 1

    def solver_answer(self) -> str:
        return " ".join(solve_text(self.size, self.clue_lines()))


def generate(rng: GameRNG, size: int = 4, attempts: int = 3) -> LogicPuzzle:
    """A lock over ``size`` relays (3-5) with exactly one answer and no spare clues."""
    size = max(3, min(5, size))
    answer = tuple(rng.sample(list(LETTERS[:size]), size))
    clues: list[Clue] = []
    while len(solutions(size, clues)) > 1:
        clue = _random_clue(rng, answer)
        if clue not in clues and len(solutions(size, clues + [clue])) < len(solutions(size, clues)):
            clues.append(clue)
    for clue in list(clues):                      # drop clues the others already imply
        rest = [c for c in clues if c != clue]
        if len(solutions(size, rest)) == 1:
            clues = rest
    rng.shuffle(clues)
    return LogicPuzzle(size, clues, answer, attempts)

"""Circuit routing: connect each pair of lettered terminals on a small grid.

Routes are typed as moves from either end ('A RRDDL'). They can't leave the board, go
through walls (#), cross another route or pass over another terminal. The generator
lays the routes first and only then adds walls on cells no route uses, so every board
can be solved; any valid set of routes is accepted, not just the generator's.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from cyberheist.core.rng import GameRNG

MOVES = {"U": (-1, 0), "D": (1, 0), "L": (0, -1), "R": (0, 1), "N": (-1, 0), "S": (1, 0), "W": (0, -1),
         "E": (0, 1)}
Cell = tuple[int, int]


@dataclass
class Board:
    """A routing board: walls, terminals, the routes placed so far, and one known solution."""

    size: int
    grid: list[list[str]]                      # '.', '#', or a terminal letter
    ends: dict[str, tuple[Cell, Cell]]
    solution: dict[str, str]                   # letter -> moves from its first end
    attempts: int = 4
    wrong: int = 0
    routes: dict[str, list[Cell]] = field(default_factory=dict)
    hinted: list[str] = field(default_factory=list)

    @property
    def solved(self) -> bool:
        return set(self.routes) == set(self.ends)

    @property
    def remaining(self) -> int:
        return self.attempts - self.wrong

    def _walk(self, start: Cell, goal: Cell, letter: str, moves: str) -> list[Cell] | str:
        used = {c for other, cells in self.routes.items() if other != letter for c in cells}
        r, c = start
        path = [start]
        for n, m in enumerate(moves, 1):
            dr, dc = MOVES[m]
            r, c = r + dr, c + dc
            if not (0 <= r < self.size and 0 <= c < self.size):
                return f"step {n} goes off the board"
            cell = self.grid[r][c]
            if cell == "#":
                return f"step {n} hits a wall"
            if (r, c) in used:
                return f"step {n} crosses another route"
            if (r, c) in path:
                return f"step {n} crosses its own route"
            if cell not in (".", letter):
                return f"step {n} runs over terminal {cell}"
            path.append((r, c))
            if (r, c) == goal and n < len(moves):
                return f"it reaches the other {letter} at step {n} but keeps going"
        if (r, c) != goal:
            return f"it ends at row {r + 1}, column {c + 1}, not on the other {letter}"
        return path

    def route(self, text: str) -> str | None:
        """Place a route like 'A RRDDL'. Returns None if placed, or why it can't be."""
        letter, _, moves = text.strip().upper().partition(" ")
        moves = moves.replace(" ", "")
        if letter not in self.ends:
            return f"'{letter}' isn't a terminal. Terminals: {', '.join(sorted(self.ends))}."
        if not moves or any(m not in MOVES for m in moves):
            return "Use moves U, D, L and R (or N, S, W, E), e.g. 'A RRDDL'."
        a, b = self.ends[letter]
        first = self._walk(a, b, letter, moves)
        if isinstance(first, list):
            self.routes[letter] = first
            return None
        second = self._walk(b, a, letter, moves)
        if isinstance(second, list):
            self.routes[letter] = second
            return None
        return f"That route doesn't work: {first}."

    def clear(self, letter: str) -> bool:
        """Remove a placed route. False if there was none."""
        return self.routes.pop(letter.upper(), None) is not None

    def hint(self) -> tuple[str, str] | None:
        """The first moves of an unplaced route from the known solution."""
        for letter in sorted(self.ends):
            if letter not in self.routes and letter not in self.hinted:
                self.hinted.append(letter)
                return letter, self.solution[letter][:3]
        return None

    def add_attempt(self) -> None:
        """Emergency Override: one extra attempt."""
        self.attempts += 1

    def render(self) -> list[str]:
        """The board, with placed routes drawn in lower case."""
        drawn = {c: letter.lower() for letter, cells in self.routes.items() for c in cells[1:-1]}
        header = "    " + " ".join(str(c + 1) for c in range(self.size))
        rows = [f" {r + 1}  " + " ".join(drawn.get((r, c), self.grid[r][c]) for c in range(self.size))
                for r in range(self.size)]
        return [header] + rows

    def solver_answer(self) -> str:
        letter = next(x for x in sorted(self.ends) if x not in self.routes)
        return f"{letter} {self.solution[letter]}"


def _lay(rng: GameRNG, size: int, taken: set[Cell], length: int) -> list[Cell] | None:
    """A random self-avoiding walk of ``length`` cells on free cells, or None."""
    free = [(r, c) for r in range(size) for c in range(size) if (r, c) not in taken]
    if not free:
        return None
    path = [rng.choice(free)]
    while len(path) < length:
        r, c = path[-1]
        options = [(r + dr, c + dc) for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1))
                   if 0 <= r + dr < size and 0 <= c + dc < size and (r + dr, c + dc) not in taken
                   and (r + dr, c + dc) not in path]
        if not options:
            return None
        path.append(rng.choice(options))
    return path


def _moves(path: list[Cell]) -> str:
    names = {(-1, 0): "U", (1, 0): "D", (0, -1): "L", (0, 1): "R"}
    return "".join(names[(b[0] - a[0], b[1] - a[1])] for a, b in zip(path, path[1:]))


def generate(rng: GameRNG, size: int = 6, pairs: int = 3, attempts: int = 4) -> Board:
    """A ``size`` x ``size`` board with ``pairs`` terminal pairs, walls, and a known solution."""
    for _ in range(500):
        taken: set[Cell] = set()
        paths: dict[str, list[Cell]] = {}
        for letter in "ABCDE"[:pairs]:
            path = None
            for _ in range(40):
                path = _lay(rng, size, taken, rng.randint(size - 1, size + 3))
                if path:
                    break
            if not path:
                break
            paths[letter] = path
            taken.update(path)
        if len(paths) < pairs:
            continue
        grid = [["." for _ in range(size)] for _ in range(size)]
        for letter, path in paths.items():
            for cell in (path[0], path[-1]):
                grid[cell[0]][cell[1]] = letter
        free = [(r, c) for r in range(size) for c in range(size) if (r, c) not in taken]
        for r, c in rng.sample(free, min(len(free), max(size, len(free) * 2 // 5))):
            grid[r][c] = "#"
        ends = {letter: (path[0], path[-1]) for letter, path in paths.items()}
        return Board(size, grid, ends, {x: _moves(p) for x, p in paths.items()}, attempts)
    raise RuntimeError("could not build a circuit board")  # pragma: no cover

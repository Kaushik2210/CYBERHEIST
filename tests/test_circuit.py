"""Circuit routing: connect each pair of terminals without crossing walls or other routes."""
import os

import pytest

from cyberheist.challenges import circuit
from cyberheist.core.rng import GameRNG
from cyberheist.core.state import MissionFailed, load_config
from cyberheist.interface.theme import Theme
from cyberheist.interface.ui import UI, ScriptedIO, visible_len
from cyberheist.missions.mission_runner import MissionContext, play_circuit

SEEDS = 500 if os.environ.get("CYBERHEIST_FULL_TESTS") else 50
CFG = load_config()
SIZES = [(5, 2), (6, 3), (7, 4)]


def test_the_generated_routes_solve_every_board():
    for size, pairs in SIZES:
        for seed in range(SEEDS):
            b = circuit.generate(GameRNG(seed), size=size, pairs=pairs)
            assert len(b.ends) == pairs
            for letter in b.ends:
                assert b.route(f"{letter} {b.solution[letter]}") is None, (size, seed, letter)
            assert b.solved
            walls = sum(row.count("#") for row in b.grid)
            assert walls >= size                                   # a maze, not an open field


def board():
    b = circuit.generate(GameRNG(2), size=6, pairs=3)
    return b, sorted(b.ends)[0]


def test_a_route_can_start_from_either_end():
    b, letter = board()
    moves = b.solution[letter]
    back = "".join({"U": "D", "D": "U", "L": "R", "R": "L"}[m] for m in reversed(moves))
    assert b.route(f"{letter} {back}") is None and letter in b.routes


def hand_board():
    """A    .  .  B      A route for A must go round the two walls; B goes straight down.
       #    #  .  .
       .    .  .  .
       A    .  .  B"""
    grid = [list("A..B"), list("##.."), list("...."), list("A..B")]
    return circuit.Board(4, grid, {"A": ((0, 0), (3, 0)), "B": ((0, 3), (3, 3))},
                         {"A": "RRDDLLD", "B": "DDD"}, attempts=5)


def test_bad_routes_are_explained_and_change_nothing():
    b = hand_board()
    assert "isn't a terminal" in b.route("Z RR")
    assert "Use moves U, D, L and R" in b.route("A RXQ")
    assert b.route("A UU") == "That route doesn't work: step 1 goes off the board."
    assert b.route("A D") == "That route doesn't work: step 1 hits a wall."
    assert b.route("A RR") == "That route doesn't work: it ends at row 1, column 3, not on the other A."
    assert b.route("A RRR") == "That route doesn't work: step 3 runs over terminal B."
    assert b.routes == {}
    assert b.route("B DDD") is None
    assert b.route("A RRDDRD") == "That route doesn't work: step 5 crosses another route."
    assert b.route("A RRDDLLD") is None and b.solved


def test_clearing_a_route_frees_its_cells():
    b, letter = board()
    assert b.route(f"{letter} {b.solution[letter]}") is None
    assert b.clear(letter) and letter not in b.routes and not b.clear(letter)


def test_the_board_draws_routes_and_fits_80_columns():
    b = circuit.generate(GameRNG(5), size=7, pairs=4)
    letter = sorted(b.ends)[0]
    b.route(f"{letter} {b.solution[letter]}")
    lines = b.render()
    assert any(letter.lower() in line for line in lines) and max(len(line) for line in lines) <= 76


def ctx_with(inputs, difficulty="normal"):
    io = ScriptedIO(inputs, autopilot=not inputs)
    ctx = MissionContext(UI(io, Theme(color=False, unicode=True), animations=False), GameRNG(8), CFG, difficulty,
                         max_ticks=400)
    return ctx, io


def test_the_stage_plays_with_the_autopilot_on_every_difficulty():
    for difficulty in ("easy", "normal", "hard"):
        ctx, io = ctx_with([], difficulty)
        play_circuit(ctx, {})
        assert "Circuit complete" in io.text() and ctx.wrong_guesses == 0
        assert max(visible_len(line) for line in io.output) <= 80


def test_invalid_routes_cost_attempts_and_the_stage_can_be_lost():
    b = circuit.generate(GameRNG(8).fork("circuit"), size=6, pairs=3, attempts=3)
    letter = sorted(b.ends)[0]
    ctx, io = ctx_with(["board", "hint", f"{letter} " + "U" * 9, "clear", f"{letter} " + "L" * 9,
                        f"{letter} " + "D" * 9, f"{letter} " + "R" * 9])
    with pytest.raises(MissionFailed):
        play_circuit(ctx, {"size": 6, "pairs": 3, "attempts": 3})
    text = io.text()
    assert "Hint: route" in text and "Type a terminal letter and moves" in text
    assert ctx.wrong_guesses == 3

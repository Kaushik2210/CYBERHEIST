"""Logic-grid lock: clues that pin down exactly one order of relays."""
import os

import pytest

from cyberheist.challenges import logic
from cyberheist.core.rng import GameRNG
from cyberheist.core.state import MissionFailed, load_config
from cyberheist.interface.theme import Theme
from cyberheist.interface.ui import UI, ScriptedIO, visible_len
from cyberheist.missions.mission_runner import MissionContext, play_logic

SEEDS = 500 if os.environ.get("CYBERHEIST_FULL_TESTS") else 50
CFG = load_config()


def test_every_puzzle_has_exactly_one_answer():
    for size in (3, 4, 5):
        for seed in range(SEEDS):
            p = logic.generate(GameRNG(seed), size=size)
            fits = logic.solutions(p.size, p.clues)
            assert fits == [p.answer], (size, seed, fits)


def test_no_clue_is_spare():
    for size in (3, 4, 5):
        for seed in range(min(SEEDS, 100)):
            p = logic.generate(GameRNG(seed), size=size)
            for i in range(len(p.clues)):
                without = p.clues[:i] + p.clues[i + 1:]
                assert len(logic.solutions(p.size, without)) > 1, (size, seed, p.clue_lines()[i])


def test_the_solver_reads_the_answer_from_the_clue_text_alone():
    for seed in range(SEEDS):
        p = logic.generate(GameRNG(seed), size=5)
        assert logic.solve_text(p.size, p.clue_lines()) == p.answer


def test_answers_are_parsed_forgivingly_and_wrong_ones_get_feedback():
    p = logic.generate(GameRNG(1), size=4, attempts=3)
    right = " ".join(p.answer)
    assert logic.parse("c, a d b", 4) == ("C", "A", "D", "B") and logic.parse("cadb", 4) == ("C", "A", "D", "B")
    assert logic.parse("a a b c", 4) is None and logic.parse("a b c", 4) is None and logic.parse("a b c z", 4) is None
    wrong = next(" ".join(o) for o in logic.orders(4) if o != p.answer)
    result = p.guess(wrong)
    assert result is not None and not result[0] and 0 <= result[1] < 4 and p.remaining == 2
    assert p.guess("nonsense") is None and p.remaining == 2
    hint = p.reveal()
    assert hint and hint[0] in "ABCD" and p.answer[hint[1] - 1] == hint[0]
    assert p.guess(right) == (True, 4) and p.solved


def ctx_with(inputs, difficulty="normal"):
    io = ScriptedIO(inputs, autopilot=not inputs)
    ctx = MissionContext(UI(io, Theme(color=False, unicode=True), animations=False), GameRNG(6), CFG, difficulty,
                         max_ticks=300)
    return ctx, io


def test_the_stage_plays_with_the_autopilot_and_fits_80_columns():
    for difficulty in ("easy", "normal", "hard"):
        ctx, io = ctx_with([], difficulty)
        play_logic(ctx, {})
        assert "Order confirmed" in io.text() and ctx.wrong_guesses == 0
        assert max(visible_len(line) for line in io.output) <= 80


def test_wrong_orders_cost_attempts_and_a_hint_reveals_a_slot():
    p = logic.generate(GameRNG(6).fork("logic"), size=4, attempts=3)
    wrongs = [" ".join(o) for o in logic.orders(4) if o != p.answer][:4]
    ctx, io = ctx_with(["xyz", "hint", *wrongs])
    with pytest.raises(MissionFailed):
        play_logic(ctx, {"size": 4, "attempts": 3})
    text = io.text()
    assert "Type the relays in slot order" in text and "Hint: relay" in text and "in the right slot" in text
    assert ctx.wrong_guesses == 3

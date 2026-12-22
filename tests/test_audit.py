"""Log audit: find the one log line that breaks a listed rule."""
import os

from cyberheist.challenges import audit
from cyberheist.core.rng import GameRNG
from cyberheist.core.state import load_config
from cyberheist.interface.theme import Theme
from cyberheist.interface.ui import UI, ScriptedIO, visible_len
from cyberheist.missions.mission_runner import MissionContext, play_audit

SEEDS = 500 if os.environ.get("CYBERHEIST_FULL_TESTS") else 50
CFG = load_config()
SIZES = [(8, 2), (12, 3), (16, 4)]


def test_every_log_has_exactly_one_line_that_breaks_a_listed_rule():
    for lines, rules in SIZES:
        for seed in range(SEEDS):
            p = audit.generate(GameRNG(seed), lines=lines, rules=rules)
            assert len(p.entries) == lines and len(p.rules) == rules
            assert audit.violations(p.entries, p.rules) == [p.answer], (lines, seed)


def test_the_solver_finds_the_line_from_the_text_alone():
    for lines, rules in SIZES:
        for seed in range(SEEDS):
            p = audit.generate(GameRNG(seed), lines=lines, rules=rules)
            assert audit.solve(p.text(), [audit.RULES[r].text for r in p.rules]) == p.answer


def test_every_rule_gets_broken_somewhere():
    broken = {audit.generate(GameRNG(seed), lines=16, rules=4).broken for seed in range(200)}
    assert broken == set(audit.RULES) and len(audit.RULES) == 6


def test_the_two_newer_rules_catch_exactly_what_they_say():
    from cyberheist.challenges.audit import Entry
    log = [Entry(7200, "SRV-A", "OPEN", "sess", "41"), Entry(7300, "SRV-B", "CLOSE", "sess", "41"),
           Entry(7250, "RLY-1", "PING"), Entry(7400, "GW-1", "CLOSE", "sess", "41")]
    assert audit.violations(log, ["order"]) == [3] and audit.violations(log, ["double"]) == [4]
    assert audit.violations(log, ["session"]) == []


def test_a_log_is_never_the_same_twice_and_fits_80_columns():
    a = audit.generate(GameRNG(1), lines=12, rules=3)
    b = audit.generate(GameRNG(2), lines=12, rules=3)
    assert a.text() != b.text() and a.text() == audit.generate(GameRNG(1), lines=12, rules=3).text()
    for seed in range(SEEDS):
        p = audit.generate(GameRNG(seed), lines=16, rules=4)
        assert max(len(line) for line in p.text()) <= 76
        assert max(len(r) for r in p.rule_lines()) <= 76


def test_guesses_hints_and_reveals():
    p = audit.generate(GameRNG(3), lines=12, rules=3, attempts=3)
    clean = next(n for n in range(1, 13) if n != p.answer)
    assert p.guess(clean) is False and p.remaining == 2 and not p.solved
    assert p.guess(99) is None and p.remaining == 2                       # not a line: no attempt spent
    assert audit.RULES[p.broken].short in p.next_hint() and p.next_hint() is None
    shown = p.reveal_clean()
    assert len(shown) == 3 and p.answer not in shown and clean not in shown      # new information only
    again = p.reveal_clean()
    assert len(again) == 3 and not set(again) & set(shown) and p.answer not in again
    p.add_attempt()
    assert p.remaining == 3 and p.guess(p.answer) is True and p.solved


def ctx_with(inputs, difficulty="normal"):
    io = ScriptedIO(inputs, autopilot=not inputs)
    ctx = MissionContext(UI(io, Theme(color=False, unicode=True), animations=False), GameRNG(4), CFG, difficulty,
                         max_ticks=300)
    return ctx, io


def test_the_stage_plays_with_the_autopilot_on_every_difficulty():
    for difficulty in ("easy", "normal", "hard"):
        ctx, io = ctx_with([], difficulty)
        play_audit(ctx, {})
        assert "Line confirmed" in io.text() and ctx.wrong_guesses == 0
        assert max(visible_len(line) for line in io.output) <= 80


def test_wrong_lines_cost_detection_and_the_stage_can_be_lost():
    import pytest

    from cyberheist.core.state import MissionFailed
    p = audit.generate(GameRNG(4).fork("audit"), lines=12, rules=3, attempts=3)
    wrong = [str(n) for n in range(1, 13) if n != p.answer][:5]
    ctx, io = ctx_with(["abc", "hint", *wrong])
    with pytest.raises(MissionFailed):
        play_audit(ctx, {"lines": 12, "rules": 3, "attempts": 3})
    text = io.text()
    assert "Type a line number" in text and "Rule hint" in text and "is clean" in text
    assert ctx.wrong_guesses == 3 and ctx.meter.level > 0


def test_audits_work_in_mission_files_and_the_mission_wizard():
    from cyberheist.missions import loader, scaffold
    stage = {"type": "audit", "label": "Logs", "params": {"lines": 10, "rules": 3, "attempts": 2}}
    assert loader._check_stage(1, stage) == []
    assert any("outside" in p for p in loader._check_stage(1, {"type": "audit", "params": {"rules": 9}}))
    import tomllib
    m = loader.parse_mission(tomllib.loads(scaffold.mission_toml(2, "Audit Run", ["audit", "escape"], "hard")))
    assert m.stages[0]["type"] == "audit" and loader.playtest(m, range(3), ("easy",))["easy"] == (3, 3)


def test_the_debrief_explains_audit_mistakes():
    from cyberheist.systems.debrief import StageLog, summarize
    facts, tips = summarize(StageLog("audit", "Logs", cleared=True, wrong=2, hints=1), CFG["detection"])
    assert "2 clean lines flagged" in " ".join(facts) and "1 hint" in " ".join(facts)
    assert "every rule" in tips[0] and "decoder" in tips[0].lower()
    facts, tips = summarize(StageLog("audit", "Logs", cleared=True), CFG["detection"])
    assert "found first time" in " ".join(facts) and tips == []


def test_cleared_audits_count_toward_statistics_and_first_time_tips():
    from cyberheist.systems.statistics import STAGE_KEYS, Statistics
    s = Statistics()
    s.record_mission(1, True, 10, 20, 0, 0, {"audit": 2}, 0)
    assert STAGE_KEYS["audit"] == "audits_cleared" and s["audits_cleared"] == 2
    assert ("Logs audited", "2") in s.dashboard_rows()
    from cyberheist.interface.screens import TIPS
    assert "audit" in TIPS


def test_items_work_on_an_audit():
    from cyberheist.systems.inventory import Inventory
    p = audit.generate(GameRNG(4).fork("audit"), lines=12, rules=3, attempts=3)
    inv = Inventory(CFG["items"], 2)
    inv.add("quantum_decoder")
    inv.add("emergency_override")
    ctx, io = ctx_with(["use decoder", "use override", str(p.answer)])
    ctx.inventory = inv
    play_audit(ctx, {"lines": 12, "rules": 3, "attempts": 3})
    text = io.text()
    assert "Decoder: line(s)" in text and "are clean." in text
    assert "Override: +1 attempt (4 left)." in text and "Line confirmed" in text
    assert inv.uses("quantum_decoder") == 2 and not inv.owns("emergency_override")

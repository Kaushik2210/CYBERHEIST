"""w log: the last eight weekly gauntlets with their twists."""
import datetime as dt
import re

from cyberheist.core.game import Game
from cyberheist.interface.ui import ScriptedIO
from cyberheist.systems import gauntlet

TODAY = dt.date(2026, 12, 24)


def run(tmp_path, weeks=(), first="3", inputs=("w log",)):
    io = ScriptedIO(["Neo_01", first, *inputs, "", "b", "8"] if first else ["Neo_01", *inputs, "", "8"])
    g = Game(io, tmp_path / "save.db", seed=1, missions=[])
    g.today = lambda: TODAY
    g.load()
    for back, depth, score in weeks:
        day = TODAY - dt.timedelta(weeks=back)
        g.save.record_score(f"{gauntlet.WEEKLY_KEY}-normal", gauntlet.week_key(day), score, 90, 40,
                            day.isoformat(), depth=depth)
    g.persist()
    g.run()
    return re.sub(r"\x1b\[[0-9;]*m", "", io.text())


def test_log_lists_eight_weeks_with_twists(tmp_path):
    out = run(tmp_path, [(1, 12, 9876), (3, 4, 1200)])
    lines = out[out.index("WEEKLY GAUNTLETS"):].splitlines()
    rows = [line for line in lines if re.match(r"\d{4}-W\d\d", line)]
    assert len(rows) == 8 and rows[0].startswith(gauntlet.week_code(TODAY) + " (now)")
    assert "not played yet" in rows[0] and "depth 12, 9,876 pts" in rows[1] and "depth 4, 1,200 pts" in rows[3]
    assert rows[2].rstrip().endswith("-")
    name = gauntlet.MODIFIERS[gauntlet.weekly_modifier(TODAY)].name
    assert name in rows[0] and "Played 2 of 8." in out
    assert max(len(line) for line in lines[:12]) <= 80


def test_log_works_from_the_main_menu(tmp_path):
    assert "WEEKLY GAUNTLETS (NORMAL)" in run(tmp_path, first=None)

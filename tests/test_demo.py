"""The animated README demo: a recorded game session replayed as an SVG animation."""
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import demo  # noqa: E402

SVG = "{http://www.w3.org/2000/svg}"


@pytest.fixture(scope="module")
def recording():
    return demo.record()


@pytest.fixture(scope="module")
def svg(recording):
    return demo.render(recording)


def test_the_recording_is_a_real_session_with_typing(recording):
    screens = ["\n".join(lines) for lines, _ in recording]
    assert any("DEPTH 1" in s for s in screens) and any("DEPTH 1 CLEARED" in s for s in screens)
    assert any("GAUNTLET COMPLETE" in s for s in screens)
    # Typing shows up as frames where the last line grows a little at a time.
    assert any(a[0][-1] != b[0][-1] and b[0][-1].startswith(a[0][-1][:-2]) for a, b in zip(recording, recording[1:]))
    assert all(len(lines) <= demo.ROWS for lines, _ in recording)


def test_the_animation_loops_at_a_watchable_pace(recording):
    total = sum(seconds for _, seconds in recording)
    assert 20 <= total <= 75, total
    assert recording[-1][1] >= 3                       # the end card stays up before it loops


def test_the_svg_is_valid_small_and_plays_every_frame(svg, recording):
    root = ET.fromstring(svg)
    frames = root.findall(f".//{SVG}g[@class]")
    assert len([f for f in frames if f.get("class").startswith("fr ")]) == len(recording)
    assert len(svg.encode()) < 450_000
    keyframes = re.findall(r"@keyframes k(\d+)", svg)
    assert len(keyframes) == len(recording)


def test_people_who_prefer_less_motion_get_the_final_frame_still(svg):
    assert "prefers-reduced-motion: reduce" in svg
    rule = svg[svg.index("prefers-reduced-motion"):]
    assert "animation: none" in rule and ".last" in rule


def test_lines_are_drawn_once_and_reused(svg, recording):
    unique = {line for lines, _ in recording for line in lines if line.strip()}
    assert svg.count("<use ") >= len(unique)
    assert len(re.findall(r'<g id="l\d+"', svg)) == len(unique)

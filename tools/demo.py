"""Record a real game session and replay it as an animated SVG for the README.

Usage: python tools/demo.py   (writes docs/demo.svg)

A GIF would need an image library, and the project has none. An SVG animation needs
nothing, stays sharp at any size, and GitHub plays it in a README. Each distinct line
is drawn once and reused, which keeps the file small.
"""
from __future__ import annotations

import sys
from html import escape
from pathlib import Path
from collections.abc import Callable

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from screenshots import ANSI, CFG, COLORS, DEFAULT, CaptureIO, make_ui  # noqa: E402

from cyberheist.challenges import firewall  # noqa: E402
from cyberheist.core.rng import GameRNG  # noqa: E402
from cyberheist.interface import screens  # noqa: E402
from cyberheist.systems import gauntlet  # noqa: E402

OUT = ROOT / "docs" / "demo.svg"
ROWS, COLS = 24, 80
SEED = 46                       # depth 1 is a firewall, depth 2 a log audit
Frame = tuple[list[str], float]


class DemoIO(CaptureIO):
    """Plays like CaptureIO, and keeps a frame for every moment worth showing."""

    def __init__(self, inputs: list[str]) -> None:
        super().__init__(inputs)
        self.frames: list[Frame] = []
        self.seen = 0

    def _shot(self, text: str, seconds: float) -> None:
        self.frames.append((text.rstrip("\n").split("\n")[-ROWS:], seconds))

    def read(self, prompt: str, auto: Callable[[], str] | None = None) -> str:
        answer = self.queue.pop(0) if self.queue else (auto() if auto else "")
        new_lines = self.buf.count("\n") - self.seen
        base = self.buf + prompt
        self._shot(base, min(4.0, 1.0 + 0.15 * new_lines))         # time to read what just appeared
        typed = f"\033[97m{answer}\033[0m"
        for i in range(2, len(answer), 2):
            self._shot(base + f"\033[97m{answer[:i]}\033[0m", 0.07)
        self._shot(base + typed, 0.35)
        self.buf += prompt + typed + "\n"
        self.seen = self.buf.count("\n")
        return answer

    def clear(self) -> None:
        self.buf, self.seen = "", 0


def record() -> list[Frame]:
    """A short gauntlet run: one typed firewall guess, then the solver; a perk; cash out."""
    p = firewall.generate(GameRNG(SEED).fork("depth-1").fork("firewall"), 6, 4, 8, margin=2)
    opening = next(c for c in firewall.candidates(6, 4, False) if firewall.score(c, p.secret)[0] == 1)

    class Player(DemoIO):
        def read(self, prompt, auto=None):
            if "perk 1-3" in prompt:
                self.breaks = getattr(self, "breaks", 0) + 1
                return super().read(prompt, lambda: "2" if self.breaks == 1 else "x")
            return super().read(prompt, auto)

    io = Player(["g", "y", " ".join(str(i + 1) for i in opening)])
    ui = make_ui(io)
    io.buf = ""
    ui.prompt("mission #, d = daily, g = gauntlet, w = weekly, t = training, b = back")
    screens.gauntlet_intro(ui, SEED, "normal", False)
    ui.confirm("Enter the gauntlet?")
    r = gauntlet.run_gauntlet(ui, SEED, CFG, "normal", debrief=True)
    screens.gauntlet_result(ui, r, SEED, int(r.score * CFG["gauntlet"]["xp_rate"]), False, True)
    io._shot(io.buf, 5.0)
    return io.frames


def _line(line: str, cw: float, pad: float) -> str:
    """One terminal line as SVG spans (same colours and spacing as the screenshots)."""
    col, color, bold, spans = 0, DEFAULT, False, []
    for i, chunk in enumerate(ANSI.split(line)):
        if i % 2:
            for code in (chunk or "0").split(";"):
                if code == "0":
                    color, bold = DEFAULT, False
                elif code == "1":
                    bold = True
                elif code in COLORS:
                    color = COLORS[code]
            continue
        if chunk:
            weight = ' font-weight="bold"' if bold else ""
            spans.append(f'<tspan x="{pad + col * cw:.1f}" textLength="{len(chunk) * cw:.1f}" '
                         f'lengthAdjust="spacingAndGlyphs" fill="{color}"{weight}>'
                         f'{escape(chunk).replace(" ", chr(160))}</tspan>')
            col += len(chunk)
    return f'<text>{"".join(spans)}</text>'


def render(frames: list[Frame], title: str = "cyberheist - the gauntlet") -> str:
    """The frames as one looping SVG animation."""
    cw, lh, pad, top = 8.4, 18.0, 18.0, 40.0
    width, height = COLS * cw + pad * 2, top + ROWS * lh + pad
    total = sum(s for _, s in frames)
    ids: dict[str, str] = {}
    defs, groups, css = [], [], []
    start = 0.0
    for n, (lines, seconds) in enumerate(frames):
        uses = []
        for row, line in enumerate(lines):
            if not line.strip():
                continue
            if line not in ids:
                ids[line] = f"l{len(ids)}"
                defs.append(f'<g id="{ids[line]}">{_line(line, cw, pad)}</g>')
            uses.append(f'<use href="#{ids[line]}" y="{top + (row + 0.8) * lh:.1f}"/>')
        last = " last" if n == len(frames) - 1 else ""
        groups.append(f'<g class="fr k{n}{last}">{"".join(uses)}</g>')
        a, b = 100 * start / total, 100 * (start + seconds) / total
        steps = (f"0%{{opacity:1}}{b:.3f}%{{opacity:0}}" if n == 0 else
                 f"0%{{opacity:0}}{a:.3f}%{{opacity:1}}{b:.3f}%{{opacity:0}}")
        css.append(f".k{n}{{animation-name:k{n}}}@keyframes k{n}{{{steps}}}")
        start += seconds
    style = (f".fr{{opacity:0;animation-duration:{total:.2f}s;animation-iteration-count:infinite;"
             f"animation-timing-function:step-end}}" + "".join(css)
             + "@media (prefers-reduced-motion: reduce){.fr{animation: none}.last{opacity:1}}")
    return "\n".join([
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width:.0f}" height="{height:.0f}" '
        f'viewBox="0 0 {width:.0f} {height:.0f}" role="img" aria-label="Animated demo of a CYBERHEIST gauntlet run">',
        f"<title>{escape(title)}</title>",
        f"<style>{style}</style>",
        '<rect width="100%" height="100%" rx="10" fill="#0b0f14"/>',
        '<rect width="100%" height="30" rx="10" fill="#161b22"/><rect y="20" width="100%" height="10" fill="#161b22"/>',
        '<circle cx="18" cy="15" r="6" fill="#ff5f56"/><circle cx="38" cy="15" r="6" fill="#ffbd2e"/>'
        '<circle cx="58" cy="15" r="6" fill="#27c93f"/>',
        f'<text x="{width / 2:.0f}" y="19" fill="#8b949e" font-family="Segoe UI, Helvetica, Arial, sans-serif" '
        f'font-size="12" text-anchor="middle">{escape(title)}</text>',
        f'<defs>{"".join(defs)}</defs>',
        '<g font-family="Cascadia Mono, Consolas, DejaVu Sans Mono, Menlo, monospace" font-size="14">',
        "\n".join(groups), "</g></svg>"])


if __name__ == "__main__":
    frames = record()
    OUT.write_text(render(frames), encoding="utf-8")
    print(f"{OUT.name}: {len(frames)} frames, {sum(s for _, s in frames):.1f}s, "
          f"{OUT.stat().st_size // 1024} KB")

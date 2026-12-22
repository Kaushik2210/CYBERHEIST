"""Log audit: a short, made-up system log and the rules it must follow. One line breaks a rule.

The generator writes a log that follows every rule, then changes one line so it breaks
exactly one listed rule, and checks that no other line breaks any listed rule. So every
log has exactly one answer, and the solver can find it from the text alone.
"""
from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field

from cyberheist.core.rng import GameRNG

RELAYS = ("RLY-1", "RLY-2", "RLY-3", "RLY-4")
SERVERS = ("SRV-A", "SRV-B", "GW-1", "DB-2")
USERS = ("ana", "kofi", "lin", "mara", "otto", "ravi", "sol", "yuki")
LINE_RE = re.compile(r"^\s*(\d+)\s+(\d\d):(\d\d):(\d\d)\s+(\S+)\s+(\w+)\s*(?:(\w+)=(\w+))?\s*$")


@dataclass(frozen=True)
class Entry:
    """One log line."""

    seconds: int            # since midnight
    node: str
    event: str              # LOGIN, OPEN, CLOSE, BACKUP, PING
    key: str = ""           # user / sess / vol
    value: str = ""

    def render(self, n: int) -> str:
        h, m, s = self.seconds // 3600, self.seconds // 60 % 60, self.seconds % 60
        detail = f"{self.key}={self.value}" if self.key else ""
        return f"{n:>2}  {h:02d}:{m:02d}:{s:02d}  {self.node:<6} {self.event:<6} {detail}".rstrip()


def _relay_login(entries: list[Entry]) -> list[int]:
    return [i for i, e in enumerate(entries, 1) if e.event == "LOGIN" and e.node not in RELAYS]


def _backup_window(entries: list[Entry]) -> list[int]:
    return [i for i, e in enumerate(entries, 1) if e.event == "BACKUP" and not 2 * 3600 <= e.seconds < 4 * 3600]


def _session_close(entries: list[Entry]) -> list[int]:
    opened: set[str] = set()
    bad = []
    for i, e in enumerate(entries, 1):
        if e.event == "OPEN":
            opened.add(e.value)
        elif e.event == "CLOSE" and e.value not in opened:
            bad.append(i)
    return bad


def _in_order(entries: list[Entry]) -> list[int]:
    return [i for i in range(2, len(entries) + 1) if entries[i - 1].seconds < entries[i - 2].seconds]


def _single_close(entries: list[Entry]) -> list[int]:
    closed: set[str] = set()
    bad = []
    for i, e in enumerate(entries, 1):
        if e.event == "CLOSE":
            if e.value in closed:
                bad.append(i)
            closed.add(e.value)
    return bad


def _no_sys(entries: list[Entry]) -> list[int]:
    return [i for i, e in enumerate(entries, 1) if e.event == "LOGIN" and e.value == "sys"]


@dataclass(frozen=True)
class Rule:
    """A rule the log must follow: its text, a short name for hints, and its check."""

    text: str
    short: str
    check: Callable[[list[Entry]], list[int]]


RULES: dict[str, Rule] = {
    "relay": Rule("LOGIN only comes from relay nodes RLY-1 to RLY-4.", "a LOGIN from the wrong node", _relay_login),
    "backup": Rule("BACKUP only runs between 02:00 and 03:59.", "a BACKUP at the wrong time", _backup_window),
    "session": Rule("Every CLOSE ends a session OPENed earlier in the log.", "a CLOSE with no OPEN before it",
                    _session_close),
    "sys": Rule("The account 'sys' never logs in.", "a LOGIN by sys", _no_sys),
    "order": Rule("Timestamps never go backwards.", "a line out of time order", _in_order),
    "double": Rule("A session is never CLOSEd twice.", "a session closed twice", _single_close),
}


def violations(entries: list[Entry], rules: list[str]) -> list[int]:
    """Line numbers (1-based) that break any of ``rules``, in order."""
    return sorted({n for r in rules for n in RULES[r].check(entries)})


def parse(lines: list[str]) -> list[Entry]:
    """Read rendered log lines back into entries."""
    out = []
    for line in lines:
        m = LINE_RE.match(line)
        if not m:
            raise ValueError(f"not a log line: {line!r}")
        _, h, mi, s, node, event, key, value = m.groups()
        out.append(Entry(int(h) * 3600 + int(mi) * 60 + int(s), node, event, key or "", value or ""))
    return out


def solve(lines: list[str], rule_texts: list[str]) -> int:
    """The answer, worked out only from what the player sees: the log text and the rule list."""
    by_text = {r.text: rid for rid, r in RULES.items()}
    found = violations(parse(lines), [by_text[t] for t in rule_texts])
    if len(found) != 1:
        raise ValueError(f"expected one broken line, found {found}")
    return found[0]


@dataclass
class AuditPuzzle:
    """One audit: the log, the listed rules, the line that breaks one, and the guesses so far."""

    entries: list[Entry]
    rules: list[str]
    answer: int
    broken: str
    attempts: int
    guesses: list[int] = field(default_factory=list)
    hints_given: int = 0
    cleared: list[int] = field(default_factory=list)
    solved: bool = False
    rng: GameRNG = field(default_factory=lambda: GameRNG(0))

    def text(self) -> list[str]:
        return [e.render(n) for n, e in enumerate(self.entries, 1)]

    def rule_lines(self) -> list[str]:
        return [f"{chr(65 + i)}. {RULES[r].text}" for i, r in enumerate(self.rules)]

    @property
    def remaining(self) -> int:
        return self.attempts - len([g for g in self.guesses if g != self.answer])

    def guess(self, n: int) -> bool | None:
        """True if ``n`` is the line, False if it's a clean line, None if it isn't a line at all."""
        if not 1 <= n <= len(self.entries):
            return None
        self.guesses.append(n)
        self.solved = n == self.answer
        return self.solved

    def next_hint(self) -> str | None:
        """One hint per puzzle: which kind of rule is broken."""
        if self.hints_given:
            return None
        self.hints_given += 1
        return f"Look for {RULES[self.broken].short}."

    def reveal_clean(self, count: int = 3) -> list[int]:
        """Mark up to ``count`` clean lines the player hasn't tried or been told about (Quantum Decoder)."""
        pool = [n for n in range(1, len(self.entries) + 1)
                if n != self.answer and n not in self.guesses and n not in self.cleared]
        picked = sorted(self.rng.sample(pool, min(count, len(pool))))
        self.cleared += picked
        return picked

    def add_attempt(self) -> None:
        """Emergency Override: one extra attempt."""
        self.attempts += 1

    def solver_answer(self) -> str:
        return str(solve(self.text(), [RULES[r].text for r in self.rules]))


def _clean_log(rng: GameRNG, lines: int) -> list[Entry]:
    """A log that follows every rule, running from about 01:40 to about 04:30."""
    t = 6000 + rng.randint(0, 600)
    span = max(1, (16200 - t) // lines)
    entries: list[Entry] = []
    open_sessions: list[str] = []
    sess = 40 + rng.randint(0, 20)
    for _ in range(lines):
        t += rng.randint(span // 2, span)
        kind = rng.choice(["LOGIN", "LOGIN", "OPEN", "OPEN", "CLOSE", "PING", "PING", "BACKUP"])
        if kind == "CLOSE" and not open_sessions:
            kind = "OPEN"
        if kind == "BACKUP" and not 2 * 3600 <= t < 4 * 3600:
            kind = "PING"
        if kind == "LOGIN":
            entries.append(Entry(t, rng.choice(RELAYS), "LOGIN", "user", rng.choice(USERS)))
        elif kind == "OPEN":
            sess += rng.randint(1, 4)
            open_sessions.append(str(sess))
            entries.append(Entry(t, rng.choice(SERVERS), "OPEN", "sess", str(sess)))
        elif kind == "CLOSE":
            sid = open_sessions.pop(rng.randint(0, len(open_sessions) - 1))
            entries.append(Entry(t, rng.choice(SERVERS), "CLOSE", "sess", sid))
        elif kind == "BACKUP":
            entries.append(Entry(t, rng.choice(SERVERS), "BACKUP", "vol", str(rng.randint(1, 9))))
        else:
            entries.append(Entry(t, rng.choice(SERVERS + RELAYS), "PING"))
    return entries


def _break(rng: GameRNG, entries: list[Entry], rule: str) -> int | None:
    """Change one line so it breaks ``rule``. Returns its 1-based number, or None if this log can't."""
    if rule in ("relay", "sys"):
        targets = [i for i, e in enumerate(entries) if e.event == "LOGIN"]
    elif rule == "backup":
        targets = [i for i, e in enumerate(entries) if e.event == "PING" and not 2 * 3600 <= e.seconds < 4 * 3600]
    elif rule == "order":
        targets = [i for i in range(1, len(entries) - 1) if entries[i].event in ("PING", "OPEN", "LOGIN")]
    elif rule == "double":
        closed = {e.value: n for n, e in enumerate(entries) if e.event == "CLOSE"}
        targets = [i for i, e in enumerate(entries) if e.event == "PING" and any(n < i for n in closed.values())]
    else:
        targets = [i for i, e in enumerate(entries) if e.event in ("CLOSE", "PING")]
    if not targets:
        return None
    i = rng.choice(targets)
    e = entries[i]
    if rule == "relay":
        entries[i] = Entry(e.seconds, rng.choice(SERVERS), "LOGIN", "user", e.value)
    elif rule == "sys":
        entries[i] = Entry(e.seconds, e.node, "LOGIN", "user", "sys")
    elif rule == "backup":
        entries[i] = Entry(e.seconds, rng.choice(SERVERS), "BACKUP", "vol", str(rng.randint(1, 9)))
    elif rule == "order":
        earlier = entries[i - 1].seconds - rng.randint(60, 900)
        entries[i] = Entry(earlier, e.node, e.event, e.key, e.value)
    elif rule == "double":
        sid = rng.choice([c.value for c in entries[:i] if c.event == "CLOSE"])
        entries[i] = Entry(e.seconds, rng.choice(SERVERS), "CLOSE", "sess", sid)
    else:
        entries[i] = Entry(e.seconds, rng.choice(SERVERS), "CLOSE", "sess", str(90 + rng.randint(0, 9)))
    return i + 1


def generate(rng: GameRNG, lines: int = 12, rules: int = 3, attempts: int = 3) -> AuditPuzzle:
    """A log of ``lines`` lines, ``rules`` listed rules, and exactly one line that breaks one of them."""
    for tries in range(200):
        r = rng.fork(f"audit-{tries}")
        listed = r.sample(list(RULES), max(1, min(rules, len(RULES))))
        entries = _clean_log(r, lines)
        broken = r.choice(listed)
        answer = _break(r, entries, broken)
        if answer is not None and violations(entries, listed) == [answer]:
            return AuditPuzzle(entries, listed, answer, broken, attempts, rng=r.fork("reveal"))
    raise RuntimeError("could not build an audit log")  # pragma: no cover - never seen in 5,000 seeds

"""Mission runner: tick clock, detection, the HUD, and the interactive loop for each stage."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from collections.abc import Callable, Iterable

from cyberheist.challenges import audit, circuit, encryption, escape, firewall, logic, network, password
from cyberheist.challenges.detection import DetectionMeter
from cyberheist.core.rng import GameRNG
from cyberheist.core.state import MissionAborted, MissionFailed
from cyberheist.interface import commands, screens
from cyberheist.interface.ui import UI, visible_len
from cyberheist.systems.debrief import ChainLog, StageLog, biggest_leak, summarize
from cyberheist.systems.inventory import Inventory
from cyberheist.systems.random_events import EventEngine

ITEM_ALIASES = {
    "toolkit": "cipher_toolkit", "cipher": "cipher_toolkit",
    "decoder": "quantum_decoder", "quantum": "quantum_decoder",
    "scanner": "data_scanner", "override": "emergency_override",
}
ALIASES_BY_ID = {"cipher_toolkit": "toolkit", "quantum_decoder": "decoder",
                 "data_scanner": "scanner", "emergency_override": "override"}


class MissionContext:
    """Shared state for one mission run."""

    def __init__(self, ui: UI, rng: GameRNG, cfg: dict[str, Any], difficulty: str = "normal",
                 grace_ticks: int = 40, max_ticks: int = 200, neural: bool = False,
                 ghost_proxy: bool = False, signal_mask: bool = False,
                 inventory: Inventory | None = None, events: bool = False) -> None:
        """Set up the clock and the detection meter. Equipped passives in ``inventory`` apply.

        With ``events=True`` seeded random events roll once per tick block.
        """
        self.inventory = inventory
        self.events = EventEngine(cfg["events"], rng.fork("events")) if events else None
        self.bonus_credits = 0
        self.free_hints = 0
        self.free_reveals = 0
        if inventory is not None:
            gear = inventory.loadout()
            neural = neural or gear["neural"]
            ghost_proxy = ghost_proxy or gear["ghost_proxy"]
            signal_mask = signal_mask or gear["signal_mask"]
        self.items_used: list[str] = []
        self.solved: dict[str, int] = {}
        self.puzzle: Any = None
        self.stage_kind = ""
        self.ui, self.rng, self.cfg = ui, rng, cfg
        self.difficulty = difficulty
        self.diff = cfg["difficulty"][difficulty]
        self.meter = DetectionMeter(cfg["detection"], self.diff["detection_mult"], ghost_proxy, signal_mask)
        self.tick_cfg = cfg["ticks"]
        self.tick_mult = self.tick_cfg["neural_mult"] if neural else 1.0
        self.grace = max(5, grace_ticks + self.diff["grace_bonus"])
        self.max_ticks = max_ticks
        self.ticks = 0.0
        self.wrong_guesses = 0
        self.log = StageLog("", "")
        self.logs: list[StageLog] = []
        self.debrief = True
        self.tips: set[str] = set()
        self.last_answer = ""
        self.practice = False
        self.extra_attempts = 0
        self.objective = ""
        self.help_text = ""
        self.found_hidden = False
        self.patrol_rate = 0.0

    # -- clock & detection -------------------------------------------------------
    def spend(self, kind: str = "command", count: float = 1) -> None:
        """Spend ticks; time past the grace period raises detection, as does an active patrol."""
        before = self.ticks
        cost = self.tick_cfg[kind] * count * self.tick_mult
        self.ticks += cost
        over = max(0.0, self.ticks - max(before, self.grace))
        if over:
            self.meter.overtime(over)
        if self.patrol_rate:
            self.meter.add(self.patrol_rate * cost)
        if self.events is not None:
            self.events.on_ticks(self, before, self.ticks)
        self.check()

    def wrong(self, careful: bool = False) -> None:
        """Penalty for a wrong guess: detection and extra ticks.

        A careful guess (one that fits every clue seen so far) costs only
        ``careful_probe`` times the usual detection; a careless one costs the full amount.
        """
        self.wrong_guesses += 1
        scale = self.cfg["detection"]["careful_probe"] if careful else 1.0
        self.meter.add(self.cfg["detection"]["wrong_guess"] * scale)
        self.spend("wrong_guess")

    def probe_note(self, careful: bool) -> None:
        """Tell the player whether their guess was a careful probe."""
        if careful:
            self.ui.say("  careful probe: fits every clue so far, detection halved", "dim")
        else:
            self.ui.say("  careless probe: contradicts earlier feedback, full detection", "warn")

    def check(self) -> None:
        """Raise MissionFailed when a failure condition is met (never in practice)."""
        if self.practice:
            return
        if self.meter.failed:
            raise MissionFailed("Detection reached 100%. Trace complete.")
        if self.ticks > self.max_ticks:
            raise MissionFailed("Tick budget exhausted. The window closed.")

    def cooldown(self) -> None:
        """Clearing a stage lets the trace cool off a little."""
        self.meter.reduce(self.cfg["detection"]["stage_cooldown"])

    # -- HUD & input ---------------------------------------------------------------
    def hud(self) -> None:
        """Print the one-line heads-up display, kept within 80 columns."""
        m = self.meter
        limit = "" if self.practice else f"/{self.max_ticks}"     # practice has no real time limit
        if self.ui.plain:
            self.ui.say(f"Detection {m.level:.0f} percent, {m.status}. Ticks {self.ticks:.0f}"
                        + ("" if self.practice else f" of {self.max_ticks}") + "."
                        + (f" Goal: {self.objective}." if self.objective else ""))
            return
        bar = self.ui.bar(m.level, 100, 12, m.role)
        left = (f"DET {bar} {m.level:3.0f}% {self.ui.paint(f'{m.status:<8}', m.role)} | "
                f"T {self.ticks:.0f}{limit} | ")
        room = 80 - visible_len(left)
        goal = self.objective if len(self.objective) <= room else self.objective[:room - 3] + "..."
        self.ui.say(left + self.ui.paint(goal, "dim"))

    def ask(self, label: str, auto: Callable[[], str] | None = None) -> str:
        """Prompt, handling the shared commands: '?', 'status', 'b', and '!!' to repeat the last answer."""
        while True:
            raw = self.ui.prompt(label, auto)
            cmd = raw.strip().lower()
            if cmd == "!!":
                if not self.last_answer:
                    self.ui.warn("Nothing to repeat yet.")
                    continue
                self.ui.info(f"Repeating: {self.last_answer}")
                return self.last_answer
            if cmd in ("?", "help"):
                self.ui.info(self.help_text or "Type an answer, 'status' for the HUD.")
            elif cmd == "status":
                self.hud()
            elif cmd == "b":
                self.ui.warn("No going back mid-stage. Finish it, or wait for the stage break.")
            elif cmd in ("inv", "items"):
                self.show_items()
            elif cmd.startswith("use "):
                self.use_item(cmd[4:].strip())
            elif cmd:
                self.last_answer = raw.strip()
                return self.last_answer

    # -- items ---------------------------------------------------------------------
    def show_items(self) -> None:
        """List consumables and equipped gear."""
        inv = self.inventory
        if inv is None or not inv.rows:
            self.ui.info("Inventory empty. Visit the black market between missions.")
            return
        gear = [inv.cfg[i]["name"] for i in inv.equipped()]
        cons = [f"{inv.cfg[i]['name']} x{inv.uses(i)} (use {ALIASES_BY_ID[i]})"
                for i in inv.rows if inv.kind(i) == "consumable"]
        self.ui.info("Equipped: " + (", ".join(gear) or "none"))
        self.ui.info("Consumables: " + (", ".join(cons) or "none"))

    def use_item(self, name: str) -> bool:
        """Use a consumable on the current stage. Charges are spent only when it has an effect."""
        if name == "intel":
            if self.free_reveals <= 0:
                self.ui.warn("No banked intel. Hidden intel events add some.")
                return False
            message = self._apply_item("quantum_decoder")
            if message is None:
                self.ui.warn("Intel has no use on this stage. Kept for later.")
                return False
            self.free_reveals -= 1
            self.ui.ok(message.replace("Decoder", "Intel"))
            return True
        iid = ITEM_ALIASES.get(name, name)
        inv = self.inventory
        if inv is None or iid not in inv.cfg or inv.kind(iid) != "consumable":
            self.ui.warn("Usable items: toolkit, decoder, scanner, override.")
            return False
        if not inv.owns(iid):
            self.ui.warn(f"You have no {inv.cfg[iid]['name']} left.")
            return False
        message = self._apply_item(iid)
        if message is None:
            self.ui.warn(f"{inv.cfg[iid]['name']} has no effect here. Charge kept.")
            return False
        inv.consume(iid)
        self.items_used.append(iid)
        self.ui.ok(message)
        return True

    def _apply_item(self, iid: str) -> str | None:
        p, kind = self.puzzle, self.stage_kind
        if iid == "cipher_toolkit" and kind == "cipher":
            hint = p.next_hint()
            return f"Toolkit hint: {hint}" if hint else None
        if iid == "quantum_decoder":
            if kind == "firewall":
                got = p.reveal_slot()
                return f"Decoder: slot {got[0] + 1} is {p.pool[got[1]]}." if got else None
            if kind == "password":
                got = p.reveal_position()
                return f"Decoder: character {got[0] + 1} is '{got[1]}'." if got else None
            if kind == "cipher":
                return f"Decoder: {p.reveal_detail()}"
            if kind == "circuit":
                got = p.hint()
                return f"Decoder: route {got[0]} starts {got[1]}." if got else None
            if kind == "logic":
                got = p.reveal()
                return f"Decoder: relay {got[0]} is in slot {got[1]}." if got else None
            if kind == "audit":
                clean = p.reveal_clean()
                return f"Decoder: line(s) {', '.join(map(str, clean))} are clean." if clean else None
        if iid == "emergency_override" and kind in ("firewall", "password", "cipher", "audit", "logic", "circuit"):
            p.add_attempt()
            return f"Override: +1 attempt ({p.remaining} left)."
        if iid == "data_scanner" and kind == "network":
            unseen = sorted(p.hidden - p.discovered)
            if not unseen:
                return None
            p.discovered |= set(unseen)
            return f"Scanner: hidden node(s) revealed without a trace: {', '.join(unseen)}."
        return None


# -- stage players -------------------------------------------------------------------
def play_firewall(ctx: MissionContext, params: dict[str, Any]) -> None:
    """Interactive firewall stage.

    Difficulty decides how tight the lock is: Normal and Hard give exactly the solver's
    guess count plus a small margin, and Hard lets a rule appear more than once.
    """
    d = ctx.diff
    p = firewall.generate(ctx.rng.fork("firewall"), params.get("pool", 6),
                          params.get("length", 4) + d["code_length_delta"],
                          params.get("attempts", 8) + d["attempt_bonus"],
                          repeats=bool(params.get("repeats", d.get("firewall_repeats", False))),
                          margin=params.get("margin", d.get("firewall_margin")))
    p.attempts += ctx.extra_attempts
    ctx.puzzle, ctx.stage_kind = p, "firewall"
    ctx.objective = f"Crack the {p.length}-rule firewall chain"
    ctx.help_text = ("Enter rule numbers in order, e.g. '1 4 2 6'. Exact = right rule, right slot."
                     + (" Rules can repeat." if p.repeats else ""))
    notes = [ctx.ui.paint(f"{p.length} slots, {p.attempts} attempts"
                          + (". Rules MAY REPEAT in this chain." if p.repeats else ". Each rule used once."),
                          "warn" if p.repeats else "dim")]
    ctx.ui.box("FIREWALL", [f"{i + 1}. {r}" for i, r in enumerate(p.pool)] + [""] + notes)
    crack_chain(ctx, p, "Firewall")


def crack_chain(ctx: MissionContext, p: firewall.FirewallPuzzle, name: str) -> None:
    """Guess loop shared by firewall stages and locked network nodes. Raises MissionFailed."""
    chain = ChainLog(name if name == "Firewall" else f"Lock {name}", p.par)
    ctx.log.chains.append(chain)
    while not p.solved:
        if p.remaining <= 0:
            raise MissionFailed(f"{name} locked out: no attempts left.")
        ctx.hud()
        raw = ctx.ask(f"chain ({p.remaining} left)", p.next_solver_guess)
        parsed = p.parse(raw)
        if isinstance(parsed, str):
            ctx.ui.warn(parsed)
            continue
        clash = next((i for i, (g, fb) in enumerate(p.history, 1) if firewall.score(parsed, g) != fb), None)
        careful = clash is None
        exact, partial = p.guess(parsed)
        chain.used, chain.solved = len(p.history), p.solved
        if clash is not None:
            chain.careless.append((chain.used, clash))
        ctx.spend()
        if p.solved:
            used = len(p.history)
            verdict = ("You beat the solver!" if used < p.par
                       else "Matched the solver." if used == p.par else "Solver was faster.")
            ctx.ui.ok(f"{name} chain accepted in {used} probe(s). Solver par: {p.par}. {verdict}")
        else:
            ctx.ui.say(f"  exact {exact}  partial {partial}", "accent")
            ctx.probe_note(careful)
            ctx.wrong(careful)


def play_cipher(ctx: MissionContext, params: dict[str, Any]) -> None:
    """Interactive encryption-lab stage. Tough mode (Normal and Hard by default) hides more
    and makes every lab-tool use raise detection."""
    tough = bool(params.get("tough", ctx.difficulty != "easy"))
    p = encryption.generate(ctx.rng.fork(f"cipher-{params['kind']}"), params["kind"],
                            params.get("attempts", 3) + max(0, ctx.diff["attempt_bonus"]), tough=tough)
    p.attempts += ctx.extra_attempts
    ctx.puzzle, ctx.stage_kind = p, "cipher"
    ctx.objective = f"Decode the {p.kind} intercept"
    ctx.help_text = ("Type the plaintext. 'hint' costs ticks; 'shift N', 'apply KEY' and 'unhex' are lab tools"
                     + (" (each use is logged: +detection)." if tough else "."))
    ctx.ui.box(f"CIPHER LAB: {p.kind.upper()}", [p.brief, "", p.ciphertext])
    ctx.log.tough = tough
    while not p.solved:
        if p.remaining <= 0:
            raise MissionFailed("Cipher lab locked: too many wrong decodes.")
        ctx.hud()
        raw = ctx.ask(f"decode ({p.remaining} left)", p.solver_answer)
        low = raw.lower()
        if low == "hint":
            hint = p.next_hint()
            ctx.ui.info(hint or "No hints left.")
            ctx.log.hints += bool(hint)
            if hint and ctx.free_hints > 0:
                ctx.free_hints -= 1
                ctx.ui.ok("Free hint from the exposed vulnerability.")
            elif hint:
                ctx.spend("hint")
        elif low == "unhex" or low.startswith(("shift ", "apply ")):
            verb, _, arg = raw.partition(" ")
            ctx.ui.say(p.tool(arg.strip(), verb.lower()), "accent")
            ctx.log.tools += 1
            if tough:
                ctx.meter.add(ctx.cfg["detection"]["lab_tool"])
            ctx.spend("tool")
        elif p.check(raw):
            ctx.spend()
            ctx.ui.ok("Plaintext confirmed.")
        else:
            ctx.ui.warn("That doesn't decode cleanly.")
            ctx.wrong()


AUDIT_SIZES = {"easy": (8, 2), "normal": (12, 3), "hard": (16, 4)}


def play_audit(ctx: MissionContext, params: dict[str, Any]) -> None:
    """Interactive log-audit stage: find the one log line that breaks a listed rule.

    Bigger logs and more rules on harder settings. 'hint' names the kind of rule broken.
    """
    lines, rules = AUDIT_SIZES[ctx.difficulty]
    p = audit.generate(ctx.rng.fork("audit"), lines=params.get("lines", lines), rules=params.get("rules", rules),
                       attempts=params.get("attempts", 3) + max(0, ctx.diff["attempt_bonus"]))
    p.attempts += ctx.extra_attempts
    ctx.puzzle, ctx.stage_kind = p, "audit"
    ctx.objective = "Find the log line that breaks a rule"
    ctx.help_text = ("Type the number of the one line that breaks a rule. 'hint' names the kind of rule "
                     "(costs ticks). 'use decoder' marks clean lines.")
    ctx.ui.box("SYSTEM LOG", ["Rules:"] + p.rule_lines() + [""] + p.text()
               + ["", ctx.ui.paint(f"Exactly one line breaks a rule. {p.attempts} attempts.", "dim")])
    while not p.solved:
        if p.remaining <= 0:
            raise MissionFailed("Audit failed: too many clean lines flagged.")
        ctx.hud()
        raw = ctx.ask(f"line # ({p.remaining} left)", p.solver_answer).strip().lower()
        if raw == "hint":
            hint = p.next_hint()
            ctx.ui.info(f"Rule hint: {hint}" if hint else "No hints left.")
            if hint:
                ctx.log.hints += 1
                if ctx.free_hints > 0:
                    ctx.free_hints -= 1
                    ctx.ui.ok("Free hint from the exposed vulnerability.")
                else:
                    ctx.spend("hint")
            continue
        if not raw.isdigit():
            ctx.ui.warn(f"Type a line number from 1 to {len(p.entries)}, or 'hint'.")
            continue
        result = p.guess(int(raw))
        if result is None:
            ctx.ui.warn(f"Pick a line from 1 to {len(p.entries)}.")
        elif result:
            ctx.spend()
            ctx.ui.ok(f"Line confirmed: {audit.RULES[p.broken].short}.")
        else:
            ctx.ui.warn(f"Line {raw} is clean.")
            ctx.wrong()


LOGIC_SIZES = {"easy": 3, "normal": 4, "hard": 5}


def play_logic(ctx: MissionContext, params: dict[str, Any]) -> None:
    """Interactive logic-grid lock: work out the one order of relays the clues allow."""
    p = logic.generate(ctx.rng.fork("logic"), size=params.get("size", LOGIC_SIZES[ctx.difficulty]),
                       attempts=params.get("attempts", 3) + max(0, ctx.diff["attempt_bonus"]))
    p.attempts += ctx.extra_attempts
    ctx.puzzle, ctx.stage_kind = p, "logic"
    relays = " ".join(logic.LETTERS[:p.size])
    ctx.objective = "Put the relays in slot order"
    ctx.help_text = (f"Type relays {relays} in slot order, slot 1 first, e.g. '{' '.join(reversed(relays.split()))}'. "
                     "'hint' places one relay (costs ticks).")
    ctx.ui.box("LOGIC LOCK", [f"Relays {relays} sit in slots 1-{p.size}, one per slot.", ""] + p.clue_lines()
               + ["", ctx.ui.paint(f"Exactly one order fits. {p.attempts} attempts.", "dim")])
    while not p.solved:
        if p.remaining <= 0:
            raise MissionFailed("Logic lock sealed: no attempts left.")
        ctx.hud()
        raw = ctx.ask(f"order ({p.remaining} left)", p.solver_answer).strip()
        if raw.lower() == "hint":
            got = p.reveal()
            ctx.ui.info(f"Hint: relay {got[0]} is in slot {got[1]}." if got else "No hints left.")
            if got:
                ctx.log.hints += 1
                ctx.spend("hint")
            continue
        result = p.guess(raw)
        if result is None:
            ctx.ui.warn(f"Type the relays in slot order, each of {relays} once. Example: "
                        f"{' '.join(reversed(relays.split()))}")
        elif result[0]:
            ctx.spend()
            ctx.ui.ok("Order confirmed. The lock opens.")
        else:
            ctx.ui.warn(f"Wrong order: {result[1]} of {p.size} relays in the right slot.")
            ctx.wrong()


CIRCUIT_SIZES = {"easy": (5, 2), "normal": (6, 3), "hard": (7, 4)}


def play_circuit(ctx: MissionContext, params: dict[str, Any]) -> None:
    """Interactive circuit routing: connect each pair of terminals without crossings."""
    size, pairs = CIRCUIT_SIZES[ctx.difficulty]
    b = circuit.generate(ctx.rng.fork("circuit"), size=params.get("size", size), pairs=params.get("pairs", pairs),
                         attempts=params.get("attempts", 3) + max(0, ctx.diff["attempt_bonus"]))
    b.attempts += ctx.extra_attempts
    ctx.puzzle, ctx.stage_kind = b, "circuit"
    ctx.objective = "Connect every pair of terminals"
    ctx.help_text = ("Type a terminal letter and moves from either end: 'A RRDDL' (U D L R). Routes can't cross "
                     "walls (#), other routes or terminals. 'clear A' removes a route, 'board' redraws, "
                     "'hint' starts a route (costs ticks).")
    ctx.ui.box("CIRCUIT BOARD", b.render() + ["", "Connect each pair of letters. " + ctx.help_text.split(". ")[0] + ".",
                                              ctx.ui.paint(f"{b.attempts} attempts for routes that don't fit.", "dim")])
    while not b.solved:
        if b.remaining <= 0:
            raise MissionFailed("Circuit burned out: too many routes that didn't fit.")
        ctx.hud()
        raw = ctx.ask(f"route ({b.remaining} left)", b.solver_answer).strip()
        low = raw.lower()
        if low == "board":
            ctx.ui.box("CIRCUIT BOARD", b.render())
            continue
        if low == "hint":
            got = b.hint()
            ctx.ui.info(f"Hint: route {got[0]} starts {got[1]}." if got else "No hints left.")
            if got:
                ctx.log.hints += 1
                ctx.spend("hint")
            continue
        if low.startswith("clear"):
            letter = low[5:].strip().upper()
            ctx.ui.info(f"Route {letter} cleared." if letter and b.clear(letter) else "Type 'clear' and a letter.")
            continue
        if " " not in raw:
            ctx.ui.warn("Type a terminal letter and moves, e.g. 'A RRDDL'.")
            continue
        problem = b.route(raw)
        ctx.spend()
        if problem is None:
            ctx.ui.ok(f"Route {raw.split()[0].upper()} placed.")
            ctx.ui.box("CIRCUIT BOARD", b.render())
        else:
            ctx.ui.warn(problem)
            b.wrong += 1
            ctx.wrong()
    ctx.ui.ok("Circuit complete. Power flows.")


def play_password(ctx: MissionContext, params: dict[str, Any]) -> None:
    """Interactive password stage.

    Difficulty sets the digit-range width, whether a digit-sum clue is given, whether
    the word list is hidden behind letter clues, and how tight the attempt limit is.
    """
    d = ctx.diff
    p = password.generate(ctx.rng.fork("password"), params.get("words", 8), params.get("digits", 2),
                          params.get("symbols", 4), params.get("range", d.get("password_range", 3)),
                          params.get("attempts", 6) + d["attempt_bonus"],
                          hide_words=bool(params.get("hide_words", d.get("password_hide_words", False))),
                          sum_clue=bool(params.get("sum_clue", d.get("password_sum_clue", False))),
                          margin=params.get("margin", d.get("password_margin")))
    p.attempts += ctx.extra_attempts
    ctx.puzzle, ctx.stage_kind = p, "password"
    ctx.objective = "Recover the passphrase"
    ctx.help_text = "Marks: + right place, ~ elsewhere in the password, . not in it."
    ctx.ui.box("PASSPHRASE", p.clues() + [ctx.ui.paint(f"{p.attempts} attempts.", "dim")])
    chain = ChainLog("Passphrase", p.par, noun="guess")
    ctx.log.chains.append(chain)
    while not p.solved:
        if p.remaining <= 0:
            raise MissionFailed("Account locked: no attempts left.")
        ctx.hud()
        raw = ctx.ask(f"passphrase ({p.remaining} left)", p.next_solver_guess)
        err = p.validate(raw)
        if err:
            ctx.ui.warn(err)
            continue
        guess = raw.strip().upper()
        clash = next((i for i, (g, m) in enumerate(p.history, 1) if password.feedback(guess, g) != m), None)
        careful = clash is None
        marks = p.guess(raw)
        chain.used, chain.solved = len(p.history), p.solved
        if clash is not None:
            chain.careless.append((chain.used, clash))
        ctx.spend()
        if p.solved:
            used = len(p.history)
            ctx.ui.ok(f"Passphrase accepted in {used} guess(es). Solver par: {p.par}.")
        else:
            ctx.ui.say(f"  {guess}\n  {marks}", "accent")
            ctx.probe_note(careful)
            ctx.wrong(careful)


def play_network(ctx: MissionContext, params: dict[str, Any]) -> None:
    """Interactive network-mapping stage.

    Tough mode (Normal and Hard by default): every scan adds detection (deep scans for
    hidden nodes cost double), and the safest route runs through a locked node whose
    access chain must be cracked first. At least one route is always unlocked.
    """
    tough = bool(params.get("tough", ctx.difficulty != "easy"))
    m = network.generate(ctx.rng.fork("network"), params.get("target", "DATABASE"), params.get("hidden", 1),
                         params.get("locks", 1 if tough else 0))
    scan_cost = ctx.cfg["detection"]["network_scan"] if tough else 0
    ctx.log.tough = tough
    ctx.objective = f"Map the network and route to {m.target}"
    ctx.help_text = ("'scan' reveals the next layer (costs ticks" + (" and detection" if tough else "")
                     + "). 'routes' lists paths. 'route N' commits; locked nodes must be cracked first. "
                     "'map' draws the map. 'use scanner' reveals hidden nodes with no detection.")
    ctx.puzzle, ctx.stage_kind = m, "network"
    plan = iter(m.solver_commands())
    ctx.log.scans_needed = m.solver_commands().count("scan")
    while True:
        ctx.hud()
        raw = ctx.ask("net", lambda: next(plan, "route 1")).lower()
        word, _, rest = raw.partition(" ")
        verb = commands.match(word, ["route"] if rest else ["scan", "map", "routes"])
        cmd = f"{verb} {rest}".strip() if verb else raw
        if cmd == "scan":
            found = m.scan()
            ctx.log.scans += 1
            ctx.spend("scan")
            if scan_cost:
                ctx.meter.add(scan_cost * (2 if set(found) & m.hidden else 1))
                ctx.check()
            ctx.ui.say("  found: " + (", ".join(found) if found else "nothing new"), "accent")
        elif cmd == "map":
            screens.network_map(ctx.ui, m)
        elif cmd == "routes":
            rows = [(i + 1, r.risk, r.rating, network.route_label(r)) for i, r in enumerate(m.routes())]
            if rows:
                ctx.ui.table(["#", "RISK", "RATING", "ROUTE"], rows)
                if any(r.locked for r in m.routes()):
                    ctx.ui.say("  * locked node: crack its access chain to pass", "warn")
            else:
                ctx.ui.warn(f"{m.target} not found yet. Keep scanning.")
        elif cmd.startswith("route "):
            routes = m.routes()
            try:
                r = routes[int(cmd.split()[1]) - 1]
            except (ValueError, IndexError):
                ctx.ui.warn("Pick a route number from 'routes'.")
                continue
            best = _best_route(m)
            for node in r.locked:
                unlock_node(ctx, node)
            added = network.route_detection(r.rating, ctx.rng.fork("route"), ctx.cfg["detection"])
            ctx.log.route = {"label": network.route_label(r).replace("*", ""), "rating": r.rating,
                             "added": added, "best_label": network.route_label(best),
                             "best_rating": best.rating, "best_locked": bool(best.locked)}
            ctx.meter.add(added)
            ctx.spend()
            ctx.found_hidden = m.found_hidden()
            ctx.ui.ok(f"Routed via {network.route_label(r).replace('*', '')} ({r.rating} risk).")
            return
        else:
            ctx.ui.warn(commands.unknown(word, ["scan", "map", "routes", "route N"]))


def _best_route(m: network.NetworkMap) -> network.Route:
    """Safest route on the fully mapped network: what the debrief compares against."""
    full = network.NetworkMap(dict(m.edges), set(m.hidden), m.target, set(m.nodes), m.scans, set(m.locked))
    return full.routes()[0]


def unlock_node(ctx: MissionContext, node: str) -> None:
    """Crack the short access chain guarding a locked network node."""
    p = firewall.generate(ctx.rng.fork(f"lock-{node}"), 6, 3, 0, margin=2)
    ctx.ui.box(f"{node} IS LOCKED", [f"{i + 1}. {r}" for i, r in enumerate(p.pool)] + [
        "", ctx.ui.paint(f"Crack its 3-rule access chain: {p.attempts} attempts.", "warn")])
    previous = ctx.puzzle, ctx.stage_kind
    ctx.puzzle, ctx.stage_kind = p, "firewall"
    try:
        crack_chain(ctx, p, node)
    finally:
        ctx.puzzle, ctx.stage_kind = previous


def play_escape(ctx: MissionContext, params: dict[str, Any]) -> None:
    """Interactive escape stage.

    Tough mode (Normal and Hard by default) uses memory, sequence and clue rounds:
    a code or lane sequence is shown, the screen clears, and you type it from memory.
    Hard makes the codes and sequences longer.
    """
    tough = bool(params.get("tough", ctx.difficulty != "easy"))
    seq = escape.generate(ctx.rng.fork("escape"), params.get("rounds", 3),
                          params.get("slack", 4) + max(0, ctx.diff["attempt_bonus"]),
                          tough=tough, hard=ctx.difficulty == "hard")
    ctx.objective = "Get out before the countdown ends"
    ctx.help_text = ("Answer each round: an option number or lane name, a code, or a lane sequence "
                     "(names or initials). Memorised items vanish once you press ENTER.")
    while not seq.escaped:
        if seq.out_of_time:
            raise MissionFailed("Countdown expired before you got out.")
        rnd = seq.current
        assert rnd is not None              # not escaped yet, so a round remains
        if rnd.memorize:
            ctx.ui.box("MEMORISE", [ctx.ui.paint(rnd.memorize, "accent")], role="warn")
            ctx.ui.wait("Press ENTER when you have it (the screen will clear)")
            ctx.ui.clear_screen()
        ctx.ui.say(f"[{seq.ticks_left} ticks] {rnd.prompt}", "warn")
        for i, opt in enumerate(rnd.options, 1):
            ctx.ui.say(f"  {i}. {opt}")
        kind = rnd.kind
        ok = seq.answer(ctx.ask("escape", seq.solver_answer))
        ctx.spend("escape_round")
        if not ok:
            ctx.log.misses.append(kind)
            ctx.ui.warn("Missed. The countdown keeps running.")
            ctx.meter.add(ctx.cfg["detection"]["escape_fail"])
            ctx.check()
    ctx.log.rounds = len(seq.rounds)
    ctx.ui.ok("Clean exit.")


SHELL_HOST = "train-01"
SHELL_COMMANDS = ["help", "scan", "connect", "ls", "cat"]
SHELL_FILES = {
    "welcome.txt": "Welcome, operator. Training flag: GHOST-ZERO. You passed orientation.",
    "notes.txt": "Reminder: every command costs a tick. Watch the clock.",
}


def play_shell(ctx: MissionContext, params: dict[str, Any]) -> None:
    """Tutorial shell: learn help, scan, connect, ls, cat and status on a training node."""
    ctx.objective = f"Find {SHELL_HOST} and read welcome.txt"
    ctx.help_text = "Commands: help, scan, connect <host>, ls, cat <file>, status."
    ctx.ui.box("TRAINING SHELL", ["This is a sandbox. Type 'help' to see the commands.",
                                  "Goal: find the training node, connect, and read welcome.txt."])
    found = connected = False
    plan = iter(["help", "scan", f"connect {SHELL_HOST}", "ls", "cat welcome.txt"])
    while True:
        cmd = ctx.ask("shell", lambda: next(plan, "cat welcome.txt"))
        typed, _, arg = cmd.partition(" ")
        verb, arg = commands.match(typed, SHELL_COMMANDS) or typed.lower(), arg.strip()
        if verb == "help":
            ctx.ui.info(ctx.help_text)
            continue
        ctx.spend()
        ctx.log.commands += 1
        if verb == "scan":
            found = True
            ctx.ui.say(f"  host found: {SHELL_HOST}", "accent")
        elif verb == "connect":
            if not found:
                ctx.ui.warn("No known hosts. Try 'scan' first.")
            elif arg.lower() != SHELL_HOST:
                ctx.ui.warn(f"Unknown host '{arg}'. Known: {SHELL_HOST}")
            else:
                connected = True
                ctx.ui.ok(f"Connected to {SHELL_HOST}.")
        elif verb == "ls":
            ctx.ui.say("  " + "  ".join(SHELL_FILES) if connected else "  (not connected)")
        elif verb == "cat":
            if not connected:
                ctx.ui.warn("Connect to a host first.")
            elif arg not in SHELL_FILES:
                ctx.ui.warn(f"No such file: {arg}")
            else:
                ctx.ui.say("  " + SHELL_FILES[arg], "accent")
                if arg == "welcome.txt":
                    ctx.ui.ok("Orientation complete.")
                    return
        else:
            ctx.ui.warn(commands.unknown(typed, SHELL_COMMANDS))


STAGES: dict[str, Callable[[MissionContext, dict[str, Any]], None]] = {
    "shell": play_shell, "firewall": play_firewall, "cipher": play_cipher,
    "password": play_password, "network": play_network, "escape": play_escape, "audit": play_audit,
    "logic": play_logic, "circuit": play_circuit,
}


def play_stage(ctx: MissionContext, stage: dict[str, Any], where: str) -> None:
    """Play one stage under the heading ``where`` (e.g. 'STAGE 1/3'), log it and debrief it."""
    player = STAGES.get(stage["type"])
    if player is None:
        raise ValueError(f"unsupported stage type {stage['type']!r}")
    if stage["type"] in ctx.tips:
        screens.first_time_tip(ctx.ui, stage["type"])
        ctx.tips.discard(stage["type"])
    ctx.ui.rule()
    ctx.ui.say(f"{where}: {stage.get('label', stage['type'].upper())}", "accent")
    params = stage.get("params", {})
    ctx.patrol_rate = float(params.get("patrol", 0))
    if ctx.patrol_rate:
        ctx.ui.warn("Security patrol active: detection climbs with every tick.")
    ctx.log = StageLog(stage["type"], stage.get("label", stage["type"].title()))
    before = (ctx.ticks, ctx.meter.level, ctx.wrong_guesses)

    def report() -> None:
        ctx.log.ticks = ctx.ticks - before[0]
        ctx.log.detection = ctx.meter.level - before[1]
        ctx.log.wrong = ctx.wrong_guesses - before[2]
        ctx.logs.append(ctx.log)
        if ctx.debrief:
            facts, tips = summarize(ctx.log, ctx.cfg["detection"])
            screens.stage_debrief(ctx.ui, where, ctx.log, facts, tips)

    try:
        player(ctx, params)
    except MissionFailed:      # a real failure; quitting (Ctrl+C, closed input) isn't debriefed
        report()
        raise
    ctx.log.cleared = True
    report()
    ctx.solved[stage["type"]] = ctx.solved.get(stage["type"], 0) + 1
    ctx.patrol_rate = 0.0
    ctx.puzzle, ctx.stage_kind = None, ""


def run_stages(ctx: MissionContext, stages: list[dict[str, Any]], start: int = 0,
               between: Callable[[MissionContext, int], None] | None = None) -> None:
    """Play stages from ``start``, cooling detection between them. Raises MissionFailed.

    ``between(ctx, n)`` runs after stage ``n`` (0-based) when another stage follows;
    the game uses it to checkpoint and offer the pause menu.
    """
    for n, stage in enumerate(stages):
        if n < start:
            continue
        play_stage(ctx, stage, f"STAGE {n + 1}/{len(stages)}")
        if n < len(stages) - 1:
            ctx.cooldown()
            if between is not None:
                between(ctx, n)


# -- missions ----------------------------------------------------------------------
@dataclass
class Mission:
    """One campaign mission, defined as data (see missions/mission_data.py)."""

    mid: int
    title: str
    tier: str
    intro: str
    briefing: str
    primary: list[str]
    optional: list[dict[str, Any]]
    stages: list[dict[str, Any]]
    par_ticks: int
    grace_ticks: int
    max_ticks: int
    reward_xp: int
    reward_credits: int
    completion: str
    failure: list[str] = field(default_factory=lambda: [
        "Detection reaches 100%", "Tick budget runs out", "A lock runs out of attempts"])
    events: bool = True


@dataclass
class MissionResult:
    """Outcome of one mission run."""

    success: bool
    reason: str
    ticks: float
    peak: float
    wrong: int
    optional_done: list[str]
    solved: dict[str, int]
    items_used: list[str]
    bonus_credits: int
    aborted: bool = False
    stages: list[StageLog] = field(default_factory=list)

    @property
    def ghost(self) -> bool:
        """Won with zero detection."""
        return self.success and self.peak == 0


def evaluate_optionals(mission: Mission, ctx: MissionContext) -> list[str]:
    """Ids of optional objectives met by this run."""
    done = []
    for o in mission.optional:
        kind, value = o["kind"], o["value"]
        met = ((kind == "max_ticks" and ctx.ticks <= value)
               or (kind == "max_detection" and ctx.meter.peak < value)
               or (kind == "hidden_node" and ctx.found_hidden)
               or (kind == "no_wrong" and ctx.wrong_guesses <= value))
        if met:
            done.append(o["id"])
    return done


def run_mission(ui: UI, rng: GameRNG, cfg: dict[str, Any], mission: Mission, difficulty: str = "normal",
                inventory: Inventory | None = None, checkpoint: dict[str, Any] | None = None,
                between: Callable[[MissionContext, int], None] | None = None,
                debrief: bool = True, tips: Iterable[str] = ()) -> MissionResult:
    """Play a whole mission (optionally resuming a checkpoint) and return the result.

    ``tips`` names stage types to explain before their first stage (types the player
    has never cleared).

    With ``debrief`` each stage ends with a short report, and a run of several stages
    ends with a summary table. The logs are on ``MissionResult.stages`` either way.
    """
    ctx = MissionContext(ui, rng, cfg, difficulty, mission.grace_ticks, mission.max_ticks,
                         inventory=inventory, events=mission.events)
    ctx.debrief = debrief
    ctx.tips = set(tips)
    start = 0
    if checkpoint:
        start = int(checkpoint.get("stage", 0))
        ctx.ticks = float(checkpoint.get("ticks", 0.0))
        ctx.meter.level = ctx.meter.peak = float(checkpoint.get("detection", 0.0))
        ctx.meter.peak = max(ctx.meter.peak, float(checkpoint.get("peak", 0.0)))
        ctx.wrong_guesses = int(checkpoint.get("wrong", 0))
    reason, success, aborted = "", True, False
    try:
        run_stages(ctx, mission.stages, start, between)
    except MissionFailed as exc:
        success, reason = False, exc.reason
    except MissionAborted:
        success, reason, aborted = False, "Mission aborted by operator.", True
    if debrief and len(ctx.logs) > 1:
        screens.run_summary(ui, ctx.logs, biggest_leak(ctx.logs), cfg["detection"])
    return MissionResult(success, reason, ctx.ticks, ctx.meter.peak, ctx.wrong_guesses,
                         evaluate_optionals(mission, ctx) if success else [], dict(ctx.solved),
                         list(ctx.items_used), ctx.bonus_credits if success else 0, aborted,
                         list(ctx.logs))

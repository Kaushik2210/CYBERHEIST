"""Full screens: logo, briefing, profile, statistics, achievements, map, results."""
from __future__ import annotations

from typing import Any

from cyberheist.interface.ui import UI, wrap

LOGO = [
    r"  ______   ______  _____ ____  _   _ _____ ___ ____ _____ ",
    r" / ___\ \ / / __ )| ____|  _ \| | | | ____|_ _/ ___|_   _|",
    r"| |    \ V /|  _ \|  _| | |_) | |_| |  _|  | |\___ \ | |  ",
    r"| |___  | | | |_) | |___|  _ <|  _  | |___ | | ___) || |  ",
    r" \____| |_| |____/|_____|_| \_\_| |_|_____|___|____/ |_|  ",
]
SUBTITLE = "THE TERMINAL BREAK-IN"
TAGLINE = "THINK LIKE A HACKER. MOVE LIKE A GHOST. LEAVE NO TRACE."


def logo(ui: UI) -> None:
    """Draw the CYBERHEIST logo (the frame falls back to ASCII automatically)."""
    if ui.plain:
        ui.say(f"CYBERHEIST: {SUBTITLE}")
        ui.say(TAGLINE)
        return
    ui.box("", [ui.paint(line, "primary") for line in LOGO] + ["", ui.paint(SUBTITLE.center(58), "accent")])
    ui.say(TAGLINE.center(UI.WIDTH), "dim")


def briefing(ui: UI, m: Any, difficulty: str) -> None:
    """Mission briefing: story, objectives, difficulty, estimate, rewards, failure conditions."""
    lines = [m.intro, "", m.briefing, "", ui.paint("PRIMARY OBJECTIVES", "accent")]
    lines += [f"  - {o}" for o in m.primary]
    if m.optional:
        lines.append(ui.paint("OPTIONAL OBJECTIVES", "accent"))
        lines += [f"  - {o['text']} (+{o['xp']} XP, +{o['credits']} cr)" for o in m.optional]
    lines += ["", f"Tier: {m.tier}   Difficulty: {difficulty.upper()}   Est. ticks: {m.par_ticks}   "
                  f"Budget: {m.max_ticks}",
              f"Rewards: {m.reward_xp} XP, {m.reward_credits:,} cr",
              ui.paint("FAILURE CONDITIONS", "danger")]
    lines += [f"  - {f}" for f in m.failure]
    ui.box(f"MISSION {m.mid:02d}: {m.title.upper()}" if m.mid else m.title.upper(), lines)


def profile(ui: UI, player: Any, cfg: dict[str, Any], inventory: Any) -> None:
    """Hacker profile card."""
    prog = cfg["progression"]
    nxt = player.xp_to_next(prog["xp_thresholds"])
    gear = [inventory.cfg[i]["name"] for i in inventory.equipped()] or ["none"]
    ui.box(f"OPERATOR {player.alias}", [
        f"Rank: {player.level} {player.title(prog['level_titles'])}",
        f"XP: {player.xp:,}" + (f"  ({nxt:,} to next rank)" if nxt else "  (max rank)"),
        f"Credits: {player.credits:,}   Reputation: {player.reputation}",
        f"Missions completed: {player.missions_completed}/10",
        f"Infiltrations: {player.successes} successful, {player.failures} failed",
        f"Playtime: {player.play_ticks:.0f} ticks, {player.play_seconds / 60:.1f} min wall-clock",
        f"Equipped: {', '.join(gear)}",
        f"Last seed: {player.last_seed}",
    ])


def statistics(ui: UI, stats: Any, day: Any = None) -> None:
    """Statistics dashboard."""
    ui.box("STATISTICS", [f"{label:<32} {value}" for label, value in stats.dashboard_rows(day)])
    rows = stats.challenge_rows()
    if rows:
        ui.table(["CHALLENGE", "TRIED", "CLEARED", "AVG TICKS", "WRONG/TRY", "HINTS/TRY"], rows)
        tip = stats.weak_spot()
        if tip:
            ui.info(tip)
    else:
        ui.info("Challenge stats appear here once you've played a mission, daily or gauntlet run.")
    best = stats.training_rows()
    if best:
        ui.say("TRAINING BESTS (fewest ticks to clear)", "accent")
        ui.table(["CHALLENGE", "EASY", "NORMAL", "HARD"], best)


def achievements(ui: UI, tracker: Any, stats: Any) -> None:
    """Achievement list with progress."""
    rows = [(ui.paint("done", "ok") if s == "UNLOCKED" else ui.paint("-", "muted"), n, p, d)
            for s, n, p, d in tracker.rows(stats)]
    done = sum(1 for r in tracker.rows(stats) if r[0] == "UNLOCKED")
    ui.say(f"ACHIEVEMENTS: {done} of {len(rows)} unlocked", "accent")
    nxt = tracker.next_up(stats)
    if nxt:
        lines: list[str] = []
        for a, cur, tgt in nxt:
            if ui.plain:
                lines.append(f"{a.name}: {cur} of {tgt}. {a.desc}")
            else:
                lines += [f"{a.name:<22}{cur:>4}/{tgt:<4} {ui.bar(cur, tgt, 20)}", f"  {a.desc}"]
        ui.box("NEXT UP", lines, role="info")
    ui.table(["STATUS", "ACHIEVEMENT", "PROGRESS", "HOW"], rows)


def mission_database(ui: UI, missions: list[Any], progress: dict[int, dict[str, Any]]) -> None:
    """Table of missions with status and best results."""
    rows = []
    for m in missions:
        p = progress.get(m.mid, {"status": "locked"})
        best = f"{p['best_ticks']:.0f}" if p.get("best_ticks") is not None else "-"
        title = m.title if p["status"] != "locked" else "??????"
        rows.append((f"{m.mid:02d}", title, m.tier, p["status"].upper(), p.get("clears", 0), best))
    ui.table(["#", "MISSION", "TIER", "STATUS", "CLEARS", "BEST TICKS"], rows)


def network_map(ui: UI, netmap: Any) -> None:
    """ASCII topology: discovered nodes with links, plus a count of what is still unknown."""
    g = ui.theme.glyphs
    lines = []
    for node in sorted(netmap.discovered, key=lambda n: (n != "INTERNET", n)):
        links = sorted(netmap.neighbors(node) & netmap.discovered)
        mark = ui.paint(g["dot"], "warn" if node in netmap.hidden else "ok")
        tag = (" [hidden]" if node in netmap.hidden else " [target]" if node == netmap.target
               else " [locked]" if node in getattr(netmap, "locked", set()) else "")
        if node in netmap.hidden and node in getattr(netmap, "locked", set()):
            tag = " [hid,lck]"
        lines.append(f"{mark} {node:<9}{tag:<9} {g['arrow']} {', '.join(links) or '-'}")
    unknown = len(netmap.nodes - netmap.discovered)
    lines.append(ui.paint(f"{g['hollow']} {unknown} node(s) not yet discovered", "muted"))
    ui.box("NETWORK MAP", lines)


def completion(ui: UI, m: Any, result: Any, rewards: Any) -> None:
    """Mission complete summary with itemised rewards."""
    lines = [m.completion, "", f"Ticks: {result.ticks:.0f} (par {m.par_ticks})   "
                               f"Peak detection: {result.peak:.0f}%   Wrong guesses: {result.wrong}"]
    lines += [f"  {label:<40} +{xp:>4} XP  +{cr:>5,} cr" for label, xp, cr in rewards.lines]
    lines.append(f"  {'TOTAL':<40} +{rewards.xp:>4} XP  +{rewards.credits:>5,} cr")
    ui.box("MISSION COMPLETE", lines, role="ok")


def daily_board(ui: UI, rows: list[dict[str, Any]], today_seed: int, difficulty: str) -> None:
    """Your best daily-challenge scores, newest first."""
    if not rows:
        ui.info(f"No daily runs on {difficulty.upper()} yet. Today's seed: {today_seed}.")
        return
    table = []
    for r in rows:
        day = f"{str(r['seed'])[:4]}-{str(r['seed'])[4:6]}-{str(r['seed'])[6:]}"
        mark = " (today)" if r["seed"] == today_seed else ""
        table.append((day + mark, f"{r['best']:,}", f"{r['ticks']:.0f}", f"{r['peak']:.0f}%", r["plays"]))
    ui.say(f"DAILY BESTS ({difficulty.upper()})", "accent")
    ui.table(["DATE", "BEST", "TICKS", "PEAK", "PLAYS"], table)


def daily_score(ui: UI, breakdown: Any, best: int, new_best: bool, practice: bool = False) -> None:
    """Score card shown after a daily run."""
    lines = [f"  {label:<34} {value:+6d}" for label, value in breakdown.lines]
    verdict = (ui.paint("PRACTICE: not recorded, no payout.", "warn") if practice else
               ui.paint("NEW PERSONAL BEST!", "ok") if new_best else f"Today's best stays at {best:,}.")
    lines += [f"  {'SCORE':<34} {breakdown.total:6d}", "", verdict]
    ui.box("DAILY SCORE", lines, role="ok" if breakdown.total else "danger")


def game_over(ui: UI, m: Any, reason: str) -> None:
    """Mission failed screen."""
    ui.box("CONNECTION TERMINATED", [f"Mission {m.mid:02d}: {m.title}", "", reason, "",
                                     "Progress up to your last mission is safe. Try again from CONTINUE."],
           role="danger")


def stage_debrief(ui: UI, where: str, log: Any, facts: list[str], tips: list[str]) -> None:
    """Short report after a stage: cost, solver comparison, and the most useful tip."""
    outcome = "cleared" if log.cleared else "FAILED"
    head = (f"{outcome}  |  ticks {log.ticks:.0f}  |  detection {log.detection:+.0f}  |  "
            f"wrong {log.wrong}")
    lines = [ui.paint(head, "ok" if log.cleared else "danger")] + facts
    if tips:
        lines.append(ui.paint("TIP: " + tips[0], "warn"))
    ui.box(f"DEBRIEF: {where} {log.label.upper()}"[:60], lines, role="dim")


def run_summary(ui: UI, logs: list[Any], leak: Any, det: dict[str, Any]) -> None:
    """Table of every stage in the run, plus where most detection came from."""
    from cyberheist.systems.debrief import summarize
    ui.rule()
    ui.say("RUN SUMMARY", "accent")
    rows = [(i, log.label[:18], log.kind, "ok" if log.cleared else "FAILED", log.par_cell, log.wrong,
             f"{log.detection:+.0f}", f"{log.ticks:.0f}") for i, log in enumerate(logs, 1)]
    ui.table(["#", "STAGE", "TYPE", "RESULT", "VS PAR", "WRONG", "DET", "TICKS"], rows)
    if leak is not None:
        tips = summarize(leak, det)[1]
        ui.warn(f"Biggest leak: {leak.label} ({leak.detection:+.0f} detection).")
        for line in wrap(tips[0], UI.WIDTH - 4) if tips else []:
            ui.say("    " + line, "dim")


def gauntlet_intro(ui: UI, seed: int, difficulty: str, practice: bool, title: str = "THE GAUNTLET",
                   note: str = "") -> None:
    """Rules shown before a gauntlet run."""
    lines = ["An endless break-in. Each depth is one stage, and detection rises faster",
             "the deeper you go. After every stage, take one of three perks or cash out.", "",
             "Cash out: full payout.  Caught: your score counts, but you get half the payout.", "",
             f"Seed {seed}  |  {difficulty.upper()}"]
    if practice:
        lines.append(ui.paint("PRACTICE: a chosen seed pays nothing, sets no record and uses no gear.", "warn"))
    if note:
        lines.append(note)
    ui.box(title, lines)


def gauntlet_result(ui: UI, r: Any, seed: int, xp: int, practice: bool, new_best: bool,
                    paid: bool = True, weekly: bool = False) -> None:
    """Result card after a gauntlet run."""
    lines = [r.reason, "", f"Depth cleared   {r.depth}", f"Score           {r.score:,}",
             f"Peak detection  {r.peak:.0f}%", f"Ticks           {r.ticks:.0f}", f"Build           {r.build}"]
    if practice:
        lines += ["", ui.paint("PRACTICE run: nothing saved.", "warn")]
    elif not paid:
        lines += ["", "No payout: this week's reward was already claimed.",
                  "Your score still counts for this week's board."]
    else:
        lines.append(f"Payout          +{xp:,} XP, +{r.credits:,} cr" + ("" if r.cashed_out else " (halved)"))
        if new_best:
            lines += ["", ui.paint("NEW PERSONAL BEST!", "ok")]
    if weekly:
        lines += ["", "Everyone on this difficulty gets this run until Sunday. Type 'w' to try again."]
    else:
        lines += ["", f"Seed {seed}: type 'g {seed}' in MISSION DATABASE to practise it or challenge a friend."]
    ui.box("GAUNTLET COMPLETE" if r.cashed_out else "CAUGHT", lines, role="ok" if r.cashed_out else "danger")


def gauntlet_board(ui: UI, rows: list[dict[str, Any]], difficulty: str) -> None:
    """Your best gauntlet runs, highest score first."""
    if not rows:
        ui.info(f"No gauntlet runs on {difficulty.upper()} yet. How deep can you go?")
        return
    ui.say(f"GAUNTLET BESTS ({difficulty.upper()})", "accent")
    ui.table(["#", "SCORE", "DEPTH", "PEAK", "DATE", "SEED", "BUILD"],
             [(i, f"{r['best']:,}", r["depth"], f"{r['peak']:.0f}%", r["played_on"], r["seed"],
               (r.get("build") or "-")[:24]) for i, r in enumerate(rows, 1)])


TIPS = {
    "network": ["Type 'scan' to reveal the map one layer at a time, 'routes' to compare paths,",
                "then 'route N' to commit. Lower risk means less detection. A node marked *",
                "is locked: crack its short firewall first."],
    "firewall": ["Guess the rule order by typing rule numbers, like '1 4 2 6'.",
                 "'exact' = right rule in the right slot; 'partial' = right rule, wrong slot.",
                 "A guess that fits every earlier result costs only half the detection."],
    "cipher": ["Type the decoded message. 'hint' helps but costs ticks.",
               "Lab tools test ideas first: 'shift N' (Caesar), 'apply KEY' (Vigenere), 'unhex'."],
    "password": ["Type a whole passphrase that fits the pattern shown.",
                 "After each guess: + right place, ~ in the password but elsewhere, . not in it."],
    "audit": ["A system log and the rules it must follow. Exactly one line breaks a rule.",
              "Type that line's number. 'hint' names the kind of rule; a wrong line costs detection."],
    "logic": ["Relays go into numbered slots. The clues allow exactly one order.",
              "Type the relays in slot order, slot 1 first. A wrong order says how many are placed right."],
    "circuit": ["Connect each pair of lettered terminals without crossing walls (#) or other routes.",
                "Type a letter and moves from either end, e.g. 'A RRDDL'. 'clear A' undoes a route."],
    "escape": ["The countdown never stops. Answer each round with a number, lane or code.",
               "Codes and lane orders vanish when you press ENTER: memorise them first."],
}


def first_time_tip(ui: UI, kind: str) -> None:
    """How a challenge type works, shown before the player's first stage of that type."""
    lines = TIPS.get(kind)
    if lines:
        ui.box(f"NEW: {kind.upper()}",
               lines + ["", "Type ? at any prompt for help. This tip shows until you clear one."],
               role="warn")


def share_card(ui: UI, text: str, title: str = "SHARE YOUR RUN",
               note: str = "Spoiler-free: it shows how far you got, not how.") -> None:
    """The paste-ready card after a daily or weekly run (or a profile card)."""
    ui.box(title, text.splitlines() + ["", ui.paint(note, "dim")], role="accent")

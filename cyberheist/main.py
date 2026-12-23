"""CYBERHEIST: THE TERMINAL BREAK-IN. Entry point.

Usage: python main.py [--seed N] [--reset-save] [--save-path PATH] [--version]
   or: cyberheist [same flags]   (after installing with pipx or pip)
"""
from __future__ import annotations

import argparse
import json
import shutil
import time
import signal
import sys
from pathlib import Path
from types import FrameType

from cyberheist import __version__
from cyberheist.core.game import Game
from cyberheist.database.database import SaveCorrupted, SaveManager
from cyberheist.interface.theme import enable_ansi
from cyberheist.interface.ui import ConsoleIO

DEFAULT_SAVE = Path.home() / ".cyberheist" / "save.db"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse command-line flags."""
    ap = argparse.ArgumentParser(prog="cyberheist", description="CYBERHEIST: THE TERMINAL BREAK-IN")
    ap.add_argument("--version", action="version", version=f"cyberheist {__version__}")
    ap.add_argument("--seed", type=int, default=None, help="seed for a reproducible run (quote it in bug reports)")
    ap.add_argument("--reset-save", action="store_true",
                    help="move the current save aside (save.reset-<timestamp>.db) and start fresh")
    ap.add_argument("--save-path", type=Path, default=DEFAULT_SAVE, help=f"save file (default {DEFAULT_SAVE})")
    ap.add_argument("--check-missions", nargs="?", const="", metavar="DIR", type=str,
                    help="check mission files (default: the bundled and ~/.cyberheist/missions folders), "
                         "playtest them with the autopilot, and exit")
    ap.add_argument("--new-mission", nargs="?", const="", metavar="DIR", type=str,
                    help="answer a few questions to write a starter mission file "
                         "(default folder: ~/.cyberheist/missions), then check it")
    ap.add_argument("--play-mission", type=Path, metavar="FILE",
                    help="play one mission file on its own, with no rewards or progress")
    ap.add_argument("--replay", metavar="FILE", type=str,
                    help="play back a recorded run: a file, or 'last' for the most recent")
    ap.add_argument("--replay-speed", type=float, default=0.03, metavar="SECONDS",
                    help="typing speed for --replay, seconds per letter (default 0.03; 0 is instant)")
    ap.add_argument("--start", metavar="COMMAND", default="",
                    help="run a MISSION DATABASE command right after boot, e.g. 'g 46', 'd', 'w' or 't'")
    ap.add_argument("--ghost", metavar="FILE",
                    help="race someone's recorded daily run (a .json from their replays folder)")
    ap.add_argument("--screen-reader", action="store_true",
                    help="plain text for screen readers this session (no frames, colour or animation)")
    ap.add_argument("--doctor", action="store_true",
                    help="check Python, the terminal, the save file and mission files, then exit")
    ap.add_argument("--export-save", type=Path, metavar="FILE",
                    help="write your whole profile to a JSON file (to move it to another computer) and exit")
    ap.add_argument("--import-save", type=Path, metavar="FILE",
                    help="replace your save with an exported profile (the old save is kept) and exit")
    return ap.parse_args(argv)


def export_save(save_path: Path, target: Path) -> int:
    """Write the save to ``target`` as JSON."""
    sm = SaveManager(save_path)
    sm.open()
    try:
        data = sm.export_data()
    finally:
        sm.close()
    target.write_text(json.dumps(data, indent=1), encoding="utf-8")
    alias = (data["tables"]["profile"] or [{}])[0].get("alias", "no profile")
    print(f"Exported {alias} to {target}.")
    return 0


def import_save(save_path: Path, source: Path) -> int:
    """Load an export into a new file first, and only swap it in if it is valid."""
    try:
        data = json.loads(source.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        print(f"Import failed: can't read {source} ({exc.__class__.__name__}). Your save is unchanged.")
        return 1
    staging = save_path.with_name(f"{save_path.stem}.importing{save_path.suffix}")
    staging.unlink(missing_ok=True)
    sm = SaveManager(staging)
    sm.open()
    try:
        sm.import_data(data)
        alias = sm.load_profile().alias if sm.load_profile() else "an empty profile"
    except SaveCorrupted as exc:
        sm.close()
        staging.unlink(missing_ok=True)
        print(f"Import failed: {exc}. Your save is unchanged.")
        return 1
    sm.close()
    kept = None
    if save_path.exists():
        stamp = time.strftime("%Y%m%d-%H%M%S")
        kept = save_path.with_name(f"{save_path.stem}.before-import-{stamp}{save_path.suffix}")
        shutil.move(str(save_path), str(kept))
    shutil.move(str(staging), str(save_path))
    print(f"Imported {alias}." + (f" Your previous save is kept as {kept}." if kept else ""))
    return 0


def _on_sigint(signum: int, frame: FrameType | None) -> None:
    """Turn Ctrl+C into KeyboardInterrupt so Game.run saves before exiting.

    Open SQLite transactions roll back on the way out, so the save stays consistent.
    """
    raise KeyboardInterrupt


def main(argv: list[str] | None = None) -> int:
    """Run the game. Returns the process exit code."""
    args = parse_args(argv)
    enable_ansi()
    if args.check_missions is not None:
        from cyberheist.missions.loader import BUNDLED_DIR, USER_DIR, check_report
        dirs = [Path(args.check_missions)] if args.check_missions else [BUNDLED_DIR, USER_DIR]
        lines, ok = check_report(dirs)
        print("\n".join(lines))
        return 0 if ok else 1
    if args.new_mission is not None:
        from cyberheist.missions.loader import BUNDLED_DIR, USER_DIR
        from cyberheist.missions.scaffold import wizard
        folder = Path(args.new_mission) if args.new_mission else USER_DIR
        try:
            wizard(input, folder, [BUNDLED_DIR, USER_DIR] if folder != USER_DIR else [BUNDLED_DIR], say=print)
        except (EOFError, KeyboardInterrupt):
            print("\nCancelled. No file was written.")
            return 1
        return 0
    if args.play_mission:
        signal.signal(signal.SIGINT, _on_sigint)
        try:
            Game(ConsoleIO(), args.save_path, seed=args.seed).playtest_file(args.play_mission)
        except (EOFError, KeyboardInterrupt):
            print("\nPlaytest stopped.")
        return 0
    if args.doctor:
        from cyberheist.systems.recording import doctor
        lines, ok = doctor(args.save_path)
        print("\n".join(lines))
        return 0 if ok else 1
    if args.replay:
        from cyberheist.systems import recording
        folder = args.save_path.parent / "replays"
        path = recording.list_runs(folder)[-1] if args.replay == "last" and recording.list_runs(folder) else (
            None if args.replay == "last" else Path(args.replay))
        if path is None:
            print(f"No recorded runs yet in {folder}. Play a mission, daily or gauntlet run first.")
            return 1
        try:
            recording.replay(path, ConsoleIO(), args.replay_speed)
        except (ValueError, KeyError, TypeError) as exc:
            print(f"{path} can't be replayed: {exc}")
            return 1
        except (EOFError, KeyboardInterrupt):
            print("\nReplay stopped.")
            return 0
        print("\nReplay finished.")
        return 0
    if args.export_save:
        return export_save(args.save_path, args.export_save)
    if args.import_save:
        return import_save(args.save_path, args.import_save)
    if args.reset_save:
        sm = SaveManager(args.save_path)
        backup = sm.reset_file()
        sm.close()
        print(f"Save reset. Old save kept as {backup}." if backup else "Save reset (there was no previous save).")
    signal.signal(signal.SIGINT, _on_sigint)
    game = Game(ConsoleIO(), args.save_path, seed=args.seed, start=args.start, screen_reader=args.screen_reader,
                ghost=args.ghost)
    game.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Windows launcher for note4_unlock.py: find a local adb, then run doctor or unlock."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import List, Optional, Sequence

import note4_unlock

ACTIONS = {"1": "doctor", "2": "unlock"}


class LauncherError(Exception):
    """A problem that stops the launcher."""


def say(message: str = "") -> None:
    print(message, flush=True)


def fail(message: str) -> None:
    print(f"[-] {message}", file=sys.stderr, flush=True)


def explicit_adb(args: Sequence[str]) -> Optional[str]:
    for index, arg in enumerate(args):
        if arg == "--adb" and index + 1 < len(args):
            return args[index + 1]
        if arg.startswith("--adb="):
            return arg.split("=", 1)[1]
    return None


def ensure_adb(args: Sequence[str]) -> str:
    requested = explicit_adb(args)
    found = note4_unlock.find_adb(requested)
    if found:
        say(f"[+] Found adb: {found}")
        return found
    if requested:
        raise LauncherError(
            f"adb was not found at '{requested}'. Check the path and try again. "
            "This launcher does not use the internet."
        )
    raise LauncherError(
        "adb was not found. This launcher works offline and does not download it. "
        "Install Android SDK Platform-Tools and put adb on PATH, or copy the "
        "platform-tools folder next to this launcher. To use another location, "
        "add --adb C:\\path\\to\\adb.exe after doctor or unlock."
    )


def ask_action() -> Optional[List[str]]:
    say("Galaxy Note 4 Samsung account setup bypass")
    say("")
    say("  1. doctor - check the phone and ADB connection")
    say("  2. unlock - bypass the Samsung account setup screen")
    say("  Q. quit")
    say("")
    while True:
        try:
            choice = input("Choose 1 or 2: ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            say("")
            return None
        if choice in ("q", "quit"):
            return None
        if choice in ACTIONS:
            return [ACTIONS[choice]]
        say("Enter 1, 2, or Q.")


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    here = Path(__file__).resolve().parent
    script = here / "note4_unlock.py"
    if not script.is_file():
        fail(f"note4_unlock.py was not found in {here}.")
        return 2

    if args:
        if args[0] not in ("doctor", "unlock"):
            fail("Usage: Note4Unlock.bat [doctor|unlock] [options...]")
            fail("Run 'python note4_unlock.py restore' or 'guide' for other commands.")
            return 2
    else:
        chosen = ask_action()
        if chosen is None:
            return 0
        args = chosen

    try:
        adb_path = ensure_adb(args)
    except LauncherError as exc:
        fail(str(exc))
        return 2
    except KeyboardInterrupt:
        say("")
        fail("Stopped.")
        return 130

    say("")
    env = os.environ.copy()
    env["ADB"] = adb_path
    command = [sys.executable, str(script), *args]
    try:
        return subprocess.call(command, env=env)
    except KeyboardInterrupt:
        say("")
        fail("Stopped.")
        return 130
    except OSError as exc:
        fail(f"Could not start note4_unlock.py: {exc}")
        return 2


if __name__ == "__main__":
    sys.exit(main())

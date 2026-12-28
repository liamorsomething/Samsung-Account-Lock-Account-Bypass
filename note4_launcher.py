#!/usr/bin/env python3
"""Windows launcher for note4_unlock.py: find or download adb, then run doctor or unlock."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath
from typing import List, Optional, Sequence

import note4_unlock

ADB_URL = "https://dl.google.com/android/repository/platform-tools-latest-windows.zip"
ADB_EXE = "adb.exe"
MAX_DOWNLOAD_BYTES = 100 * 1024 * 1024
MAX_UNCOMPRESSED_BYTES = 200 * 1024 * 1024
ACTIONS = {"1": "doctor", "2": "unlock"}


class LauncherError(Exception):
    """A problem that stops the launcher."""


def say(message: str = "") -> None:
    print(message, flush=True)


def fail(message: str) -> None:
    print(f"[-] {message}", file=sys.stderr, flush=True)


def download_file(url: str, destination: Path) -> None:
    request = urllib.request.Request(url, headers={"User-Agent": "note4-unlock-launcher"})
    total = 0
    with urllib.request.urlopen(request, timeout=60) as response:
        with destination.open("wb") as handle:
            while True:
                chunk = response.read(256 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > MAX_DOWNLOAD_BYTES:
                    raise LauncherError(
                        "The Platform-Tools download is larger than expected. Stopped."
                    )
                handle.write(chunk)


def extract_platform_tools(archive: Path, destination: Path) -> Path:
    root = destination.resolve()
    with zipfile.ZipFile(str(archive)) as zf:
        members = zf.infolist()
        total_size = sum(member.file_size for member in members)
        if total_size > MAX_UNCOMPRESSED_BYTES:
            raise LauncherError("The Platform-Tools zip is larger than expected. Stopped.")
        for member in members:
            name = member.filename
            pure = PurePosixPath(name)
            if (
                not pure.parts
                or pure.is_absolute()
                or "\\" in name
                or ":" in name
                or ".." in pure.parts
                or pure.parts[0] != "platform-tools"
            ):
                raise LauncherError(
                    "The downloaded Platform-Tools zip contains an unsafe path: " + name
                )
            target = (destination / Path(*pure.parts)).resolve()
            if root != target and root not in target.parents:
                raise LauncherError(
                    "The downloaded Platform-Tools zip contains an unsafe path: " + name
                )
            if ((member.external_attr >> 16) & 0o170000) == 0o120000:
                raise LauncherError(
                    "The downloaded Platform-Tools zip contains an unexpected symbolic link."
                )
        zf.extractall(str(destination))

    extracted = destination / "platform-tools"
    if not (extracted / ADB_EXE).is_file():
        raise LauncherError(
            "The downloaded Platform-Tools zip did not contain adb.exe. "
            f"Download it by hand from {ADB_URL} and extract the platform-tools folder "
            "next to note4_launcher.py."
        )
    return extracted


def download_adb(here: Path) -> str:
    target = here / "platform-tools"
    say("[*] adb was not found. Downloading Android SDK Platform-Tools from Google...")
    try:
        with tempfile.TemporaryDirectory(prefix="note4-unlock-") as temp_dir:
            temp = Path(temp_dir)
            archive = temp / "platform-tools.zip"
            try:
                download_file(ADB_URL, archive)
            except urllib.error.URLError as exc:
                raise LauncherError(
                    "Could not download adb. Check your internet connection and try again. "
                    f"You can also download {ADB_URL} by hand and extract its platform-tools "
                    "folder next to note4_launcher.py."
                ) from exc
            except OSError as exc:
                raise LauncherError(f"Could not save the downloaded adb file: {exc}") from exc

            extract_dir = temp / "extract"
            extract_dir.mkdir()
            try:
                extracted = extract_platform_tools(archive, extract_dir)
            except (zipfile.BadZipFile, RuntimeError) as exc:
                raise LauncherError(
                    "The downloaded Platform-Tools file is not a valid zip file. "
                    "Try again later."
                ) from exc
            except OSError as exc:
                raise LauncherError(
                    f"Could not unpack the downloaded Platform-Tools zip: {exc}"
                ) from exc

            try:
                if target.is_symlink() or target.is_file():
                    target.unlink()
                elif target.is_dir():
                    shutil.rmtree(str(target))
                shutil.move(str(extracted), str(target))
            except OSError as exc:
                raise LauncherError(
                    f"Could not save adb in {target}: {exc}. Make sure this folder is writable "
                    "and close any program that uses adb, then try again."
                ) from exc
    except OSError as exc:
        raise LauncherError(f"Could not use a temporary folder for the download: {exc}") from exc

    installed = target / ADB_EXE
    if not installed.is_file():
        raise LauncherError(f"adb.exe was not found in {target} after extraction.")
    say(f"[+] adb is ready: {installed}")
    return str(installed)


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
            "No download was attempted."
        )
    return download_adb(Path(__file__).resolve().parent)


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

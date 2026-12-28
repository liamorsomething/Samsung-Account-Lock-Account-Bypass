#!/usr/bin/env python3
"""Windows launcher for note4_unlock.py: find or download adb, run doctor/unlock, or uninstall."""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath
from typing import List, Optional, Sequence

try:
    import note4_unlock
except ImportError:  # Uninstall must still work if another program file is missing.
    note4_unlock = None  # type: ignore[assignment]

ADB_URL = "https://dl.google.com/android/repository/platform-tools-latest-windows.zip"
ADB_EXE = "adb.exe"
MAX_DOWNLOAD_BYTES = 100 * 1024 * 1024
MAX_UNCOMPRESSED_BYTES = 200 * 1024 * 1024
ACTIONS = {"1": "doctor", "2": "unlock"}
PROGRAM_FILES = ("note4_unlock.py", "note4_launcher.py", "Note4Unlock.bat", "README.md")
UNINSTALLER_NAME = "Uninstall.bat"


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
    if note4_unlock is None:
        raise LauncherError(
            "note4_unlock.py was not found next to note4_launcher.py. "
            "Run Uninstall.bat to remove the remaining files."
        )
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
    say("  To remove this program and local adb, run Uninstall.bat.")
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


def stop_local_adb(tools: Path) -> None:
    for name in ("adb.exe", "adb"):
        adb = tools / name
        if not adb.is_file():
            continue
        say("[*] Stopping local adb server...")
        try:
            subprocess.run(
                [str(adb), "kill-server"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=10,
            )
        except (OSError, subprocess.TimeoutExpired):
            pass
        time.sleep(0.5)
        return


def remove_path(path: Path) -> None:
    last_error: Optional[OSError] = None
    for attempt in range(4):
        try:
            if path.is_symlink():
                try:
                    path.unlink()
                except OSError:
                    path.rmdir()
            elif path.is_dir():
                shutil.rmtree(str(path))
            elif path.exists():
                path.unlink()
            return
        except OSError as exc:
            last_error = exc
            if attempt < 3:
                time.sleep(0.5)
    if last_error is not None:
        raise last_error


def remove_file(path: Path) -> None:
    if path.is_symlink() or path.is_file():
        path.unlink()
    elif path.exists():
        raise OSError("expected a file, found a folder")


def run_uninstall(here: Path, yes: bool, keep_uninstaller: bool) -> int:
    tools = here / "platform-tools"
    files = [here / name for name in PROGRAM_FILES]
    if not keep_uninstaller:
        files.append(here / UNINSTALLER_NAME)

    say("This will remove:")
    for path in files:
        say(f"  - {path.name}")
    if tools.exists() or tools.is_symlink():
        say("  - platform-tools/ (local adb)")
    else:
        say("  - platform-tools/ (not found)")
    say("It does not remove adb installed elsewhere, such as on PATH or in your Android SDK.")

    if not yes:
        try:
            answer = input("Type YES to remove these files: ").strip().upper()
        except (EOFError, KeyboardInterrupt):
            say("")
            say("Cancelled.")
            return 0
        if answer != "YES":
            say("Cancelled.")
            return 0

    if tools.exists() or tools.is_symlink():
        if tools.is_dir() and not tools.is_symlink():
            stop_local_adb(tools)
        try:
            remove_path(tools)
        except OSError as exc:
            fail(
                f"Could not remove {tools}: {exc}. "
                "Close any program that uses adb and run the uninstaller again."
            )
            return 1
        say("[+] Removed platform-tools (local adb).")

    errors: List[str] = []
    cache = here / "__pycache__"
    if cache.is_dir() and not cache.is_symlink():
        for pattern in ("note4_launcher.*.pyc", "note4_unlock.*.pyc"):
            for path in cache.glob(pattern):
                try:
                    path.unlink()
                except OSError as exc:
                    errors.append(f"{path.name}: {exc}")
        try:
            cache.rmdir()
            say("[+] Removed __pycache__.")
        except OSError:
            pass

    for path in files:
        if not (path.exists() or path.is_symlink()):
            continue
        try:
            remove_file(path)
        except OSError as exc:
            errors.append(f"{path.name}: {exc}")
            continue
        say(f"[+] Removed {path.name}")

    if errors:
        fail("Some files could not be removed:")
        for message in errors:
            say(f"  - {message}")
        return 1

    try:
        here.rmdir()
        say(f"[+] Removed folder {here}")
    except OSError:
        pass
    say("Uninstall complete.")
    return 0


def uninstall_main(argv: Sequence[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="note4_launcher.py uninstall",
        description="Remove this program and its local platform-tools folder.",
    )
    parser.add_argument("-y", "--yes", action="store_true", help="Do not ask for confirmation.")
    parser.add_argument("--keep-uninstaller", action="store_true", help=argparse.SUPPRESS)
    opts = parser.parse_args(list(argv))
    return run_uninstall(Path(__file__).resolve().parent, opts.yes, opts.keep_uninstaller)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    here = Path(__file__).resolve().parent
    if args and args[0] == "uninstall":
        return uninstall_main(args[1:])

    script = here / "note4_unlock.py"
    if not script.is_file():
        fail(f"note4_unlock.py was not found in {here}.")
        return 2

    if args:
        if args[0] not in ("doctor", "unlock"):
            fail("Usage: Note4Unlock.bat [doctor|unlock] [options...]")
            fail("Run 'python note4_unlock.py restore' or 'guide' for other commands.")
            fail("Run Uninstall.bat to remove the program and local adb.")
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

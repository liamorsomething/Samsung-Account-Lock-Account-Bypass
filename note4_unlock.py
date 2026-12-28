#!/usr/bin/env python3
"""Bypass the Samsung account setup screen on an owned Galaxy Note 4 via ADB."""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional, Sequence, Set, Tuple

SAMSUNG_ACCOUNT = "com.osp.app.signin"
SETUP_WIZARD_PACKAGES = (
    "com.sec.android.app.SecSetupWizard",
    "com.sec.android.app.setupwizard",
)

ERROR_MARKERS = (
    "error:",
    "exception",
    "securityexception",
    "permission denial",
    "failure",
    "failed",
    "does not exist",
    "not found",
    "unknown command",
    "unknown option",
    "usage:",
)


class ToolError(Exception):
    """A problem that stops the current command."""


@dataclass
class DeviceInfo:
    serial: str
    model: str
    brand: str
    manufacturer: str
    release: str
    sdk: Optional[int]
    build: str

    @property
    def is_note4(self) -> bool:
        return "SM-N910" in self.model.upper()


@dataclass
class PackageState:
    enabled_values: List[int] = field(default_factory=list)
    blocked: bool = False
    hidden: bool = False
    disabled_listed: bool = False
    details_ok: bool = False

    @property
    def disabled(self) -> bool:
        return self.disabled_listed or any(v in (2, 3, 4) for v in self.enabled_values)

    @property
    def inactive(self) -> bool:
        return self.blocked or self.hidden or self.disabled

    @property
    def label(self) -> str:
        if self.blocked:
            return "blocked"
        if self.hidden:
            return "hidden"
        if self.disabled:
            return "disabled"
        if self.details_ok:
            return "enabled"
        return "unknown"


def say(message: str = "") -> None:
    print(message, flush=True)


def step(message: str) -> None:
    print(f"[*] {message}", flush=True)


def ok(message: str) -> None:
    print(f"[+] {message}", flush=True)


def warn(message: str) -> None:
    print(f"[!] {message}", flush=True)


def fail(message: str) -> None:
    print(f"[-] {message}", file=sys.stderr, flush=True)


def normalise(text: str) -> str:
    return (text or "").replace("\r\n", "\n").replace("\r", "\n")


def first_lines(text: str, limit: int = 3) -> str:
    lines = [line.strip() for line in normalise(text).splitlines() if line.strip()]
    return " | ".join(lines[:limit])


def command_failed(cp: subprocess.CompletedProcess) -> bool:
    if cp.returncode != 0:
        return True
    text = f"{cp.stdout}\n{cp.stderr}".lower()
    return any(marker in text for marker in ERROR_MARKERS)


def concise(cp: subprocess.CompletedProcess) -> str:
    text = first_lines(cp.stdout) or first_lines(cp.stderr)
    if text:
        return text
    return f"exit code {cp.returncode}"


def find_adb(explicit: Optional[str] = None) -> Optional[str]:
    if explicit:
        path = Path(explicit).expanduser()
        if path.is_file():
            return str(path)
        return shutil.which(explicit)

    env_adb = os.environ.get("ADB")
    if env_adb:
        path = Path(env_adb).expanduser()
        if path.is_file():
            return str(path)

    found = shutil.which("adb")
    if found:
        return found

    exe = "adb.exe" if os.name == "nt" else "adb"
    here = Path(__file__).resolve().parent
    candidates = [
        here / "platform-tools" / exe,
        here / exe,
    ]
    for variable in ("ANDROID_HOME", "ANDROID_SDK_ROOT"):
        root = os.environ.get(variable)
        if root:
            candidates.append(Path(root).expanduser() / "platform-tools" / exe)

    home = Path.home()
    candidates.extend(
        [
            home / "Android" / "Sdk" / "platform-tools" / exe,
            home / "Library" / "Android" / "sdk" / "platform-tools" / exe,
        ]
    )
    if os.name == "nt":
        local = os.environ.get("LOCALAPPDATA")
        if local:
            candidates.append(Path(local) / "Android" / "Sdk" / "platform-tools" / exe)

    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    return None


class Adb:
    def __init__(self, binary: str, serial: Optional[str] = None) -> None:
        self.binary = binary
        self.serial = serial

    def run(self, *args: str, timeout: int = 25) -> subprocess.CompletedProcess:
        command = [self.binary]
        if self.serial:
            command.extend(["-s", self.serial])
        command.extend(args)
        try:
            cp = subprocess.run(
                command,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
            )
        except FileNotFoundError as exc:
            raise ToolError(f"adb was not found: {self.binary}") from exc
        except subprocess.TimeoutExpired:
            return subprocess.CompletedProcess(
                command, 124, "", f"adb timed out after {timeout} seconds"
            )
        return subprocess.CompletedProcess(
            command, cp.returncode, normalise(cp.stdout), normalise(cp.stderr)
        )

    def shell(self, *args: str, timeout: int = 25) -> subprocess.CompletedProcess:
        return self.run("shell", *args, timeout=timeout)


def list_devices(binary: str) -> List[Tuple[str, str]]:
    cp = Adb(binary).run("devices")
    if cp.returncode != 0:
        raise ToolError(f"adb devices failed: {concise(cp)}")
    devices: List[Tuple[str, str]] = []
    in_list = False
    for line in cp.stdout.splitlines():
        stripped = line.strip()
        if stripped.startswith("List of devices attached"):
            in_list = True
            continue
        if not in_list or not stripped:
            continue
        parts = stripped.split()
        if len(parts) >= 2:
            devices.append((parts[0], parts[1]))
    return devices


def connect_device(adb_path: Optional[str], serial: Optional[str]) -> Tuple[Adb, str]:
    binary = find_adb(adb_path)
    if not binary:
        raise ToolError(
            "adb was not found. Install Android SDK Platform-Tools, put adb on PATH, "
            "place platform-tools next to this script, or pass --adb /path/to/adb."
        )

    devices = list_devices(binary)
    chosen: Optional[Tuple[str, str]] = None
    if serial:
        for item in devices:
            if item[0] == serial:
                chosen = item
                break
        if not chosen:
            found = ", ".join(f"{s} ({state})" for s, state in devices) or "none"
            raise ToolError(f"ADB device {serial} was not found. Connected devices: {found}.")
        if chosen[1] != "device":
            raise ToolError(
                f"ADB device {chosen[0]} is in state '{chosen[1]}'. "
                "Accept the USB debugging prompt on the phone, then reconnect it."
            )
    else:
        ready = [item for item in devices if item[1] == "device"]
        if len(ready) > 1:
            serials = ", ".join(item[0] for item in ready)
            raise ToolError(
                f"More than one authorized ADB device is connected ({serials}). "
                "Pick one with --serial SERIAL."
            )
        if not ready:
            if not devices:
                raise ToolError(
                    "No ADB device found. Connect the Note 4 with a data-capable USB cable. "
                    "USB debugging must be on and this computer must be authorized on the phone. "
                    "Run 'guide' for help getting ADB access."
                )
            states = ", ".join(f"{s} ({state})" for s, state in devices)
            raise ToolError(
                f"No authorized ADB device found. Connected devices: {states}. "
                "Accept the USB debugging prompt on the phone, or re-enable USB debugging, "
                "then try again. Run 'guide' for help."
            )
        chosen = ready[0]

    return Adb(binary, chosen[0]), chosen[0]


def getprop(adb: Adb, key: str) -> str:
    cp = adb.shell("getprop", key)
    if cp.returncode != 0:
        return ""
    for line in cp.stdout.splitlines():
        cleaned = line.strip()
        if cleaned:
            return cleaned
    return ""


def read_device_info(adb: Adb, serial: str) -> DeviceInfo:
    sdk_text = getprop(adb, "ro.build.version.sdk")
    try:
        sdk: Optional[int] = int(sdk_text)
    except ValueError:
        sdk = None
    return DeviceInfo(
        serial=serial,
        model=getprop(adb, "ro.product.model") or "unknown",
        brand=getprop(adb, "ro.product.brand") or "unknown",
        manufacturer=getprop(adb, "ro.product.manufacturer") or "unknown",
        release=getprop(adb, "ro.build.version.release") or "unknown",
        sdk=sdk,
        build=getprop(adb, "ro.build.display.id") or "unknown",
    )


def query_packages(adb: Adb, *extra: str) -> Tuple[Set[str], subprocess.CompletedProcess]:
    cp = adb.shell("pm", "list", "packages", *extra)
    packages: Set[str] = set()
    for line in cp.stdout.splitlines():
        cleaned = line.strip()
        if cleaned.startswith("package:"):
            packages.add(cleaned.split(":", 1)[1].strip())
    return packages, cp


def installed_packages(adb: Adb) -> Set[str]:
    packages, cp = query_packages(adb)
    if not packages:
        raise ToolError(f"Could not list packages on the phone: {concise(cp)}")
    return packages


def read_package_state(adb: Adb, package: str) -> PackageState:
    cp = adb.shell("dumpsys", "package", package)
    text = cp.stdout
    enabled_values = [int(value) for value in re.findall(r"\benabled=(\d+)", text)]
    blocked = bool(re.search(r"\bblocked=true\b", text))
    hidden = bool(re.search(r"\bhidden=true\b", text))
    details_ok = not command_failed(cp) and bool(
        enabled_values
        or blocked
        or hidden
        or re.search(r"Package \[" + re.escape(package) + r"\]", text)
    )
    return PackageState(
        enabled_values=enabled_values, blocked=blocked, hidden=hidden, details_ok=details_ok
    )


def account_state(adb: Adb) -> PackageState:
    state = read_package_state(adb, SAMSUNG_ACCOUNT)
    if state.inactive:
        return state
    disabled_packages, cp = query_packages(adb, "-d")
    if not command_failed(cp) and SAMSUNG_ACCOUNT in disabled_packages:
        state.disabled_listed = True
    return state


def get_setting(adb: Adb, namespace: str, key: str) -> str:
    cp = adb.shell("settings", "get", namespace, key)
    if cp.returncode != 0:
        return ""
    lines = [line.strip() for line in cp.stdout.splitlines() if line.strip()]
    return lines[-1] if lines else ""


def block_account(adb: Adb, sdk: Optional[int]) -> Tuple[Optional[str], List[Tuple[str, str]]]:
    if sdk is not None and sdk <= 19:
        attempts: Sequence[Tuple[str, Tuple[str, ...]]] = (
            ("pm block", ("pm", "block", SAMSUNG_ACCOUNT)),
            ("pm disable-user --user 0", ("pm", "disable-user", "--user", "0", SAMSUNG_ACCOUNT)),
            ("pm disable", ("pm", "disable", SAMSUNG_ACCOUNT)),
        )
    else:
        # Android 5 allows pm hide from an adb shell without root. Android 6 usually
        # rejects all of these without root or a privileged package disabler.
        attempts = (
            ("pm hide", ("pm", "hide", SAMSUNG_ACCOUNT)),
            ("pm disable-user --user 0", ("pm", "disable-user", "--user", "0", SAMSUNG_ACCOUNT)),
            ("pm block", ("pm", "block", SAMSUNG_ACCOUNT)),
            ("pm disable", ("pm", "disable", SAMSUNG_ACCOUNT)),
        )

    failures: List[Tuple[str, str]] = []
    for label, command in attempts:
        cp = adb.shell(*command)
        adb.shell("am", "force-stop", SAMSUNG_ACCOUNT)
        if account_state(adb).inactive:
            return label, failures
        failures.append((label, concise(cp)))
    return None, failures


def setup_exit_candidates(adb: Adb, installed: Set[str]) -> List[str]:
    candidates: List[str] = []

    def add(component: str) -> None:
        if component not in candidates:
            candidates.append(component)

    component_re = re.compile(
        r"\b([A-Za-z][\w]*(?:\.[A-Za-z][\w]*)+)/([A-Za-z.][\w.$]*SetupExitActivity)\b"
    )
    class_re = re.compile(r"\b([A-Za-z][\w]*(?:\.[A-Za-z][\w]*)+SetupExitActivity)\b")

    for package in SETUP_WIZARD_PACKAGES:
        if package not in installed:
            continue
        add(f"{package}/.setupwizards.SetupExitActivity")
        add(f"{package}/{package}.setupwizards.SetupExitActivity")

        cp = adb.shell("dumpsys", "package", package)
        output = cp.stdout
        for match in component_re.finditer(output):
            add(f"{match.group(1)}/{match.group(2)}")
        for match in class_re.finditer(output):
            full_class = match.group(1)
            if full_class.startswith(package + "."):
                add(f"{package}/.{full_class[len(package) + 1:]}")
    return candidates


def launch_setup_exit(adb: Adb, installed: Set[str]) -> Tuple[Optional[str], str]:
    candidates = setup_exit_candidates(adb, installed)
    if not candidates:
        return None, "no supported Samsung setup wizard package was found"
    errors: List[str] = []
    for component in candidates:
        cp = adb.shell("am", "start", "-n", component)
        if not command_failed(cp):
            return component, ""
        errors.append(f"{component}: {concise(cp)}")
    return None, "; ".join(errors[:3])


def current_focus(adb: Adb) -> str:
    for args in (("dumpsys", "window", "windows"), ("dumpsys", "activity", "activities")):
        cp = adb.shell(*args)
        for line in cp.stdout.splitlines():
            stripped = line.strip()
            if any(
                key in stripped
                for key in ("mCurrentFocus=", "mFocusedApp=", "mResumedActivity:", "mFocusedActivity:")
            ):
                return stripped
    return ""


def print_device(info: DeviceInfo) -> None:
    say("Device")
    say(f"  Serial:      {info.serial}")
    say(f"  Model:       {info.model}")
    say(f"  Brand:       {info.brand} ({info.manufacturer})")
    sdk = f"SDK {info.sdk}" if info.sdk is not None else "SDK unknown"
    say(f"  Android:     {info.release} ({sdk})")
    say(f"  Build:       {info.build}")


def cmd_doctor(args: argparse.Namespace) -> int:
    adb, serial = connect_device(getattr(args, "adb", None), getattr(args, "serial", None))
    info = read_device_info(adb, serial)
    print_device(info)
    if info.is_note4:
        ok("Model looks like a Galaxy Note 4 (SM-N910*).")
    else:
        warn("This does not look like a Galaxy Note 4 (SM-N910*). Do not run 'unlock' unless you are sure.")

    installed = installed_packages(adb)
    say("")
    say("Samsung account")
    if SAMSUNG_ACCOUNT in installed:
        state = account_state(adb)
        say(f"  Package:     {SAMSUNG_ACCOUNT} (installed)")
        say(f"  State:       {state.label}")
    else:
        warn(f"{SAMSUNG_ACCOUNT} is not installed on this phone.")

    say("")
    say("Samsung setup wizard")
    found_wizard = False
    for package in SETUP_WIZARD_PACKAGES:
        if package in installed:
            found_wizard = True
            say(f"  Package:     {package} (installed)")
    if not found_wizard:
        warn("No supported Samsung setup wizard package was found.")

    say("")
    say("Setup flags")
    say(f"  device_provisioned: {get_setting(adb, 'global', 'device_provisioned') or 'unset'}")
    say(f"  user_setup_complete: {get_setting(adb, 'secure', 'user_setup_complete') or 'unset'}")

    say("")
    if info.sdk is not None and info.sdk > 19:
        warn("Android 5/6 is not the tested path. If the bypass does not work, use KitKat 4.4.4 (see 'guide').")
    say("Next: run 'unlock' to block the Samsung account package and exit setup.")
    return 0


def cmd_unlock(args: argparse.Namespace) -> int:
    adb, serial = connect_device(getattr(args, "adb", None), getattr(args, "serial", None))
    info = read_device_info(adb, serial)
    print_device(info)
    if not info.is_note4 and not args.force:
        fail(
            f"{info.model} is not a Galaxy Note 4 (SM-N910*). "
            "Use --force only if you are sure these packages match your phone."
        )
        return 2
    if info.sdk is not None and info.sdk > 19:
        warn("This ADB route is documented on KitKat 4.4.4. On Android 5/6 it is best-effort.")
        warn("If the phone stays locked, use exact KitKat 4.4.4 firmware and repeat (see 'guide').")

    installed = installed_packages(adb)
    if SAMSUNG_ACCOUNT not in installed:
        fail(f"{SAMSUNG_ACCOUNT} was not found on the phone. This firmware is not supported by this tool.")
        return 1

    say("")
    step("Clearing Samsung account app data")
    adb.shell("am", "force-stop", SAMSUNG_ACCOUNT)
    cp = adb.shell("pm", "clear", SAMSUNG_ACCOUNT)
    if command_failed(cp):
        warn(f"Could not clear app data: {concise(cp)}. Continuing.")
    else:
        ok("Cleared Samsung account app data.")

    step("Blocking the Samsung account package")
    state = account_state(adb)
    if state.inactive:
        ok(f"Samsung account package is already {state.label}.")
    else:
        method, failures = block_account(adb, info.sdk)
        if method:
            ok(f"Samsung account package blocked with '{method}'.")
        else:
            warn("Could not block or disable the Samsung account package.")
            for label, message in failures:
                say(f"      {label}: {message}")
            warn("Trying the setup-exit steps anyway.")

    step("Marking setup as complete")
    for namespace, key in (("global", "device_provisioned"), ("secure", "user_setup_complete")):
        cp = adb.shell("settings", "put", namespace, key, "1")
        value = get_setting(adb, namespace, key)
        if not command_failed(cp) and value == "1":
            ok(f"{key} = 1")
        else:
            warn(f"Could not set {key} (now '{value or 'unset'}'): {concise(cp)}")

    step("Trying to exit the Samsung setup wizard")
    component, error = launch_setup_exit(adb, installed)
    if component:
        ok(f"Started setup exit activity: {component}")
    else:
        warn(f"Could not start SetupExitActivity ({error}).")

    step("Opening the home screen")
    time.sleep(0.5)
    cp = adb.shell(
        "am", "start", "-a", "android.intent.action.MAIN", "-c", "android.intent.category.HOME"
    )
    if command_failed(cp):
        warn(f"HOME intent failed: {concise(cp)}")
    else:
        ok("Sent HOME intent.")

    time.sleep(1.0)
    focus = current_focus(adb)
    if focus:
        say("")
        say(f"Current screen: {focus}")

    say("")
    final_state = account_state(adb)
    if not final_state.inactive:
        fail(
            f"Samsung account package is still {final_state.label}. "
            "The bypass did not complete. Read the output above and check access again."
        )
        return 1

    ok(f"Samsung account package is {final_state.label}.")
    lower_focus = focus.lower()
    if any(word in lower_focus for word in ("setupwizard", "signin", "samsungaccount")):
        warn("The setup screen still looks active. Reboot the phone and finish setup.")
        say("  The Samsung account step should be skipped. Do not re-enable the account app yet.")
    elif "launcher" in lower_focus:
        ok("The home screen is in front. Finish any remaining setup steps.")
    else:
        say("Check the phone screen. If the account screen is still shown, reboot and finish setup.")
        say("The Samsung account step should be skipped.")

    say("")
    say("Next steps")
    say("  1. Finish setup and confirm you can reach the home screen.")
    say("  2. Run 'restore' to re-enable the Samsung account app, if you want it.")
    say("  Note: Reactivation Lock stays ON in download mode. A factory reset brings the prompt back.")
    return 0


def cmd_restore(args: argparse.Namespace) -> int:
    adb, serial = connect_device(getattr(args, "adb", None), getattr(args, "serial", None))
    info = read_device_info(adb, serial)
    print_device(info)
    installed = installed_packages(adb)
    if SAMSUNG_ACCOUNT not in installed:
        fail(f"{SAMSUNG_ACCOUNT} was not found on the phone.")
        return 1
    if info.sdk is not None and info.sdk > 19:
        warn("Restore is only documented on the KitKat 4.4.4 path.")

    say("")
    step("Re-enabling the Samsung account package")
    attempts = (
        ("pm unblock", ("pm", "unblock", SAMSUNG_ACCOUNT)),
        ("pm enable", ("pm", "enable", SAMSUNG_ACCOUNT)),
        ("pm unhide", ("pm", "unhide", SAMSUNG_ACCOUNT)),
    )
    failures: List[Tuple[str, str]] = []
    for label, command in attempts:
        cp = adb.shell(*command)
        if not command_failed(cp):
            ok(f"{label}: {concise(cp)}")
        else:
            message = concise(cp)
            if "unknown" in message.lower() or "usage" in message.lower():
                say(f"      {label}: not supported on this Android version (skipped).")
            else:
                failures.append((label, message))

    adb.shell("am", "force-stop", SAMSUNG_ACCOUNT)
    final_state = account_state(adb)
    if final_state.inactive:
        fail(f"Samsung account package is still {final_state.label}.")
        for label, message in failures:
            say(f"      {label}: {message}")
        return 1

    say("")
    ok("Samsung account app is enabled again.")
    say("Restart the phone if the Samsung account option is not visible yet.")
    say("Do not factory reset before you turn off Reactivation Lock in Settings > Security.")
    return 0


def cmd_guide(_args: argparse.Namespace) -> int:
    say("Getting ADB access on a locked Galaxy Note 4")
    say("")
    say("The tool needs USB debugging and an authorized computer. The setup screen does not offer")
    say("these. On Note 4 models that allow it, the documented route is KitKat 4.4.4:")
    say("")
    say("1. Use your exact model and region's stock KitKat 4.4.4 firmware with Odin.")
    say("   Wrong firmware can brick the phone, and this erases data. Back up first if you can.")
    say("   Some carrier models block downgrading. If flashing fails, stop and use Samsung service.")
    say("")
    say("2. On the Samsung account setup screen, type text into a field, select the text,")
    say("   and tap Dictionary. Press Back, then choose Internet Search at the bottom.")
    say("   Clear the search terms, search for Settings, and open the Settings app.")
    say("   If Internet Search is missing: connect Wi-Fi, reboot, let Google app update, retry.")
    say("")
    say("3. In Settings, open About device and tap Build number seven times.")
    say("   Open Developer options and turn on USB debugging.")
    say("")
    say("4. Connect the phone to the computer with a data-capable USB cable.")
    say("   Accept the Allow USB debugging prompt on the phone.")
    say("   If the prompt does not appear: return to the Settings main page and switch between")
    say("   Easy and Standard launcher modes a few times, then reconnect.")
    say("")
    say("5. On the computer, run:")
    say("       python note4_unlock.py doctor")
    say("       python note4_unlock.py unlock")
    say("")
    say("After setup, run 'python note4_unlock.py restore' to re-enable the Samsung account app.")
    say("This bypass does not turn off the bootloader Reactivation Lock. A factory reset brings")
    say("the prompt back. A Samsung service center can check ownership and reset the phone.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        "--adb",
        default=argparse.SUPPRESS,
        help="Path to the adb executable (default: find it on PATH or in the Android SDK).",
    )
    common.add_argument(
        "--serial",
        default=argparse.SUPPRESS,
        help="ADB serial number, needed when more than one device is connected.",
    )

    parser = argparse.ArgumentParser(
        prog="note4_unlock.py",
        description="Bypass the Samsung account setup screen on an owned Galaxy Note 4 using ADB.",
        parents=[common],
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    doctor = subparsers.add_parser(
        "doctor", parents=[common], help="Show the connected phone, account package, and setup flags."
    )
    doctor.set_defaults(func=cmd_doctor)

    unlock = subparsers.add_parser(
        "unlock", parents=[common], help="Block the Samsung account package and exit setup."
    )
    unlock.add_argument(
        "--force",
        action="store_true",
        help="Try even when the model is not a Galaxy Note 4 (SM-N910*).",
    )
    unlock.set_defaults(func=cmd_unlock)

    restore = subparsers.add_parser(
        "restore", parents=[common], help="Re-enable the Samsung account app after setup."
    )
    restore.set_defaults(func=cmd_restore)

    guide = subparsers.add_parser(
        "guide", parents=[common], help="Show how to get ADB access on the locked setup screen."
    )
    guide.set_defaults(func=cmd_guide)

    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except ToolError as exc:
        fail(str(exc))
        return 2
    except KeyboardInterrupt:
        say("")
        fail("Stopped.")
        return 130


if __name__ == "__main__":
    sys.exit(main())

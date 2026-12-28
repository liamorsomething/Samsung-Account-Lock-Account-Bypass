# Samsung Galaxy Note 4 account lock bypass

A small Python command-line tool for an **owned** Galaxy Note 4 stuck at the Samsung account screen after a factory reset, when the correct login returns "Processing failed".

It uses Android Debug Bridge (ADB) to block the Samsung account package, mark setup as complete, and exit the Samsung setup wizard. It works offline when `adb` is already on your PC. The Windows launcher downloads `adb` only if it cannot find it. Use it only on your own phone.

> This bypasses the setup screen. It does **not** recover the Samsung account or turn off the bootloader Reactivation Lock. A factory reset brings the prompt back.

## Download and quick start

1. Open the [Releases page](https://github.com/liamorsomething/Samsung-Account-Lock-Account-Bypass/releases/latest).
2. Download `Source code (zip)` from **Assets**, then extract it.
3. Install Python 3.8 or newer from [python.org](https://www.python.org/downloads/). On Windows, turn on **Add python.exe to PATH** during setup.
4. Read [Getting ADB access](#getting-adb-access) first. USB debugging must be on, and this computer must be authorized on the phone.
5. Double-click `Note4Unlock.bat`. Choose `doctor` to check the phone. Then choose `unlock`.

On Windows, the launcher needs no separate ADB install. If it cannot find `adb` on your PC, it downloads the official Android SDK Platform-Tools from Google into the `platform-tools` folder. It needs internet for that one download.

Full steps and limits are in [What is needed](#what-is-needed), [Windows launcher](#windows-launcher), and [Use](#use). To remove the tool and its local adb later, use `Uninstall.bat`.

## What is needed

- A Galaxy Note 4 (`SM-N910*`).
- **Android 4.4.4 KitKat is the documented path.** On Android 5 the script tries `pm hide`, and on 6.0.1 it is best-effort only. The documented Note 4 route starts on KitKat.
- USB debugging turned on, and this computer authorized on the phone. The setup screen does not offer this. See [Getting ADB access](#getting-adb-access).
- Python 3.8 or newer.
- ADB from [Android SDK Platform-Tools](https://developer.android.com/tools/releases/platform-tools). Put `adb` on `PATH`, place `platform-tools/` next to the tool, or pass `--adb /path/to/adb`. On Windows, `Note4Unlock.bat` finds `adb` in these places. If none is found and no `--adb` path is given, it downloads Android SDK Platform-Tools from Google into `platform-tools/` next to the tool. Existing local `adb` installs are used and never replaced.

## Windows launcher

Double-click `Note4Unlock.bat` and choose:

1. `doctor` to check the phone, ADB connection, and Samsung account package.
2. `unlock` to block the Samsung account package and exit setup.

You can also run it from Command Prompt:

```bat
Note4Unlock.bat doctor
Note4Unlock.bat unlock
Note4Unlock.bat unlock --serial SERIAL
```

The launcher looks for `adb` on `PATH`, in `platform-tools/` next to the tool, and in the Android SDK folders. If it finds `adb`, it uses it and makes no network request. If `adb` is missing, it downloads Android SDK Platform-Tools from Google into `platform-tools/` next to the tool, then uses it.

To skip the download, install Platform-Tools yourself, copy `platform-tools/` next to the tool, or point to another copy:

```bat
Note4Unlock.bat doctor --adb C:\path\to\adb.exe
```

If you pass `--adb` and that path is wrong, the launcher stops and does not download anything.

## Use

On Windows, the simplest way is the launcher above. To run the Python script directly:

```sh
python note4_unlock.py doctor
python note4_unlock.py unlock
# after you can reach the home screen:
python note4_unlock.py restore
```

Extra options:

```sh
python note4_unlock.py guide                     # manual steps to get ADB access
python note4_unlock.py --adb /path/to/adb doctor
python note4_unlock.py unlock --serial SERIAL    # when more than one phone is connected
```

`unlock` stops if the connected model is not `SM-N910*`. Use `--force` only if you are sure the package names match your phone.

## What `unlock` changes

1. Clears the data of the Samsung account app (`com.osp.app.signin`). You will need to sign in again later.
2. Blocks, hides, or disables that package with ADB (`pm block` on KitKat, `pm hide` on Android 5, `pm disable-user` as a fallback). This stops the account screen from running.
3. Sets `device_provisioned` and `user_setup_complete` to `1`.
4. Starts Samsung's `SetupExitActivity` (found on the phone) and sends the HOME intent.

If the phone stays on the account screen, reboot it and finish setup. The Samsung account step should be skipped. Keep the account app blocked until setup is finished.

`restore` reverses step 2. Do not run it while the phone is still stuck in setup.

## Security and privacy

- **Internet use is limited to one download.** The main tool makes no network requests. The Windows launcher contacts Google's official Platform-Tools URL only when `adb` is not found locally and no `--adb` path was given. It downloads that zip into `platform-tools/` next to the launcher. It sends no personal data, and it uses an existing local `adb` without downloading.
- **Checked download.** The launcher downloads only from the fixed Google HTTPS URL, rejects unsafe or oversized archives, and checks for `adb.exe` before use.
- **Checked command calls.** The PC tool does not build or run shell command strings. It passes arguments directly to `adb`. Package names are fixed, and setup-exit activity names must match a strict pattern before they go into an `adb shell` command on the phone.
- **Narrow changes.** The tool only changes the Samsung account package (`com.osp.app.signin`), two setup flags, and launches the setup-exit and home screens. It does not flash firmware, change system files, or root the phone.
- **Model check.** `unlock` refuses non-`SM-N910*` models unless you pass `--force`. Use `--force` only when you know the package names match your phone.
- **Your `adb` is trusted.** The tool runs the `adb` it finds on your PC. Use Platform-Tools from Google or your own Android SDK, not a copy from an unknown source.
- **No account data.** It does not ask for, read, or store Samsung or Google credentials.

## Uninstall

Double-click `Uninstall.bat` and confirm. It stops the local adb server, then removes:

- `Uninstall.bat`, `Note4Unlock.bat`, `note4_launcher.py`, `note4_unlock.py`, and `README.md`
- the local `platform-tools/` folder, including the `adb.exe` downloaded by the launcher
- Python cache files for this tool in `__pycache__/`

It does not remove `adb` installed elsewhere on your PC, such as on `PATH` or in your Android SDK. It also leaves other files in the folder, such as `.git`. You can delete the folder yourself if it remains.

With Python, you can also run `python note4_launcher.py uninstall`. It asks you to type `YES`.

## Getting ADB access

This is the hard part on a locked phone. Follow `python note4_unlock.py guide` for the full text. In short:

1. Flash the exact stock **KitKat 4.4.4** firmware for your model and region with Odin. Do not use another model's firmware; it can brick the phone. This erases data. Some carrier models block downgrading; if flashing fails, stop and use a Samsung service center.
2. At the Samsung account screen, type text, select it, tap **Dictionary**, press Back, and choose **Internet Search**. Search for **Settings** and open the Settings app. If Internet Search is missing, connect Wi-Fi, reboot, let the Google app update, and retry.
3. In Settings, tap **Build number** seven times in **About device**, then turn on **USB debugging** in **Developer options**.
4. Connect the phone to the computer and accept **Allow USB debugging**. If no prompt appears, switch between Easy and Standard launcher modes on the Settings main page a few times, then reconnect.
5. Run `doctor`, then `unlock`.

Without ADB access, the script cannot run. It does not use an exploit to turn ADB on from the locked screen.

## Why the login says "Processing failed"

The Note 4 stops at Android 6.0.1. Its Samsung sign-in client cannot complete Samsung's current sign-in flow, especially with two-step verification. The error is a generic sign-in failure, not proof of a wrong password.

If you want Samsung account sign-in itself to work, try these before bypassing:

- Sign in at [account.samsung.com](https://account.samsung.com) in a browser. Accept any new terms, then retry on the phone.
- Turn off two-step verification, or ask Samsung support to turn it off. Old Samsung clients cannot show a code prompt. Backup codes only help browser sign-in.
- Set the date and time to automatic, try another Wi-Fi network or mobile data, and turn off VPNs or ad blockers.

These do not always fix the Note 4. If they fail, use the bypass or ask a Samsung service center to reset the phone after checking your proof of purchase.

## Limits and risks

- **No permanent unlock.** Download mode still shows `REACTIVATION_LOCK ON`. Do not factory reset again.
- **Google FRP is separate.** This tool does not bypass a Google account verification screen.
- **No physical Note 4 test.** The Python code was checked against a simulated ADB device only. The Windows batch files were not run on Windows. Test on your phone at your own risk; the ADB path is documented on KitKat 4.4.4, and Android 5/6 is best-effort. If ADB cannot be enabled, downgrade to KitKat 4.4.4 or use official service.
- **Flashing and root carry risk.** A wrong firmware or a modified system file can cause a boot loop or brick the phone. The tool itself does not flash firmware or root the phone.
- **Not every model can be recovered this way.** AT&T `SM-N910A` and some carrier builds restrict firmware changes. A Samsung service center with proof of purchase is the fallback.
- **Full Reactivation Lock removal is not included.** The source gist has an advanced root method that replaces a system APK. It is left out here because it needs root, modifies `/system`, and may break the phone.

## Sources

- [Galaxy Note 4 Reactivation Lock bypass gist](https://gist.github.com/programminghoch10/2b62dad8aea3e1e1a5c3cb6b7512b2b4): KitKat downgrade, ADB access via Internet Search, `pm block com.osp.app.signin`.
- [XDA: Samsung Account Reactivation Lock Bypass on 6.0.1](https://xdaforums.com/t/samsung-account-reactivation-lock-bypass-on-6-0-1.3666263/): Package Disabler Pro and `SetupExitActivity` steps.
- [XDA: Note 4 SM-N910F Reactivation Lock](https://xdaforums.com/t/note-4-sm-n910f-samsung-reactivation-lock-activated-locked-accidentally-by-samsung.3213209/): Note 4-specific KitKat downgrade reports.
- [Samsung: Trouble signing in to Samsung account](https://www.samsung.com/us/support/troubleshoot/TSG10001565)

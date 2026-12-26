# Mimi 🐱 Your Little Desktop Companion

A fluffy white kitten who lives on the Windows desktop, keeps you company and gently reminds you to drink water.
She works completely offline, needs no account and collects nothing.

## Install

You need 64-bit Windows 10 or 11. Python is not needed.

**Installer (recommended).** Run `MimiSetup.exe`. It installs for the current user only, without administrator rights,
into `%LOCALAPPDATA%\Programs\Mimi`, and adds Start menu and desktop shortcuts. To remove her, use
*Windows Settings > Apps > Installed apps > Mimi*.

**Portable.** Unzip `Mimi-portable.zip` anywhere permanent and run `Mimi.exe` inside. Keep `Mimi.exe` and the `_internal`
folder together.

The program is not code-signed, so Windows SmartScreen may say "Windows protected your PC" the first time.
Choose *More info > Run anyway*.

On first launch Mimi introduces herself and asks for a nickname, her name, the reminder interval, sounds, and whether to
start with Windows.

## Living with Mimi

| Do this | She does this |
| --- | --- |
| Click | Blinks, then shows some love |
| Double-click | Opens the card with her mood, the next reminder and things to do together |
| Right-click | Opens the menu |
| Drag | Comes along; the drop spot becomes her new home |
| Open `Mimi.exe` again | Brings her back if hidden, and opens settings |

Closing the settings window never stops her. Only **Exit** does.

### Water reminders

Every 60 minutes by default (30, 45 or 90 are available). The bubble stays for 14 seconds. "I drank water!" restarts the
countdown, "In 10 min" asks once more in ten minutes, and ignoring it leaves the next reminder on schedule.

* Laptop asleep, reminders paused, or quiet hours when one was due: you get a single reminder shortly afterwards.
* After a restart the countdown continues where it was. If it ran out meanwhile, she waits a minute first.
* While you are away (no keyboard or mouse for five minutes) or something is full-screen, reminders wait. Turn this off under
  *Reminders > Wait for a good moment*. A long video in a normal window can also count as being away.
* If the cat is hidden she peeks out for the reminder, then hides again (*System > Run in the background* turns this off).

## New in 1.1

* **Love notes page:** notes, "Open when..." letters, special days, a countdown, photo memories and a voice note.
* **Gift file:** *Love notes > Save gift file* packs all of that into one `.mimigift` file. Put it next to `MimiSetup.exe`
  before installing and Mimi finds it herself, or open it later with *Open a gift file*. The file is not encrypted, so share
  it privately, and never commit it to a public repository.
* **Helpers page:** extra reminders (eyes, stretch, lunch, your own) and a focus timer. All of them start switched off.
* **Dress up page:** outfits that unlock with friendship, a cushion, a scratching post, seasons, and Mochi the ginger friend.
* **Menu and card:** throw yarn, laser pointer, fortune cookie, breathing break, mood check-in and to-do list, a week of water droplets.
* **Hinglish messages:** Reminders > Language.
* **Updates:** *System > Open the download page* opens the releases page in the browser. Mimi never goes online by herself.

## Change things

Right-click Mimi, or use the tray icon, and choose **Settings**. Changes apply immediately.

* **Cat name and nickname:** General > Names
* **Reminder interval:** Reminders > How often
* **Messages:** Reminders > Messages, one per line. `{nickname}`, `{cat}` and `{interval}` are filled in for you.
* **Start with Windows:** System > Start with Windows. It uses the per-user `Run` registry key and follows `Mimi.exe` if you
  move it and open it once.
* **Volume and quiet hours:** Sound and quiet
* **Your own sounds:** put 16-bit PCM `.wav` files in `%APPDATA%\Mimi\sounds`, named like the originals:
  `meow`, `mew`, `purr`, `reminder`, `drink`, `treat`, `yay`.

Settings live in `%APPDATA%\Mimi`.

## Troubleshooting

* **I can't see her.** Look for the tray icon (it may be behind the `^` arrow), or open `Mimi.exe` again.
* **She disappears in a full-screen game.** Exclusive full-screen programs draw over every other window.
* **She doesn't start with Windows.** Switch the setting off and on. That also undoes a block set in Task Manager > Startup apps.
* **No sound.** Check the Sounds switch, the volume, quiet hours, and the Windows volume mixer.
* **Something is odd.** Look in `%APPDATA%\Mimi\mimi.log`. To start over, exit Mimi and delete `%APPDATA%\Mimi`.

## For developers

Python 3.11 or newer.

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements-dev.txt
.\.venv\Scripts\python main.py                              # run from source
.\.venv\Scripts\python -m pytest                            # tests (opens real windows for about 30 s)
powershell -ExecutionPolicy Bypass -File build_exe.ps1      # dist\Mimi, Mimi-portable.zip, MimiSetup.exe
.\.venv\Scripts\python tests\check_exe.py                   # black-box test of the built Mimi.exe
```

`run_tests.sh` runs the pytest suite in parallel groups. Set `MIMI_DATA_DIR` to use a separate data folder while developing.

| Folder | Contents |
| --- | --- |
| `core/` | Settings, reminder engine, animation state machine, behaviour, power events, startup, controller |
| `ui/` | Cat window, speech bubble, interaction card, settings, welcome screen, tray |
| `utils/` | Paths and clocks, screens, sound, particles |
| `tools/` | Generators for the artwork (`generate_art.py`, `cat_rig.py`, `wardrobe.py`) and sounds, plus the installer |
| `assets/` | 1178 rendered frames in 23 animations, 344 more for Mochi, outfits, sounds, icons, illustrations |

All artwork and sounds are original and generated by the scripts in `tools/`.

### Design notes

* Mimi is an ordinary always-on-top window, not part of the desktop wallpaper layer. Windows has no supported way to put
  an interactive window in that layer, and she would vanish behind every open window. *Always on top* can be switched off.
* Elapsed time uses `GetTickCount64`, which includes sleep and ignores clock changes. Wall-clock time is stored only to
  resume after a restart.
* Animation frames are decoded on demand into a cache capped at 48 MB.

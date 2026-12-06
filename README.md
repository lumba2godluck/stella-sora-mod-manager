# Stella Sora Mod Manager

A simple desktop mod manager for **Stella Sora** (Windows). Enable or disable `.unity3d` mods with one click, with automatic backups of your original game files.

> **Unofficial tool.** Not affiliated with or endorsed by the game's developer or publisher. Modding may violate the game's Terms of Service. **Use at your own risk.**

## Features
- Enable / Disable mods individually, per folder (group), or all at once
- Original game files are backed up automatically and never overwritten
- If several mods target the same file, the most recently enabled one is used; disabling it falls back to the next active mod or the original file
- **Restore Original** puts every original file back
- Search bar, console log, system tray, desktop shortcuts
- **Direct Launch** shortcut: applies your enabled mods, then starts the game
- Built-in update checker (GitHub Releases, optional beta releases)

## Installation
1. Download the latest `.zip` from the [Releases](../../releases) page and extract it to its **own folder**, e.g. `C:\StellaSoraMM\`.
2. Run `StellaSoraModManager.exe` (it asks for Administrator rights, which are needed when the game is installed in `Program Files`).
3. Open **Settings**, then set:
   - **Game Executable** → your `StellaSora.exe`
   - **Mods Directory** and **Backups Directory** (defaults are fine)
4. Click **Save**.

## Adding mods
Put your `.unity3d` mod files in the Mods Directory. Sub-folders become groups:
```
mods\
├── Character A\
│   └── char_2d_12101.unity3d
└── Character B\
    └── char_l2d_16101.unity3d
```
A mod's **file name must match** the game file it replaces. Then toggle it on in the **Mods** page.

## Tips & safety
- Close the game and its launcher before enabling/disabling mods.
- Run **Restore Original** **before** updating or verifying the game, then re-enable your mods afterwards (or press **Apply Changes**).
- Mods are applied **permanently** to the game files until you disable them or restore.

## Troubleshooting
| Problem | Fix |
|---|---|
| `Access denied` in the log | Run as Administrator, close the game/launcher, or move the game out of `Program Files` |
| "No game file with the same name" | The mod's file name doesn't exist in the game folder; check the name and the Game Executable path |
| Antivirus flags the `.exe` | Common false positive with PyInstaller. Verify the SHA256 hash on the release page or build from source |

## Run from source
```bash
pip install -r requirements.txt
python main.py
```
Build the executable with `build.bat` (put your `icon.ico` next to `main.py` first).

## Credits
- Inspired by [Stella Sora Mod Launcher](https://github.com/com55/SSML) by com55

## License
MIT, see [LICENSE](LICENSE).

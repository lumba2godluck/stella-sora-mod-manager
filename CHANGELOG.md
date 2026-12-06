# Changelog

Copy the relevant section into the description of each GitHub Release.

## v1.0.0
### Added
- Mod Manager GUI with sidebar, grouped mod list, search and console log
- Enable / Disable per mod, per group, or all at once (permanent mode with automatic backups)
- Restore Original, Apply Changes, Launch Game
- System tray, desktop shortcuts (normal and direct launch)
- Update checker with optional beta releases

## Release checklist
1. Bump `APP_VERSION` in `system_utils.py`
2. Run `build.bat` and zip `dist\StellaSoraModManager.exe`
3. Compute SHA256 (PowerShell: `Get-FileHash .\StellaSoraModManager.zip`) and paste it in the release notes
4. Create a GitHub Release with tag `vX.Y.Z` and attach the zip (tick "pre-release" for betas)

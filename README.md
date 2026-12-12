# Minecraft Bedrock World Editor

A small Windows app for editing Minecraft Bedrock `level.dat` files, with a
thumbnail gallery so you can find the right world at a glance.

![Minecraft Bedrock World Editor](screenshot.png)

## Download

Get the latest version from the
[Releases page](https://github.com/shelby1ex/minecraft-bedrock-world-editor/releases).

- **Installer** — `MinecraftWorldEditor-Setup-1.1.0.exe` (recommended)
- **Portable** — `MinecraftWorldEditor-1.1.0-portable.exe` (no installation)

Windows 10/11 x64. For Minecraft Bedrock (Microsoft Store / GDK version), not
Java Edition.

## Features

- **World gallery** — every detected world with its `world_icon.jpeg`
  thumbnail, current day, last-played date, and achievements status.
- **Search and filter** — type part of a world name or folder ID.
- **Edit a world** — days played, world name, difficulty, spawn coordinates,
  show days played, show coordinates, and keep inventory.
- **Achievements** — see whether each world can earn achievements, and
  optionally clear the creative/cheat flags (unofficial; see below).
- **Automatic backups** — every save writes a timestamped `level.dat.backup-*`
  file first. The app can restore the newest backup.
- **Safety checks** — refuses to save while Minecraft is running, and verifies
  the new `level.dat` before replacing the old one.

## Install

1. Download `MinecraftWorldEditor-Setup-1.1.0.exe` from Releases.
2. Run it. The installer is per-user, needs no administrator rights, and adds
   Start Menu entries. A desktop shortcut is optional.
3. Launch **Minecraft World Editor**.

The portable exe runs directly without installing anything.

## Usage

1. Close Minecraft completely.
2. Pick a world from the gallery. The right panel shows its day, difficulty,
   spawn, and whether achievements are available.
3. Change the values. `Days played` is 0-based, so Day 19 means the in-game
   counter will show "Day 19".
4. Click **Save changes** and confirm. A backup is created first.
5. Start Minecraft.

## Achievements caveat

The app checks the flags Bedrock uses to lock achievements:
`hasBeenLoadedInCreative`, `commandsEnabled`, and `cheatsEnabled`. For a locked
world, ticking **Unlock achievements (unofficial)** clears those flags.

This is **not** an official Mojang feature:

- Add-ons, behavior packs, or experiments can still block achievements.
- Re-enabling cheats or Creative mode will lock them again.
- Back up the world before trying it if the save matters to you.

Simply editing the day counter does not disable achievements in a world that
already allows them.

## Build from source

Requires Python 3.10+ and, for the installer, Inno Setup 6.

```powershell
pip install -r requirements.txt pyinstaller
pythonw editor.pyw
```

Build the portable exe and installer:

```powershell
.\build.ps1
```

This creates `Minecraft World Editor.exe` and
`installer\MinecraftWorldEditor-Setup-1.1.0.exe`. Update the version in
`version_info.txt`, `MinecraftWorldEditor.iss`, and `build.ps1` when releasing.

## License

MIT © 2026 shelby1ex. See [LICENSE](LICENSE).

## Disclaimer

Not affiliated with, endorsed by, or associated with Mojang Studios or
Microsoft. Minecraft is a trademark of Mojang Studios. Use at your own risk and
keep backups of your worlds.

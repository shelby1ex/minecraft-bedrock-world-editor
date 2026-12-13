# Minecraft Bedrock World Editor

A small Windows app for editing Minecraft Bedrock `level.dat` files, with a
thumbnail gallery so you can find the right world at a glance.

![Minecraft Bedrock World Editor](screenshot.png)

## Download

Get the latest version from the
[Releases page](https://github.com/shelby1ex/minecraft-bedrock-world-editor/releases).

- **Installer** — `MinecraftWorldEditor-Setup-1.2.0.exe` (recommended)
- **Portable** — `MinecraftWorldEditor-1.2.0-portable.exe` (no installation)

Windows 10/11 x64. For Minecraft Bedrock (Microsoft Store / GDK version), not
Java Edition.

## Features

- **World gallery** — every detected world with its `world_icon.jpeg`
  thumbnail, current day, last-played date, and achievements status.
- **Search and filter** — type part of a world name or folder ID.
- **World tab** — name, days played, difficulty, game mode, force game mode,
  hardcore, cheats, and spawn coordinates.
- **Game rules tab** — 32 Bedrock game rules (mob spawning, keep inventory,
  damage, PvP, command blocks, coordinates, and more).
- **Experiments tab** — toggle 12 known experiments. Unknown experiment keys
  found in a world are preserved and listed separately.
- **Achievements tab** — see why achievements are locked, fix common conflicts
  (Survival mode + cheats off), and optionally clear the creative/cheat flags
  (unofficial; see below).
- **Advanced tab** — random tick speed, spawn radius, sleeping percentage,
  chunk tick range, command limits, world options, multiplayer, and world info.
- **Automatic backups** — every save writes a timestamped `level.dat.backup-*`
  file first. The app can restore the newest backup.
- **Safety checks** — refuses to save while Minecraft is running, and verifies
  the new `level.dat` before replacing the old one.

## Install

1. Download `MinecraftWorldEditor-Setup-1.2.0.exe` from Releases.
2. Run it. The installer is per-user, needs no administrator rights, and adds
   Start Menu entries. A desktop shortcut is optional.
3. Launch **Minecraft World Editor**.

The portable exe runs directly without installing anything.

## Usage

1. Close Minecraft completely.
2. Pick a world from the gallery. The tabs on the right hold all world
   settings: **World**, **Game rules**, **Experiments**, **Achievements**, and
   **Advanced**.
3. Change the values. `Days played` is 0-based, so Day 19 means the in-game
   counter will show "Day 19".
4. Click **Save changes**. The confirmation lists every change first, and a
   backup is created before anything is written.
5. Start Minecraft.

## Achievements caveat

The app checks the flags Bedrock uses to lock achievements:
`hasBeenLoadedInCreative`, `commandsEnabled`, and `cheatsEnabled`, plus the
game mode. The **Fix achievements conflicts** button sets Survival mode, turns
cheats off, and clears the creative/cheat flags. For a locked world you can
also tick **Unlock achievements (unofficial)** and save.

This is **not** an official Mojang feature:

- Add-ons, behavior packs, or experiments can still block achievements.
- Worlds that have used experiments stay locked even if experiments are off.
- Re-enabling cheats or Creative mode will lock them again.
- Back up the world before trying it if the save matters to you.

Simply editing the day counter does not disable achievements in a world that
already allows them.

## Experiments and hardcore

The Experiments tab can toggle the experiment keys Bedrock stores in
`level.dat`. This is unofficial:

- Experiments can change world generation or break add-ons.
- Saving an enabled experiment marks the world as having used experiments, and
  Bedrock keeps achievements disabled for such worlds. Turning experiments off
  does not clear that history.
- Hardcore mode is one-way in-game. The editor can clear `IsHardcore`, but keep
  the backup if you may want to reverse it.

Unknown experiment keys found in a world are preserved. The app lists them
under "Other experiments found in this world" instead of deleting them.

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
`installer\MinecraftWorldEditor-Setup-1.2.0.exe`. Update the version in
`version_info.txt`, `MinecraftWorldEditor.iss`, and `build.ps1` when releasing.

## License

MIT © 2026 shelby1ex. See [LICENSE](LICENSE).

## Disclaimer

Not affiliated with, endorsed by, or associated with Mojang Studios or
Microsoft. Minecraft is a trademark of Mojang Studios. Use at your own risk and
keep backups of your worlds.

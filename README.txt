Minecraft Bedrock World Editor
==============================

A small Windows app for editing Minecraft Bedrock level.dat files. It shows
your worlds as a thumbnail gallery so you can pick the right one visually.

Latest version and downloads:
https://github.com/shelby1ex/minecraft-bedrock-world-editor/releases

HOW TO OPEN
-----------
Double-click "Minecraft World Editor" on your Desktop.
(Or open "Minecraft World Editor.exe" in this folder.)

You do NOT need Python to use the .exe. The editor.pyw script is the same app
for machines that already have Python + nbtlib + Pillow.

PICKING A WORLD
---------------
The left side lists every detected world with its picture (world_icon.jpeg).
- Worlds are sorted by most recently played.
- Each card shows the world name, in-game day, last-played date, and whether
  achievements are currently available.
- Type in the Filter box to search by world name or folder ID.
- Worlds without a custom picture get a small grass-block placeholder.
- Click a card to load that world into the editor on the right.

CHANGING DAYS PLAYED
--------------------
1. Close Minecraft completely. The editor refuses to save while it detects a
   Minecraft process, so the game cannot overwrite your changes.
2. Pick your world from the gallery.
3. Change "Days played" - the hint shows what the in-game counter will read.
   Day 0 is the game's starting day, so 19 means the world will show "Day 19".
4. Optional: name, difficulty, spawn, show-days-played, show-coordinates,
   keep-inventory.
5. Click "Save changes" and confirm. Minecraft can then be opened.

ACHIEVEMENTS
------------
The Achievements box shows whether the world's flags currently allow
achievements:
- "Achievements: available" means the creative/cheat flags are clear.
- "Achievements: locked" means the world has used cheats or creative mode.

For a locked world, ticking "Unlock achievements (unofficial)" and saving
clears hasBeenLoadedInCreative, commandsEnabled, and cheatsEnabled. This is
NOT an official Mojang feature:
- Add-ons, behavior packs, or experiments can still block achievements.
- If you enable cheats or use Creative in the world again, achievements lock.
- Back up the world before trying it if you care about the save.

Simply editing the day counter does not disable achievements.

BACKUPS
-------
Every save creates a timestamped file next to level.dat:

    level.dat.backup-YYYYMMDD-HHMMSS

The "Restore backup" button restores the newest one and first saves the
current file as level.dat.prerestore-YYYYMMDD-HHMMSS.

To restore manually: close Minecraft, delete level.dat, and rename the desired
backup to level.dat.

NOTES
-----
- This is only for Minecraft Bedrock (Windows / GDK), not Java Edition.
- Editing the day counter changes the world clock tags Time and currentTick.
  It does not fake playtime statistics.
- Bedrock's day counter is 0-based and can be set up to about 89,478 days
  before the tick counter overflows.
- Keep a copy of the whole world folder before large edits if you want extra
  peace of mind.

FILES
-----
Minecraft World Editor.exe  Standalone app (recommended)
editor.pyw                  Source / Python version
icon.ico, icon.png          App icon
screenshot.png              Screenshot of the app
README.txt                  This file

PROJECT / LICENSE
-----------------
Source code and releases:
https://github.com/shelby1ex/minecraft-bedrock-world-editor

License: MIT (see LICENSE for the full text).

This is an unofficial tool. It is not affiliated with, endorsed by, or
associated with Mojang Studios or Microsoft. Minecraft is a trademark of
Mojang Studios. Always keep a backup of your worlds.

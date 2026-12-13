#!/usr/bin/env pythonw
"""
Minecraft Bedrock World Editor - a level.dat editor with a world gallery.

Features:
- Thumbnail gallery of detected Bedrock worlds (world_icon.jpeg).
- Edit the world name, days played, difficulty, game mode, hardcore flag,
  spawn point, cheats, world options, and 30+ Bedrock game rules.
- Toggle experimental features, with a warning before changing them.
- See whether achievements are available, fix common conflicts, and optionally
  clear the flags the game uses to lock them (unofficial; see README).
- Timestamped backup next to level.dat before every write.
- Refuses to save while Minecraft is running.
"""

import io
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path

import tkinter as tk
from tkinter import filedialog, font as tkfont, messagebox, ttk
from tkinter.scrolledtext import ScrolledText

try:
    import nbtlib
except ImportError:
    messagebox.showerror(
        "Missing library",
        "This editor needs the 'nbtlib' Python package.\n\n"
        "Open Command Prompt and run:\n    pip install nbtlib",
    )
    sys.exit(1)

try:
    from PIL import Image, ImageDraw, ImageOps, ImageTk

    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False


APP_TITLE = "Minecraft Bedrock World Editor"
DAY_TICKS = 24000
MAX_DAYS = 89_478

DIFFICULTIES = {"Peaceful": 0, "Easy": 1, "Normal": 2, "Hard": 3}
DIFFICULTY_NAMES = {v: k for k, v in DIFFICULTIES.items()}

GAME_MODES = {"Survival": 0, "Creative": 1, "Adventure": 2, "Spectator": 3}
GAME_MODE_NAMES = {v: k for k, v in GAME_MODES.items()}

# key, label, default, group
BOOLEAN_GAMERULES = [
    ("dodaylightcycle", "Daylight cycle", 1, "World"),
    ("doweathercycle", "Weather cycle", 1, "World"),
    ("domobspawning", "Mob spawning", 1, "World"),
    ("domobloot", "Mob loot", 1, "World"),
    ("dotiledrops", "Block drops", 1, "World"),
    ("doentitydrops", "Entity drops", 1, "World"),
    ("dofiretick", "Fire tick", 1, "World"),
    ("doinsomnia", "Insomnia (phantoms)", 1, "World"),
    ("doimmediaterespawn", "Immediate respawn", 0, "World"),
    ("naturalregeneration", "Natural regeneration", 1, "Damage & health"),
    ("falldamage", "Fall damage", 1, "Damage & health"),
    ("firedamage", "Fire damage", 1, "Damage & health"),
    ("drowningdamage", "Drowning damage", 1, "Damage & health"),
    ("freezedamage", "Freezing damage", 1, "Damage & health"),
    ("pvp", "Player versus player", 1, "Damage & health"),
    ("keepinventory", "Keep inventory", 0, "Damage & health"),
    ("showdeathmessages", "Death messages", 1, "Damage & health"),
    ("mobgriefing", "Mob griefing", 1, "Mobs & blocks"),
    ("tntexplodes", "TNT explodes", 1, "Mobs & blocks"),
    ("tntexplosiondropdecay", "TNT drop decay", 0, "Mobs & blocks"),
    ("respawnblocksexplode", "Respawn blocks explode", 1, "Mobs & blocks"),
    ("projectilescanbreakblocks", "Projectiles break blocks", 1, "Mobs & blocks"),
    ("dolimitedcrafting", "Limited crafting", 0, "Crafting & interface"),
    ("recipesunlock", "Unlock recipes", 1, "Crafting & interface"),
    ("showrecipemessages", "Recipe messages", 1, "Crafting & interface"),
    ("showtags", "Show tags", 1, "Crafting & interface"),
    ("showcoordinates", "Show coordinates", 0, "Crafting & interface"),
    ("showdaysplayed", "Show days played", 0, "Crafting & interface"),
    ("showbordereffect", "Show border effect", 1, "Crafting & interface"),
    ("commandblocksenabled", "Command blocks", 0, "Commands"),
    ("commandblockoutput", "Command block output", 1, "Commands"),
    ("sendcommandfeedback", "Command feedback", 1, "Commands"),
]

# key, label, default, minimum, maximum, hint
NUMERIC_GAMERULES = [
    ("randomtickspeed", "Random tick speed", 1, 0, 4096,
     "Ticks per chunk section per game tick (normally 1)."),
    ("spawnradius", "Spawn radius", 10, 0, 1_000_000,
     "Radius around the world spawn where players may appear."),
    ("playerssleepingpercentage", "Sleeping percentage", 100, 0, 1000,
     "Percent of players who must sleep to skip the night (normally 100)."),
    ("serverChunkTickRange", "Chunk tick range", 4, 0, 32,
     "Radius in chunks that receives random ticks (normally 4)."),
    ("maxcommandchainlength", "Max command chain", 65536, 0, 2_147_483_647,
     "Maximum commands a single command chain may run."),
    ("functioncommandlimit", "Function command limit", 10000, 0, 2_147_483_647,
     "Maximum commands a function may run."),
]

# key, label, default
WORLD_OPTIONS = [
    ("bonusChestEnabled", "Bonus chest", 0),
    ("startWithMapEnabled", "Start with a map", 0),
    ("spawnMobs", "Spawn mobs", 1),
    ("immutableWorld", "Immutable world (block building)", 0),
    ("educationFeaturesEnabled", "Education features", 0),
    ("texturePacksRequired", "Require texture packs", 0),
]

GAMERULE_DEFAULTS = {key: default for key, _label, default, _group in BOOLEAN_GAMERULES}
NUMERIC_DEFAULTS = {
    key: default for key, _label, default, _minimum, _maximum, _hint in NUMERIC_GAMERULES
}
OPTION_DEFAULTS = {key: default for key, _label, default in WORLD_OPTIONS}

# key, label, description
EXPERIMENTS = [
    ("upcoming_creator_features", "Upcoming Creator Features",
     "Preview creator APIs and content before release."),
    ("experimental_creator_cameras", "Creator Cameras",
     "Camera presets, commands, and creator camera tools."),
    ("gametest", "GameTest Framework",
     "Scripted GameTest APIs for behavior packs."),
    ("jigsaw_structures", "Jigsaw Structures",
     "Data-driven jigsaw structure generation."),
    ("data_driven_biomes", "Data-Driven Biomes",
     "Custom biomes supplied by behavior packs."),
    ("villager_trades_rebalance", "Villager Trades Rebalance",
     "Experimental villager trade changes."),
    ("nether_spawning_balance", "Nether Spawning Balance",
     "Experimental nether mob spawning changes."),
    ("poi", "Point of Interest",
     "Experimental point-of-interest features."),
    ("voxel_shapes", "Voxel Shapes",
     "Voxel shape APIs for custom blocks."),
    ("experimental_molang_features", "Molang Features",
     "Experimental Molang expressions and queries."),
    ("conditional_features", "Conditional Features",
     "Conditional feature placement rules."),
    ("deferred_technical_preview", "Deferred Technical Preview",
     "Deferred rendering preview (may be client-only)."),
]
EXPERIMENT_FLAGS = ("experiments_ever_used", "saved_with_toggled_experiments")
MULTIPLAYER_KEYS = ("MultiplayerGame", "MultiplayerGameIntent")

THUMB_SIZE = (108, 61)
PREVIEW_SIZE = (210, 118)


CARD_BG = "#ffffff"
CARD_SEL_BG = "#eaf2ff"
CARD_BORDER = "#d8d8d8"
ACCENT = "#2f6fd0"
GREEN = "#1a7f37"
RED = "#c62828"
GALLERY_BG = "#f3f3f3"


def enable_dpi_awareness():
    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            try:
                import ctypes

                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:
                pass


def find_worlds():
    """Return {world_folder_path: label} for detected Bedrock worlds."""
    roots = []

    appdata = os.environ.get("APPDATA")
    if appdata:
        roots.append(Path(appdata) / "Minecraft Bedrock" / "Users")

    local = os.environ.get("LOCALAPPDATA")
    if local:
        roots.append(
            Path(local)
            / "Packages"
            / "Microsoft.MinecraftUWP_8wekyb3d8bbwe"
            / "LocalState"
            / "games"
            / "com.mojang"
            / "minecraftWorlds"
        )

    worlds = {}
    for root in roots:
        if not root.is_dir():
            continue
        if root.name.lower() == "users":
            world_roots = [
                p / "games" / "com.mojang" / "minecraftWorlds"
                for p in root.iterdir()
                if p.is_dir()
            ]
        else:
            world_roots = [root]

        for world_root in world_roots:
            if not world_root.is_dir():
                continue
            for folder in world_root.iterdir():
                if not folder.is_dir() or not (folder / "level.dat").is_file():
                    continue
                name = ""
                try:
                    name = (folder / "levelname.txt").read_text(
                        encoding="utf-8", errors="ignore"
                    ).strip()
                except OSError:
                    pass
                worlds[str(folder)] = f"{name or folder.name}   [{folder.name}]"

    return worlds


def load_level(path):
    """Load a Bedrock level.dat. Returns (header_version, nbtlib.File)."""
    path = Path(path)
    raw = path.read_bytes()
    if len(raw) < 8:
        raise ValueError("File is too small to be a level.dat.")
    version, length = struct.unpack("<II", raw[:8])
    if length <= 0 or length != len(raw) - 8:
        raise ValueError(
            "Header/payload length mismatch - this is not a Bedrock level.dat "
            "with the usual 8-byte header."
        )
    nbt = nbtlib.File.parse(io.BytesIO(raw[8:]), byteorder="little")
    return version, nbt


def short_path(path):
    """Keep the selected-world label readable (and avoid a wall of path text)."""
    path = Path(path)
    if len(path.parts) >= 3:
        return "...\\" + "\\".join(path.parts[-3:])
    return str(path)


def write_level(path, nbt, version):
    """Serialize, verify, back up the old file, then replace it. Returns backup path."""
    path = Path(path)
    buf = io.BytesIO()
    nbt.write(buf, byteorder="little")
    payload = buf.getvalue()
    data = struct.pack("<II", version, len(payload)) + payload

    tmp = path.with_name("level.dat.tmp-editor")
    tmp.write_bytes(data)
    load_level(tmp)  # verify before touching the real file

    stamp = time.strftime("%Y%m%d-%H%M%S")
    backup = path.with_name(f"level.dat.backup-{stamp}")
    n = 1
    while backup.exists():
        backup = path.with_name(f"level.dat.backup-{stamp}-{n}")
        n += 1

    shutil.copy2(path, backup)
    os.replace(tmp, path)
    return backup


def minecraft_is_running():
    if sys.platform != "win32":
        return False
    try:
        out = subprocess.check_output(
            ["tasklist", "/fo", "csv", "/nh"],
            creationflags=subprocess.CREATE_NO_WINDOW,
            stderr=subprocess.DEVNULL,
            timeout=5,
        ).decode("mbcs", errors="ignore")
    except Exception:
        return False

    for line in out.splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith('"'):
            end = line.find('"', 1)
            name = line[1:end] if end > 0 else ""
        else:
            name = line.split(",", 1)[0]
        name = name.lower()
        if (
            name.startswith("minecraft")
            and "launcher" not in name
            and "updater" not in name
        ):
            return True
    return False


def achievements_available(nbt):
    """Conservative check of the flags Bedrock uses to decide achievements."""
    return (
        int(nbt.get("hasBeenLoadedInCreative", 0)) == 0
        and int(nbt.get("commandsEnabled", 0)) == 0
        and int(nbt.get("cheatsEnabled", 0)) == 0
    )


def experiments_enabled(nbt):
    """Return True when any experiment flag in the world is switched on."""
    experiments = nbt.get("experiments")
    if not isinstance(experiments, dict):
        return False
    for key, value in experiments.items():
        if str(key) in EXPERIMENT_FLAGS:
            continue
        try:
            if int(value):
                return True
        except (TypeError, ValueError):
            continue
    return False


def achievements_possible(nbt):
    """Best-effort check for the gallery: flags, game mode, and experiments."""
    if not achievements_available(nbt):
        return False
    if int(nbt.get("GameType", 0)) in (1, 3):
        return False
    experiments = nbt.get("experiments")
    if isinstance(experiments, dict):
        if int(experiments.get("experiments_ever_used", 0)):
            return False
        if experiments_enabled(nbt):
            return False
    return True


def experiment_label(key):
    for known_key, label, _description in EXPERIMENTS:
        if known_key == key:
            return label
    return key


def scan_worlds(cache=None):
    """Return a list of world info dicts, newest first."""
    infos = []
    for folder_str in find_worlds():
        folder = Path(folder_str)
        level = folder / "level.dat"
        try:
            mtime = level.stat().st_mtime
        except OSError:
            continue

        cached = cache.get(folder_str) if cache is not None else None
        if cached is not None and cached[0] == mtime:
            info = dict(cached[1])
        else:
            info = {
                "nbt_name": folder.name,
                "day": None,
                "difficulty": None,
                "achievements": False,
                "error": None,
            }
            try:
                _version, nbt = load_level(level)
                info["day"] = int(nbt.get("Time", 0)) // DAY_TICKS
                info["difficulty"] = int(nbt.get("Difficulty", 2))
                info["achievements"] = achievements_possible(nbt)
                info["nbt_name"] = str(nbt.get("LevelName", "")).strip()
            except Exception as exc:
                info["error"] = str(exc)

            if cache is not None:
                cache[folder_str] = (mtime, dict(info))

        try:
            txt_name = (folder / "levelname.txt").read_text(
                encoding="utf-8", errors="ignore"
            ).strip()
        except OSError:
            txt_name = ""

        info["path"] = folder_str
        info["folder"] = folder.name
        info["name"] = txt_name or info["nbt_name"] or folder.name
        info["icon"] = str(folder / "world_icon.jpeg")
        info["mtime"] = mtime
        infos.append(info)

    infos.sort(key=lambda i: i["mtime"], reverse=True)
    return infos


def make_placeholder(size):
    """A small grass-block drawing used when a world has no icon."""
    w, h = size
    im = Image.new("RGB", size, (30, 33, 38))
    d = ImageDraw.Draw(im)
    unit = max(3, min(w, h) // 9)
    bw, bh = unit * 4, unit * 4
    x0, y0 = (w - bw) // 2, (h - bh) // 2
    d.rectangle([x0, y0, x0 + bw - 1, y0 + bh - 1], fill=(139, 90, 43))
    d.rectangle([x0, y0, x0 + bw - 1, y0 + unit - 1], fill=(106, 190, 48))
    d.rectangle([x0, y0, x0 + bw - 1, y0 + bh - 1], outline=(15, 15, 15))
    for dx, dy in ((unit, unit * 2), (unit * 2, unit * 3), (unit * 3, unit * 2)):
        d.rectangle([x0 + dx, y0 + dy, x0 + dx + 1, y0 + dy + 1], fill=(100, 62, 28))
    return im


class ScrollableFrame(ttk.Frame):
    """A tab body that scrolls when its contents are taller than the window."""

    def __init__(self, parent, padding=12):
        super().__init__(parent)
        background = ttk.Style(self).lookup("TFrame", "background") or "#f0f0f0"

        self.rowconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)

        self.canvas = tk.Canvas(
            self,
            bg=background,
            highlightthickness=0,
            bd=0,
            yscrollincrement=24,
        )
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.scrollbar = ttk.Scrollbar(
            self, orient="vertical", command=self.canvas.yview
        )
        self.scrollbar.grid(row=0, column=1, sticky="ns")
        self.canvas.configure(yscrollcommand=self.scrollbar.set)

        self.inner = ttk.Frame(self.canvas, padding=padding)
        self._window = self.canvas.create_window(
            (0, 0), window=self.inner, anchor="nw"
        )
        self.inner.bind("<Configure>", self._on_inner_configure)
        self.canvas.bind("<Configure>", self._on_canvas_configure)
        self.canvas.bind("<MouseWheel>", self._on_wheel)
        self.bind("<MouseWheel>", self._on_wheel)

    def _on_inner_configure(self, _event=None):
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _on_canvas_configure(self, event):
        self.canvas.itemconfigure(self._window, width=event.width)

    def _on_wheel(self, event):
        if self.canvas.yview() == (0.0, 1.0):
            return None
        self.canvas.yview_scroll(int(-event.delta / 120), "units")
        return "break"

    def bind_wheel(self):
        """Route wheel events from every child to this tab's canvas."""

        def walk(widget):
            widget.bind("<MouseWheel>", self._on_wheel)
            for child in widget.winfo_children():
                walk(child)

        walk(self.inner)
        self.canvas.bind("<MouseWheel>", self._on_wheel)



class EditorApp(tk.Tk):
    def __init__(self, initial_path=None):
        super().__init__()
        self.title(APP_TITLE)
        self.geometry("1160x720")
        self.minsize(1040, 660)

        self.path = None
        self.version = None
        self.nbt = None
        self.selected_path = None
        self.initial_path = Path(initial_path) if initial_path else None

        self.world_infos = []
        self._info_cache = {}
        self._photo_cache = {}
        self.cards = {}
        self._card_text_widgets = {}
        self._search_job = None
        self._running = False
        self._preview_photo = None

        self._build_style()
        self._build_ui()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        self.after(80, self.refresh_worlds)
        self.after(800, self._poll_game_state)

    # ---------- style / layout ----------

    def _build_style(self):
        style = ttk.Style(self)
        if "vista" in style.theme_names():
            style.theme_use("vista")
        style.configure("Title.TLabel", font=("Segoe UI", 15, "bold"))
        style.configure("Sub.TLabel", foreground="#666666")
        style.configure("Good.TLabel", foreground=GREEN, font=("Segoe UI", 9, "bold"))
        style.configure("Bad.TLabel", foreground=RED, font=("Segoe UI", 9, "bold"))
        style.configure(
            "GoodTitle.TLabel", foreground=GREEN, font=("Segoe UI", 11, "bold")
        )
        style.configure(
            "BadTitle.TLabel", foreground=RED, font=("Segoe UI", 11, "bold")
        )
        style.configure("Warn.TLabel", foreground="#8a5a00", font=("Segoe UI", 9))
        style.configure("Save.TButton", font=("Segoe UI", 10, "bold"))

        self.font_card_name = tkfont.Font(family="Segoe UI", size=9, weight="bold")
        self.font_card_meta = tkfont.Font(family="Segoe UI", size=8)
        self.font_card_badge = tkfont.Font(family="Segoe UI", size=8, weight="bold")

    def _build_ui(self):
        outer = ttk.Frame(self, padding=12)
        outer.pack(fill="both", expand=True)
        outer.columnconfigure(0, weight=3)
        outer.columnconfigure(1, weight=2)
        outer.rowconfigure(2, weight=1)

        ttk.Label(outer, text="Minecraft Bedrock World Editor", style="Title.TLabel").grid(
            row=0, column=0, columnspan=2, sticky="w"
        )
        ttk.Label(
            outer,
            text="Pick a world by its picture, then edit its settings on the right.",
            style="Sub.TLabel",
        ).grid(row=1, column=0, columnspan=2, sticky="w", pady=(0, 10))

        # ---------------- left: gallery + log ----------------
        left = ttk.Frame(outer)
        left.grid(row=2, column=0, sticky="nsew", padx=(0, 10))
        left.columnconfigure(0, weight=1)
        left.rowconfigure(0, weight=1)

        gf = ttk.LabelFrame(left, text="Worlds", padding=8)
        gf.grid(row=0, column=0, sticky="nsew")
        gf.columnconfigure(0, weight=1)
        gf.rowconfigure(1, weight=1)

        top = ttk.Frame(gf)
        top.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        top.columnconfigure(1, weight=1)

        ttk.Label(top, text="Filter:").grid(row=0, column=0, sticky="w")
        self.search_var = tk.StringVar()
        self.search_entry = ttk.Entry(top, textvariable=self.search_var)
        self.search_entry.grid(row=0, column=1, sticky="ew", padx=(6, 8))
        self.search_var.trace_add("write", self._schedule_search)
        ttk.Button(top, text="Refresh", command=self.refresh_worlds).grid(
            row=0, column=2, padx=(0, 4)
        )
        ttk.Button(top, text="Browse...", command=self.browse).grid(row=0, column=3)

        gallery_wrap = tk.Frame(gf, bg=GALLERY_BG)
        gallery_wrap.grid(row=1, column=0, sticky="nsew")
        gallery_wrap.rowconfigure(0, weight=1)
        gallery_wrap.columnconfigure(0, weight=1)

        self.gallery_canvas = tk.Canvas(
            gallery_wrap,
            bg=GALLERY_BG,
            highlightthickness=0,
            bd=0,
            yscrollincrement=24,
        )
        self.gallery_canvas.grid(row=0, column=0, sticky="nsew")
        scrollbar = ttk.Scrollbar(
            gallery_wrap, orient="vertical", command=self.gallery_canvas.yview
        )
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.gallery_canvas.configure(yscrollcommand=scrollbar.set)

        self.gallery_inner = tk.Frame(self.gallery_canvas, bg=GALLERY_BG)
        self._gallery_window = self.gallery_canvas.create_window(
            (0, 0), window=self.gallery_inner, anchor="nw"
        )
        self.gallery_inner.bind("<Configure>", self._on_gallery_configure)
        self.gallery_canvas.bind("<Configure>", self._on_canvas_configure)
        self.gallery_canvas.bind("<MouseWheel>", self._on_wheel)
        self.gallery_inner.bind("<MouseWheel>", self._on_wheel)

        lf = ttk.LabelFrame(left, text="Log", padding=6)
        lf.grid(row=1, column=0, sticky="ew", pady=(10, 0))
        lf.columnconfigure(0, weight=1)
        self.log_box = ScrolledText(
            lf, height=4, state="disabled", wrap="word", font=("Consolas", 9)
        )
        self.log_box.grid(row=0, column=0, sticky="ew")

        # ---------------- right: selected world editor ----------------
        right = ttk.LabelFrame(outer, text="Selected world", padding=10)
        right.grid(row=2, column=1, sticky="nsew")
        right.columnconfigure(0, weight=1)
        right.rowconfigure(1, weight=1)

        header = ttk.Frame(right)
        header.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        header.columnconfigure(1, weight=1)

        preview_holder = tk.Frame(
            header,
            bg="#1e1f22",
            width=PREVIEW_SIZE[0],
            height=PREVIEW_SIZE[1],
            bd=0,
        )
        preview_holder.grid(row=0, column=0, sticky="nw")
        preview_holder.grid_propagate(False)

        self.preview_label = tk.Label(
            preview_holder,
            text="No world selected",
            bg="#1e1f22",
            fg="#bbbbbb",
            bd=0,
        )
        self.preview_label.pack(fill="both", expand=True)

        info = ttk.Frame(header)
        info.grid(row=0, column=1, sticky="nsew", padx=(10, 0))
        info.columnconfigure(0, weight=1)

        self.path_label = ttk.Label(
            info,
            text="Choose a world from the gallery",
            style="Sub.TLabel",
            wraplength=220,
        )
        self.path_label.grid(row=0, column=0, sticky="ew")

        self.game_state_label = ttk.Label(info, text="", wraplength=220)
        self.game_state_label.grid(row=1, column=0, sticky="ew", pady=(6, 0))

        ttk.Label(
            info,
            text="Changes are grouped by tab. Review the save summary before writing.",
            style="Sub.TLabel",
            wraplength=220,
        ).grid(row=2, column=0, sticky="ew", pady=(6, 0))

        self.notebook = ttk.Notebook(right)
        self.notebook.grid(row=1, column=0, sticky="nsew")

        self.world_tab = self._build_world_tab(self.notebook)
        self.gamerules_tab = self._build_gamerules_tab(self.notebook)
        self.experiments_tab = self._build_experiments_tab(self.notebook)
        self.achievements_tab = self._build_achievements_tab(self.notebook)
        self.advanced_tab = self._build_advanced_tab(self.notebook)

        self.notebook.add(self.world_tab, text="World")
        self.notebook.add(self.gamerules_tab, text="Game rules")
        self.notebook.add(self.experiments_tab, text="Experiments")
        self.notebook.add(self.achievements_tab, text="Achievements")
        self.notebook.add(self.advanced_tab, text="Advanced")

        bf = ttk.Frame(right)
        bf.grid(row=2, column=0, sticky="ew", pady=(8, 0))
        self.save_btn = ttk.Button(
            bf, text="Save changes", style="Save.TButton", command=self.save
        )
        self.save_btn.pack(side="left")
        ttk.Button(bf, text="Restore backup", command=self.restore_backup).pack(
            side="left", padx=6
        )
        ttk.Button(bf, text="Open folder", command=self.open_folder).pack(side="left")

        self._update_save_state()

    # ---------- settings tabs ----------

    def _build_world_tab(self, parent):
        tab = ScrollableFrame(parent)
        inner = tab.inner
        inner.columnconfigure(0, weight=1)

        basics = ttk.LabelFrame(inner, text="Basics", padding=10)
        basics.grid(row=0, column=0, sticky="ew")
        basics.columnconfigure(1, weight=1)

        ttk.Label(basics, text="World name").grid(row=0, column=0, sticky="w")
        self.name_var = tk.StringVar()
        ttk.Entry(basics, textvariable=self.name_var).grid(
            row=0, column=1, sticky="ew", padx=(8, 0)
        )

        ttk.Label(basics, text="Days played").grid(
            row=1, column=0, sticky="w", pady=(8, 0)
        )
        days_frame = ttk.Frame(basics)
        days_frame.grid(row=1, column=1, sticky="w", padx=(8, 0), pady=(8, 0))
        self.days_var = tk.StringVar(value="0")
        self.days_entry = ttk.Spinbox(
            days_frame, from_=0, to=MAX_DAYS, textvariable=self.days_var, width=11
        )
        self.days_entry.pack(side="left")
        self.days_hint = ttk.Label(days_frame, text="", style="Sub.TLabel")
        self.days_hint.pack(side="left", padx=(8, 0))
        self.days_var.trace_add("write", self._update_days_hint)

        ttk.Label(basics, text="Difficulty").grid(
            row=2, column=0, sticky="w", pady=(8, 0)
        )
        self.difficulty_combo = ttk.Combobox(
            basics, state="readonly", values=list(DIFFICULTIES), width=15
        )
        self.difficulty_combo.grid(
            row=2, column=1, sticky="w", padx=(8, 0), pady=(8, 0)
        )

        ttk.Label(basics, text="Game mode").grid(
            row=3, column=0, sticky="w", pady=(8, 0)
        )
        mode_frame = ttk.Frame(basics)
        mode_frame.grid(row=3, column=1, sticky="w", padx=(8, 0), pady=(8, 0))
        self.gamemode_combo = ttk.Combobox(
            mode_frame, state="readonly", values=list(GAME_MODES), width=15
        )
        self.gamemode_combo.pack(side="left")
        self.gamemode_combo.bind(
            "<<ComboboxSelected>>", lambda _e: self._refresh_achievement_state()
        )
        self.force_gametype_var = tk.BooleanVar()
        ttk.Checkbutton(
            mode_frame,
            text="Force on players",
            variable=self.force_gametype_var,
        ).pack(side="left", padx=(10, 0))

        self.hardcore_var = tk.BooleanVar()
        ttk.Checkbutton(
            basics, text="Hardcore mode", variable=self.hardcore_var
        ).grid(row=4, column=1, sticky="w", padx=(8, 0), pady=(8, 0))
        ttk.Label(
            basics,
            text="Hardcore is one-way in-game. Back up before changing it.",
            style="Sub.TLabel",
            wraplength=300,
        ).grid(row=5, column=1, sticky="w", padx=(8, 0), pady=(1, 0))

        self.cheats_var = tk.BooleanVar()
        self.cheats_check = ttk.Checkbutton(
            basics,
            text="Enable cheats",
            variable=self.cheats_var,
            command=self._refresh_achievement_state,
        )
        self.cheats_check.grid(row=6, column=1, sticky="w", padx=(8, 0), pady=(8, 0))
        ttk.Label(
            basics,
            text="Turns on both command and cheat flags. This locks achievements.",
            style="Sub.TLabel",
            wraplength=300,
        ).grid(row=7, column=1, sticky="w", padx=(8, 0), pady=(1, 0))

        spawn_box = ttk.LabelFrame(inner, text="Spawn point", padding=10)
        spawn_box.grid(row=1, column=0, sticky="ew", pady=(10, 0))
        self.spawn_vars = [tk.StringVar() for _ in range(3)]
        for index, axis in enumerate("XYZ"):
            ttk.Label(spawn_box, text=axis).grid(
                row=0, column=index * 2, sticky="w", padx=(0 if index == 0 else 12, 4)
            )
            ttk.Entry(spawn_box, textvariable=self.spawn_vars[index], width=11).grid(
                row=0, column=index * 2 + 1, sticky="w"
            )
        ttk.Label(
            spawn_box,
            text="Coordinates are whole numbers. Y is the vertical axis.",
            style="Sub.TLabel",
        ).grid(row=1, column=0, columnspan=6, sticky="w", pady=(6, 0))

        tab.bind_wheel()
        return tab

    def _build_gamerules_tab(self, parent):
        tab = ScrollableFrame(parent)
        inner = tab.inner
        inner.columnconfigure(0, weight=1)

        ttk.Label(
            inner,
            text="These are Bedrock game rules stored in level.dat. "
            "They take effect the next time the world loads.",
            style="Sub.TLabel",
            wraplength=360,
        ).grid(row=0, column=0, sticky="w", pady=(0, 8))

        self.gamerule_vars = {}
        groups = {}
        order = []
        for key, label, default, group in BOOLEAN_GAMERULES:
            if group not in groups:
                groups[group] = []
                order.append(group)
            groups[group].append((key, label, default))

        row = 1
        for group in order:
            box = ttk.LabelFrame(inner, text=group, padding=8)
            box.grid(row=row, column=0, sticky="ew", pady=(0, 8))
            row += 1
            box.columnconfigure(0, weight=1)
            box.columnconfigure(1, weight=1)
            for index, (key, label, _default) in enumerate(groups[group]):
                var = tk.BooleanVar()
                self.gamerule_vars[key] = var
                ttk.Checkbutton(box, text=label, variable=var).grid(
                    row=index // 2,
                    column=index % 2,
                    sticky="w",
                    padx=(0, 8),
                    pady=1,
                )

        tab.bind_wheel()
        return tab

    def _build_experiments_tab(self, parent):
        tab = ScrollableFrame(parent)
        inner = tab.inner
        inner.columnconfigure(0, weight=1)

        warning = ttk.LabelFrame(inner, text="Read this first", padding=8)
        warning.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        warning.columnconfigure(0, weight=1)
        ttk.Label(
            warning,
            text="Toggling experiments is unofficial and can change world "
            "generation or break add-ons. Make a backup, and expect "
            "achievements to stay disabled on worlds that use experiments.",
            style="Warn.TLabel",
            wraplength=350,
        ).grid(row=0, column=0, sticky="w")

        known_box = ttk.LabelFrame(inner, text="Known experiments", padding=8)
        known_box.grid(row=1, column=0, sticky="ew", pady=(0, 8))
        known_box.columnconfigure(1, weight=1)
        self.experiment_vars = {}
        for index, (key, label, description) in enumerate(EXPERIMENTS):
            var = tk.BooleanVar()
            self.experiment_vars[key] = var
            ttk.Checkbutton(
                known_box,
                text=label,
                variable=var,
                command=self._refresh_experiment_status,
            ).grid(row=index, column=0, sticky="nw", pady=1)
            ttk.Label(
                known_box,
                text=description,
                style="Sub.TLabel",
                wraplength=220,
            ).grid(row=index, column=1, sticky="w", padx=(10, 0), pady=1)

        other_box = ttk.LabelFrame(
            inner, text="Other experiments found in this world", padding=8
        )
        other_box.grid(row=2, column=0, sticky="ew", pady=(0, 8))
        other_box.columnconfigure(0, weight=1)
        self.other_exp_inner = ttk.Frame(other_box)
        self.other_exp_inner.grid(row=0, column=0, sticky="ew")
        self.other_exp_inner.columnconfigure(0, weight=1)
        self.other_exp_inner.columnconfigure(1, weight=1)
        self.other_exp_note = ttk.Label(
            other_box,
            text="No world is loaded.",
            style="Sub.TLabel",
            wraplength=350,
        )
        self.other_exp_note.grid(row=1, column=0, sticky="w", pady=(4, 0))
        self.other_exp_vars = {}

        status_box = ttk.LabelFrame(inner, text="Status", padding=8)
        status_box.grid(row=3, column=0, sticky="ew")
        status_box.columnconfigure(0, weight=1)
        self.experiment_status_label = ttk.Label(status_box, text="-")
        self.experiment_status_label.grid(row=0, column=0, sticky="w")
        self.experiment_flags_label = ttk.Label(
            status_box,
            text="",
            style="Sub.TLabel",
            wraplength=350,
        )
        self.experiment_flags_label.grid(row=1, column=0, sticky="w", pady=(4, 0))

        tab.bind_wheel()
        return tab

    def _build_achievements_tab(self, parent):
        tab = ttk.Frame(parent, padding=12)
        tab.columnconfigure(0, weight=1)

        box = ttk.LabelFrame(tab, text="Achievement availability", padding=10)
        box.grid(row=0, column=0, sticky="ew")
        box.columnconfigure(0, weight=1)

        self.ach_status_label = ttk.Label(
            box, text="Achievements: -", style="BadTitle.TLabel"
        )
        self.ach_status_label.grid(row=0, column=0, sticky="w")

        self.ach_reasons_label = ttk.Label(
            box, text="", style="Sub.TLabel", wraplength=350
        )
        self.ach_reasons_label.grid(row=1, column=0, sticky="w", pady=(4, 0))

        self.ach_var = tk.BooleanVar()
        self.unlock_check = ttk.Checkbutton(
            box,
            text="Unlock achievements (unofficial)",
            variable=self.ach_var,
            command=self._refresh_achievement_state,
        )
        self.unlock_check.grid(row=2, column=0, sticky="w", pady=(10, 0))

        self.fix_ach_btn = ttk.Button(
            box,
            text="Fix achievements conflicts",
            command=self.fix_achievements,
        )
        self.fix_ach_btn.grid(row=3, column=0, sticky="w", pady=(8, 0))

        ttk.Label(
            box,
            text="The fix sets game mode to Survival, turns cheats off, and "
            "clears the creative/cheat flags. Experiments and add-ons are "
            "not changed and may still block achievements.",
            style="Sub.TLabel",
            wraplength=350,
        ).grid(row=4, column=0, sticky="w", pady=(6, 0))

        flags_box = ttk.LabelFrame(tab, text="Stored flags", padding=10)
        flags_box.grid(row=1, column=0, sticky="ew", pady=(10, 0))
        flags_box.columnconfigure(0, weight=1)
        self.ach_flags_label = ttk.Label(
            flags_box, text="", style="Sub.TLabel", wraplength=350
        )
        self.ach_flags_label.grid(row=0, column=0, sticky="w")

        self.ach_experiment_label = ttk.Label(
            flags_box, text="", style="Warn.TLabel", wraplength=350
        )
        self.ach_experiment_label.grid(row=1, column=0, sticky="w", pady=(6, 0))

        return tab

    def _build_advanced_tab(self, parent):
        tab = ScrollableFrame(parent)
        inner = tab.inner
        inner.columnconfigure(0, weight=1)

        numeric_box = ttk.LabelFrame(inner, text="World limits", padding=10)
        numeric_box.grid(row=0, column=0, sticky="ew")
        numeric_box.columnconfigure(1, weight=1)
        self.numeric_vars = {}
        for index, (key, label, default, minimum, maximum, hint) in enumerate(
            NUMERIC_GAMERULES
        ):
            row = index * 2
            ttk.Label(numeric_box, text=label).grid(
                row=row, column=0, sticky="w", pady=(6 if index else 0, 0)
            )
            var = tk.StringVar(value=str(default))
            self.numeric_vars[key] = var
            ttk.Spinbox(
                numeric_box,
                from_=minimum,
                to=maximum,
                textvariable=var,
                width=14,
            ).grid(
                row=row,
                column=1,
                sticky="w",
                padx=(8, 0),
                pady=(6 if index else 0, 0),
            )
            ttk.Label(
                numeric_box,
                text=hint,
                style="Sub.TLabel",
                wraplength=360,
            ).grid(
                row=row + 1,
                column=0,
                columnspan=2,
                sticky="w",
                padx=(8, 0),
                pady=(0, 2),
            )

        options_box = ttk.LabelFrame(inner, text="World options", padding=10)
        options_box.grid(row=1, column=0, sticky="ew", pady=(10, 0))
        options_box.columnconfigure(0, weight=1)
        options_box.columnconfigure(1, weight=1)
        self.option_vars = {}
        for index, (key, label, default) in enumerate(WORLD_OPTIONS):
            var = tk.BooleanVar(value=bool(default))
            self.option_vars[key] = var
            ttk.Checkbutton(options_box, text=label, variable=var).grid(
                row=index // 2,
                column=index % 2,
                sticky="w",
                padx=(0, 8),
                pady=2,
            )

        multiplayer_box = ttk.LabelFrame(inner, text="Multiplayer", padding=10)
        multiplayer_box.grid(row=2, column=0, sticky="ew", pady=(10, 0))
        multiplayer_box.columnconfigure(0, weight=1)
        self.multiplayer_var = tk.BooleanVar()
        ttk.Checkbutton(
            multiplayer_box,
            text="Multiplayer game",
            variable=self.multiplayer_var,
        ).grid(row=0, column=0, sticky="w")
        ttk.Label(
            multiplayer_box,
            text="Writes both MultiplayerGame and MultiplayerGameIntent.",
            style="Sub.TLabel",
        ).grid(row=1, column=0, sticky="w", pady=(2, 0))

        info_box = ttk.LabelFrame(inner, text="World information", padding=10)
        info_box.grid(row=3, column=0, sticky="ew", pady=(10, 0))
        info_box.columnconfigure(0, weight=1)
        self.info_label = ttk.Label(
            info_box, text="", style="Sub.TLabel", wraplength=350
        )
        self.info_label.grid(row=0, column=0, sticky="w")

        ttk.Label(
            inner,
            text="Unknown level.dat tags are preserved. Only the settings on "
            "these tabs are changed.",
            style="Sub.TLabel",
            wraplength=350,
        ).grid(row=4, column=0, sticky="w", pady=(10, 0))

        tab.bind_wheel()
        return tab


    # ---------- small helpers ----------

    def log(self, message):
        self.log_box.configure(state="normal")
        self.log_box.insert("end", f"[{time.strftime('%H:%M:%S')}] {message}\n")
        self.log_box.see("end")
        self.log_box.configure(state="disabled")

    def _int(self, key, default=0):
        try:
            return int(self.nbt.get(key, default))
        except Exception:
            return default

    def _update_days_hint(self, *_):
        raw = self.days_var.get().strip()
        if re.fullmatch(r"\d+", raw):
            self.days_hint.config(text=f"Counter will read: Day {int(raw)}")
        else:
            self.days_hint.config(text="Whole number, 0 or more")

    def _update_save_state(self):
        if self.path is not None and not self._running:
            self.save_btn.state(["!disabled"])
        else:
            self.save_btn.state(["disabled"])

    def _set_running_state(self, running):
        self._running = running
        if running:
            self.game_state_label.config(
                text="Minecraft is running - close it completely before saving.",
                style="Bad.TLabel",
            )
        elif self.path is not None:
            self.game_state_label.config(
                text="Minecraft is not running - safe to save.", style="Good.TLabel"
            )
        else:
            self.game_state_label.config(text="")
        self._update_save_state()

    def _poll_game_state(self):
        try:
            self._set_running_state(minecraft_is_running())
        finally:
            self.after(5000, self._poll_game_state)

    # ---------- gallery ----------

    def refresh_worlds(self):
        self.world_infos = scan_worlds(self._info_cache)
        self._rebuild_gallery(keep_scroll=True)
        self.log(f"Found {len(self.world_infos)} world(s).")

        if self.path is None and self.world_infos:
            target = self.initial_path
            if target is None:
                target = Path(self.world_infos[0]["path"]) / "level.dat"
            self.initial_path = None
            self.after(50, lambda t=target: self.open_path(t))

    def _schedule_search(self, *_):
        if self._search_job is not None:
            self.after_cancel(self._search_job)
        self._search_job = self.after(250, lambda: self._rebuild_gallery(False))

    def _on_gallery_configure(self, _event=None):
        self.gallery_canvas.configure(scrollregion=self.gallery_canvas.bbox("all"))

    def _on_canvas_configure(self, event):
        self.gallery_canvas.itemconfigure(self._gallery_window, width=event.width)

    def _on_wheel(self, event):
        step = -1 if event.delta > 0 else 1
        self.gallery_canvas.yview_scroll(step, "units")
        return "break"

    def _thumbnail(self, icon_path, size):
        if not PIL_AVAILABLE:
            return None
        icon_path = Path(icon_path)
        try:
            mtime = icon_path.stat().st_mtime
        except OSError:
            mtime = 0

        key = (str(icon_path), mtime, size)
        cached = self._photo_cache.get(key)
        if cached is not None:
            return cached

        try:
            with Image.open(icon_path) as src:
                image = ImageOps.fit(
                    src.convert("RGB"), size, method=Image.Resampling.LANCZOS
                )
        except Exception:
            image = make_placeholder(size)

        photo = ImageTk.PhotoImage(image)
        self._photo_cache[key] = photo
        return photo

    def _rebuild_gallery(self, keep_scroll=True):
        pos = self.gallery_canvas.yview()[0] if keep_scroll else 0.0

        for widget in self.gallery_inner.winfo_children():
            widget.destroy()
        self.cards.clear()
        self._card_text_widgets.clear()

        query = self.search_var.get().strip().lower()
        infos = self.world_infos
        if query:
            infos = [
                info
                for info in infos
                if query in info["name"].lower() or query in info["folder"].lower()
            ]

        if not infos:
            tk.Label(
                self.gallery_inner,
                text="No worlds match your filter.",
                bg=GALLERY_BG,
                fg="#555555",
                font=("Segoe UI", 10),
            ).grid(row=0, column=0, columnspan=2, pady=30, padx=20)
        else:
            self.gallery_inner.columnconfigure(0, weight=1, uniform="cards")
            self.gallery_inner.columnconfigure(1, weight=1, uniform="cards")
            for index, info in enumerate(infos):
                self._build_card(info, index // 2, index % 2)

        self.gallery_inner.update_idletasks()
        self.gallery_canvas.configure(scrollregion=self.gallery_canvas.bbox("all"))
        self.gallery_canvas.yview_moveto(0.0 if not keep_scroll else pos)

    def _build_card(self, info, row, col):
        selected = info["path"] == self.selected_path
        bg = CARD_SEL_BG if selected else CARD_BG
        border = ACCENT if selected else CARD_BORDER

        card = tk.Frame(
            self.gallery_inner,
            bg=bg,
            highlightthickness=2,
            highlightbackground=border,
            highlightcolor=border,
            bd=0,
            cursor="hand2",
        )
        card.grid(row=row, column=col, sticky="nsew", padx=4, pady=4)
        card.columnconfigure(1, weight=1)

        photo = self._thumbnail(info["icon"], THUMB_SIZE)
        if photo is not None:
            thumb = tk.Label(card, image=photo, bg="#1e1f22", bd=0)
        else:
            thumb = tk.Label(
                card,
                text="No\nimage",
                width=11,
                height=3,
                bg="#2b2d31",
                fg="#aaaaaa",
                font=("Segoe UI", 8),
            )
        thumb.grid(row=0, column=0, rowspan=3, padx=(7, 7), pady=7, sticky="nw")

        name = tk.Label(
            card,
            text=info["name"],
            bg=bg,
            fg="#111111",
            font=self.font_card_name,
            anchor="w",
            justify="left",
            wraplength=140,
        )
        name.grid(row=0, column=1, sticky="ew", padx=(0, 7), pady=(7, 0))

        bits = []
        if info["day"] is not None:
            bits.append(f"Day {info['day']}")
        if info.get("mtime"):
            bits.append(time.strftime("%d %b %y", time.localtime(info["mtime"])))
        meta_text = "  ·  ".join(bits) if bits else "Unreadable world"

        meta = tk.Label(
            card,
            text=meta_text,
            bg=bg,
            fg="#666666",
            font=self.font_card_meta,
            anchor="w",
        )
        meta.grid(row=1, column=1, sticky="ew", padx=(0, 7))

        if info["error"]:
            ach_text, ach_color = "Cannot read level.dat", RED
        elif info["achievements"]:
            ach_text, ach_color = "Achievements: on", GREEN
        else:
            ach_text, ach_color = "Achievements: locked", RED

        ach = tk.Label(
            card,
            text=ach_text,
            bg=bg,
            fg=ach_color,
            font=self.font_card_badge,
            anchor="w",
        )
        ach.grid(row=2, column=1, sticky="ew", padx=(0, 7), pady=(0, 7))

        self.cards[info["path"]] = card
        self._card_text_widgets[info["path"]] = [name, meta, ach]

        for widget in (card, thumb, name, meta, ach):
            widget.bind(
                "<Button-1>",
                lambda _e, p=info["path"]: self._on_card_click(p),
            )
            widget.bind("<MouseWheel>", self._on_wheel)

    def _refresh_selection(self):
        for path, card in self.cards.items():
            selected = path == self.selected_path
            bg = CARD_SEL_BG if selected else CARD_BG
            border = ACCENT if selected else CARD_BORDER
            card.configure(bg=bg, highlightbackground=border, highlightcolor=border)
            for widget in self._card_text_widgets.get(path, []):
                widget.configure(bg=bg)

    def _on_card_click(self, folder_path):
        if folder_path == self.selected_path and self.nbt is not None:
            return
        if not self._confirm_discard():
            return
        self.open_path(Path(folder_path) / "level.dat")

    # ---------- loading ----------

    def browse(self):
        if not self._confirm_discard():
            return
        initial = str(self.path.parent) if self.path else str(Path.home())
        chosen = filedialog.askopenfilename(
            title="Select a Bedrock level.dat",
            initialdir=initial,
            filetypes=[
                ("Bedrock level.dat", "level.dat"),
                ("DAT files", "*.dat"),
                ("All files", "*.*"),
            ],
        )
        if chosen:
            self.open_path(chosen)

    def open_path(self, path):
        path = Path(path)
        if path.is_dir():
            path = path / "level.dat"

        try:
            version, nbt = load_level(path)
        except Exception as exc:
            messagebox.showerror("Could not open world", f"{path}\n\n{exc}")
            self.log(f"ERROR opening {path}: {exc}")
            return

        self.path = path
        self.version = version
        self.nbt = nbt
        self.selected_path = str(path.parent)
        self.path_label.config(text=short_path(path))
        self._populate()
        self._update_preview()
        self._refresh_selection()
        self._set_running_state(minecraft_is_running())
        self.log(f"Opened: {self.selected_path}")

    def _populate(self):
        n = self.nbt
        self.ach_var.set(False)
        self.name_var.set(str(n.get("LevelName", "")))

        time_day = self._int("Time") // DAY_TICKS
        tick_day = self._int("currentTick") // DAY_TICKS
        self.days_var.set(str(time_day))
        self._update_days_hint()

        diff = self._int("Difficulty", 2)
        self.difficulty_combo.set(DIFFICULTY_NAMES.get(diff, "Normal"))

        mode = self._int("GameType", 0)
        self.gamemode_combo.set(GAME_MODE_NAMES.get(mode, "Survival"))
        self.force_gametype_var.set(bool(self._int("ForceGameType")))
        self.hardcore_var.set(bool(self._int("IsHardcore")))
        self.cheats_var.set(
            bool(self._int("commandsEnabled") or self._int("cheatsEnabled"))
        )

        for var, key in zip(self.spawn_vars, ("SpawnX", "SpawnY", "SpawnZ")):
            var.set(str(self._int(key)))

        for key, var in self.gamerule_vars.items():
            var.set(bool(self._int(key, GAMERULE_DEFAULTS[key])))
        for key, var in self.numeric_vars.items():
            var.set(str(self._int(key, NUMERIC_DEFAULTS[key])))
        for key, var in self.option_vars.items():
            var.set(bool(self._int(key, OPTION_DEFAULTS[key])))
        self.multiplayer_var.set(
            bool(self._int("MultiplayerGame") or self._int("MultiplayerGameIntent"))
        )

        self._populate_experiments()
        self._update_info()
        self._refresh_achievement_state()

        if time_day != tick_day:
            self.log(
                f"Note: stored clocks disagree (Time=Day {time_day}, "
                f"currentTick=Day {tick_day}); saving a new day count will sync them."
            )

    def _populate_experiments(self):
        experiments = self.nbt.get("experiments")
        if not isinstance(experiments, dict):
            experiments = {}

        for key, var in self.experiment_vars.items():
            var.set(bool(int(experiments.get(key, 0))))

        for widget in self.other_exp_inner.winfo_children():
            widget.destroy()
        self.other_exp_vars = {}

        known = {key for key, _label, _description in EXPERIMENTS}
        other_keys = [
            str(key)
            for key in experiments.keys()
            if str(key) not in known and str(key) not in EXPERIMENT_FLAGS
        ]
        if other_keys:
            self.other_exp_note.config(text="Preserved from this world:")
            for index, key in enumerate(sorted(other_keys)):
                var = tk.BooleanVar(value=bool(int(experiments.get(key, 0))))
                self.other_exp_vars[key] = var
                ttk.Checkbutton(
                    self.other_exp_inner,
                    text=key,
                    variable=var,
                    command=self._refresh_experiment_status,
                ).grid(
                    row=index // 2,
                    column=index % 2,
                    sticky="w",
                    padx=(0, 8),
                    pady=1,
                )
        else:
            self.other_exp_note.config(
                text="No unknown experiment keys were found in this world."
            )

        self.experiments_tab.bind_wheel()
        self._refresh_experiment_status()

    def _active_experiments(self):
        active = [
            experiment_label(key)
            for key, var in self.experiment_vars.items()
            if var.get()
        ]
        active.extend(key for key, var in self.other_exp_vars.items() if var.get())
        return active

    def _refresh_experiment_status(self, *_):
        if self.nbt is None:
            return
        active = self._active_experiments()
        if active:
            shown = ", ".join(active[:4])
            if len(active) > 4:
                shown += ", ..."
            self.experiment_status_label.config(
                text=f"{len(active)} experiment(s) enabled: {shown}",
                style="Warn.TLabel",
            )
        else:
            self.experiment_status_label.config(
                text="No experiments enabled.", style="Good.TLabel"
            )

        experiments = self.nbt.get("experiments")
        if not isinstance(experiments, dict):
            experiments = {}
        ever_used = bool(int(experiments.get("experiments_ever_used", 0)))
        toggled = bool(int(experiments.get("saved_with_toggled_experiments", 0)))
        parts = [
            "Experiments ever used: " + ("yes" if ever_used else "no"),
            "saved with toggled experiments: " + ("yes" if toggled else "no"),
        ]
        if active and not ever_used:
            parts.append(
                "saving will mark this world as having used experiments"
            )
        self.experiment_flags_label.config(text=". ".join(parts) + ".")

        self._refresh_achievement_state()

    def _refresh_achievement_state(self, *_):
        if self.nbt is None:
            return

        flags_ok = achievements_available(self.nbt)
        mode_name = self.gamemode_combo.get()
        mode = GAME_MODES.get(mode_name, self._int("GameType", 0))
        mode_ok = mode in (0, 2)
        cheats = bool(self.cheats_var.get())
        requested = bool(self.ach_var.get())
        unlock_requested = requested and not flags_ok
        flags_will_be_ok = flags_ok or unlock_requested
        experiments = self._active_experiments()

        reasons = []
        if not flags_will_be_ok:
            reasons.append("the creative/cheat flags are set")
        if not mode_ok:
            reasons.append(f"game mode is {mode_name or 'unknown'}")
        if cheats:
            reasons.append("cheats are enabled")
        if experiments:
            reasons.append(f"{len(experiments)} experiment(s) are enabled")

        available = (
            flags_will_be_ok and mode_ok and not cheats and not experiments
        )
        if available:
            text = "Achievements: available"
            if unlock_requested:
                text += " after save"
            self.ach_status_label.config(text=text, style="GoodTitle.TLabel")
            self.ach_reasons_label.config(
                text="No creative/cheat flags, and the game mode allows achievements."
            )
        elif flags_will_be_ok and mode_ok and not cheats and experiments:
            self.ach_status_label.config(
                text="Achievements: disabled by experiments",
                style="BadTitle.TLabel",
            )
            self.ach_reasons_label.config(
                text="Bedrock disables achievements on worlds with experiments. "
                "The unlock checkbox cannot change that."
            )
        else:
            self.ach_status_label.config(
                text="Achievements: locked", style="BadTitle.TLabel"
            )
            self.ach_reasons_label.config(
                text="Blocked because " + "; ".join(reasons) + "."
            )

        if flags_ok:
            self.ach_var.set(True)
            self.unlock_check.state(["disabled"])
        else:
            self.unlock_check.state(["!disabled"])

        fixable = (not flags_ok) or cheats or not mode_ok
        if fixable:
            self.fix_ach_btn.state(["!disabled"])
        else:
            self.fix_ach_btn.state(["disabled"])

        self.ach_flags_label.config(
            text=(
                "Creative-load flag: "
                + ("set" if self._int("hasBeenLoadedInCreative") else "clear")
                + "   |   Commands tag: "
                + ("set" if self._int("commandsEnabled") else "clear")
                + "   |   Cheats tag: "
                + ("set" if self._int("cheatsEnabled") else "clear")
            )
        )

        experiments_data = self.nbt.get("experiments")
        ever_used = (
            int(experiments_data.get("experiments_ever_used", 0))
            if isinstance(experiments_data, dict)
            else 0
        )
        if experiments or ever_used:
            self.ach_experiment_label.config(
                text="Experiments are enabled or have been used in this world. "
                "Bedrock keeps achievements disabled for such worlds."
            )
        else:
            self.ach_experiment_label.config(text="")

    def fix_achievements(self):
        if self.nbt is None:
            return
        self.gamemode_combo.set("Survival")
        self.cheats_var.set(False)
        if not achievements_available(self.nbt):
            self.ach_var.set(True)
        self._refresh_achievement_state()
        self.log("Achievement fixes applied to the form. Save to write them.")

    def _update_info(self):
        seed = self.nbt.get("RandomSeed")
        if seed is None:
            seed = self.nbt.get("seed", "unknown")
        try:
            seed = str(int(seed))
        except (TypeError, ValueError):
            seed = str(seed)

        storage = self.nbt.get("StorageVersion", "unknown")
        try:
            storage = str(int(storage))
        except (TypeError, ValueError):
            storage = str(storage)

        last_opened = self.nbt.get("lastOpenedWithVersion", "")
        if isinstance(last_opened, (list, tuple)):
            parts = []
            for part in last_opened:
                try:
                    parts.append(str(int(part)))
                except (TypeError, ValueError):
                    parts.append(str(part))
            last_opened = ".".join(parts)
        else:
            last_opened = str(last_opened)

        experiments = self.nbt.get("experiments")
        ever_used = (
            "yes"
            if isinstance(experiments, dict)
            and int(experiments.get("experiments_ever_used", 0))
            else "no"
        )
        self.info_label.config(
            text=(
                f"Seed: {seed}\n"
                f"Storage version: {storage}\n"
                f"Last opened with: {last_opened or 'unknown'}\n"
                f"Experiments ever used: {ever_used}"
            )
        )

    def _update_preview(self):
        icon = Path(self.selected_path) / "world_icon.jpeg" if self.selected_path else None
        photo = self._thumbnail(icon, PREVIEW_SIZE) if icon else None
        self._preview_photo = photo
        if photo is not None:
            self.preview_label.configure(image=photo, text="")
        else:
            self.preview_label.configure(image="", text="No thumbnail")

    # ---------- form ----------

    def _read_form(self):
        name = self.name_var.get().strip()
        if not name:
            raise ValueError("World name cannot be empty.")

        days_raw = self.days_var.get().strip()
        if not re.fullmatch(r"\d+", days_raw):
            raise ValueError("Days played must be a whole number (0 or more).")
        days = int(days_raw)
        if days > MAX_DAYS:
            raise ValueError(
                f"Days played must be at most {MAX_DAYS} to avoid counter overflow."
            )

        diff_name = self.difficulty_combo.get()
        if diff_name not in DIFFICULTIES:
            raise ValueError("Choose a difficulty.")

        mode_name = self.gamemode_combo.get()
        if mode_name not in GAME_MODES:
            raise ValueError("Choose a game mode.")

        spawn = []
        for axis, var in zip("XYZ", self.spawn_vars):
            raw = var.get().strip()
            try:
                value = int(raw)
            except ValueError:
                raise ValueError(f"Spawn {axis} must be a whole number.") from None
            if not (-2_147_483_648 <= value <= 2_147_483_647):
                raise ValueError(f"Spawn {axis} is out of range.")
            spawn.append(value)

        gamerules = {
            key: bool(var.get()) for key, var in self.gamerule_vars.items()
        }

        numeric = {}
        for key, label, _default, minimum, maximum, _hint in NUMERIC_GAMERULES:
            raw = self.numeric_vars[key].get().strip()
            if not re.fullmatch(r"-?\d+", raw):
                raise ValueError(f"{label} must be a whole number.")
            value = int(raw)
            if not (minimum <= value <= maximum):
                raise ValueError(
                    f"{label} must be between {minimum} and {maximum}."
                )
            numeric[key] = value

        options = {key: bool(var.get()) for key, var in self.option_vars.items()}
        experiments = {
            key: bool(var.get()) for key, var in self.experiment_vars.items()
        }
        experiments.update(
            {key: bool(var.get()) for key, var in self.other_exp_vars.items()}
        )

        cheats = bool(self.cheats_var.get())
        unlock_achievements = bool(self.ach_var.get()) and not achievements_available(
            self.nbt
        )
        if unlock_achievements and cheats:
            raise ValueError(
                "Achievements cannot be unlocked while cheats are on. "
                "Use 'Fix achievements conflicts' or turn cheats off."
            )
        if unlock_achievements and GAME_MODES[mode_name] not in (0, 2):
            raise ValueError(
                "Achievements cannot be unlocked in Creative or Spectator mode. "
                "Use 'Fix achievements conflicts' or choose Survival/Adventure."
            )

        return {
            "name": name,
            "days": days,
            "difficulty": DIFFICULTIES[diff_name],
            "difficulty_name": diff_name,
            "gamemode": GAME_MODES[mode_name],
            "gamemode_name": mode_name,
            "force_gametype": bool(self.force_gametype_var.get()),
            "hardcore": bool(self.hardcore_var.get()),
            "cheats": cheats,
            "spawn": spawn,
            "gamerules": gamerules,
            "numeric": numeric,
            "options": options,
            "multiplayer": bool(self.multiplayer_var.get()),
            "experiments": experiments,
            "unlock_achievements": unlock_achievements,
        }

    def _describe_changes(self, values):
        changes = []
        old_name = str(self.nbt.get("LevelName", ""))
        if values["name"] != old_name:
            changes.append(f'World name: "{old_name}" -> "{values["name"]}"')

        old_day = self._int("Time") // DAY_TICKS
        if values["days"] != old_day:
            changes.append(f"Days played: {old_day} -> {values['days']}")

        old_diff = self._int("Difficulty", 2)
        if values["difficulty"] != old_diff:
            changes.append(
                f"Difficulty: {DIFFICULTY_NAMES.get(old_diff, old_diff)} -> "
                f"{values['difficulty_name']}"
            )

        old_mode = self._int("GameType", 0)
        if values["gamemode"] != old_mode:
            changes.append(
                f"Game mode: {GAME_MODE_NAMES.get(old_mode, old_mode)} -> "
                f"{values['gamemode_name']}"
            )

        old_spawn = [self._int("SpawnX"), self._int("SpawnY"), self._int("SpawnZ")]
        if values["spawn"] != old_spawn:
            changes.append(
                "Spawn: "
                + ", ".join(str(v) for v in old_spawn)
                + " -> "
                + ", ".join(str(v) for v in values["spawn"])
            )

        for label, key, new in (
            ("Force game mode", "ForceGameType", values["force_gametype"]),
            ("Hardcore", "IsHardcore", values["hardcore"]),
        ):
            old = bool(self._int(key))
            if old != new:
                changes.append(
                    f"{label}: {'on' if old else 'off'} -> {'on' if new else 'off'}"
                )

        old_cheats = bool(
            self._int("commandsEnabled") or self._int("cheatsEnabled")
        )
        if values["cheats"] != old_cheats:
            changes.append(
                f"Cheats: {'on' if old_cheats else 'off'} -> "
                f"{'on' if values['cheats'] else 'off'}"
                + (" (locks achievements)" if values["cheats"] else "")
            )

        for key, label, default, _group in BOOLEAN_GAMERULES:
            old = bool(self._int(key, default))
            new = values["gamerules"][key]
            if old != new:
                changes.append(
                    f"Game rule - {label}: {'on' if old else 'off'} -> "
                    f"{'on' if new else 'off'}"
                )

        for key, label, default, _minimum, _maximum, _hint in NUMERIC_GAMERULES:
            old = self._int(key, default)
            new = values["numeric"][key]
            if old != new:
                changes.append(f"Game rule - {label}: {old} -> {new}")

        for key, label, default in WORLD_OPTIONS:
            old = bool(self._int(key, default))
            new = values["options"][key]
            if old != new:
                changes.append(
                    f"World option - {label}: {'on' if old else 'off'} -> "
                    f"{'on' if new else 'off'}"
                )

        old_multiplayer = bool(
            self._int("MultiplayerGame") or self._int("MultiplayerGameIntent")
        )
        if values["multiplayer"] != old_multiplayer:
            changes.append(
                "Multiplayer: "
                + ("off -> on" if values["multiplayer"] else "on -> off")
            )

        experiments = self.nbt.get("experiments")
        if not isinstance(experiments, dict):
            experiments = {}

        newly_enabled = False
        for key, new in values["experiments"].items():
            old = bool(int(experiments.get(key, 0)))
            if old != new:
                changes.append(
                    f"Experiment - {experiment_label(key)}: "
                    f"{'on' if old else 'off'} -> {'on' if new else 'off'} "
                    "(unofficial)"
                )
            if new and not old:
                newly_enabled = True

        if newly_enabled:
            ever_used = int(experiments.get("experiments_ever_used", 0))
            toggled = int(experiments.get("saved_with_toggled_experiments", 0))
            if not (ever_used and toggled):
                changes.append(
                    "Experiment history flags: marked as used "
                    "(experiments_ever_used, saved_with_toggled_experiments)"
                )

        if values["unlock_achievements"]:
            changes.append("Achievements: locked -> available (unofficial)")

        return changes

    def _is_dirty(self):
        if self.nbt is None:
            return False
        try:
            return bool(self._describe_changes(self._read_form()))
        except ValueError:
            return True

    def _confirm_discard(self):
        if not self._is_dirty():
            return True
        return messagebox.askyesno(
            "Discard changes?",
            "You have unsaved changes in the form. Discard them?",
        )

    def _apply_form(self, values):
        n = self.nbt

        old_day = self._int("Time") // DAY_TICKS
        if values["days"] != old_day:
            old_time = self._int("Time")
            old_tick = self._int("currentTick")
            n["Time"] = nbtlib.Long(values["days"] * DAY_TICKS + old_time % DAY_TICKS)
            n["currentTick"] = nbtlib.Long(
                values["days"] * DAY_TICKS + old_tick % DAY_TICKS
            )

        n["LevelName"] = nbtlib.String(values["name"])
        n["Difficulty"] = nbtlib.Int(values["difficulty"])
        n["GameType"] = nbtlib.Int(values["gamemode"])
        n["ForceGameType"] = nbtlib.Byte(1 if values["force_gametype"] else 0)
        n["IsHardcore"] = nbtlib.Byte(1 if values["hardcore"] else 0)
        n["SpawnX"], n["SpawnY"], n["SpawnZ"] = (
            nbtlib.Int(values["spawn"][0]),
            nbtlib.Int(values["spawn"][1]),
            nbtlib.Int(values["spawn"][2]),
        )

        old_cheats = bool(
            self._int("commandsEnabled") or self._int("cheatsEnabled")
        )
        if values["cheats"] != old_cheats:
            value = nbtlib.Byte(1 if values["cheats"] else 0)
            n["commandsEnabled"] = value
            n["cheatsEnabled"] = value

        for key, _label, default, _group in BOOLEAN_GAMERULES:
            old = bool(self._int(key, default))
            new = values["gamerules"][key]
            if old != new:
                n[key] = nbtlib.Byte(1 if new else 0)

        for key, _label, default, _minimum, _maximum, _hint in NUMERIC_GAMERULES:
            old = self._int(key, default)
            new = values["numeric"][key]
            if old != new:
                n[key] = nbtlib.Int(new)

        for key, _label, default in WORLD_OPTIONS:
            old = bool(self._int(key, default))
            new = values["options"][key]
            if old != new:
                n[key] = nbtlib.Byte(1 if new else 0)

        old_multiplayer = bool(
            self._int("MultiplayerGame") or self._int("MultiplayerGameIntent")
        )
        if values["multiplayer"] != old_multiplayer:
            value = nbtlib.Byte(1 if values["multiplayer"] else 0)
            for key in MULTIPLAYER_KEYS:
                n[key] = value

        experiments = n.get("experiments")
        if not isinstance(experiments, dict):
            experiments = None

        experiment_changes = False
        for key, new in values["experiments"].items():
            old = bool(int(experiments.get(key, 0))) if experiments else False
            if old != new or (new and experiments is not None and key not in experiments):
                experiment_changes = True
                if experiments is None:
                    experiments = nbtlib.Compound()
                    n["experiments"] = experiments
                experiments[key] = nbtlib.Byte(1 if new else 0)

        if experiment_changes and experiments is not None:
            if any(
                bool(int(experiments.get(key, 0)))
                for key in experiments
                if str(key) not in EXPERIMENT_FLAGS
            ):
                experiments["experiments_ever_used"] = nbtlib.Byte(1)
                experiments["saved_with_toggled_experiments"] = nbtlib.Byte(1)

        if values["unlock_achievements"]:
            n["hasBeenLoadedInCreative"] = nbtlib.Byte(0)
            n["commandsEnabled"] = nbtlib.Byte(0)
            n["cheatsEnabled"] = nbtlib.Byte(0)

    def save(self):
        if self.path is None or self.nbt is None:
            return

        if minecraft_is_running():
            self._set_running_state(True)
            messagebox.showwarning(
                "Minecraft is running", "Close Minecraft completely, then try again."
            )
            return

        try:
            values = self._read_form()
        except ValueError as exc:
            messagebox.showerror("Invalid value", str(exc))
            return

        changes = self._describe_changes(values)
        if not changes:
            messagebox.showinfo("Nothing to save", "No changes were made.")
            return

        prompt = (
            "These changes will be written:\n\n"
            + "\n".join(changes)
            + "\n\nA timestamped backup of level.dat is created first."
        )
        if any(c.startswith("Achievements:") for c in changes):
            prompt += (
                "\n\nNote: unlocking achievements is unofficial. It clears the "
                "creative/cheat flags, but add-ons or experiments may still block "
                "achievements, and using cheats or creative again will lock them."
            )
        if any(c.startswith("Experiment") for c in changes):
            prompt += (
                "\n\nWarning: experiments are unofficial. They can change world "
                "generation or break add-ons, and Bedrock keeps achievements "
                "disabled on worlds that use them."
            )
        if any(c.startswith("Hardcore:") for c in changes):
            prompt += (
                "\n\nHardcore mode cannot be turned off from inside the game. "
                "Keep the backup if you may want to reverse this."
            )
        if any(
            c.startswith("Cheats:") and c.endswith("(locks achievements)")
            for c in changes
        ):
            prompt += "\n\nTurning cheats on will lock achievements in-game."

        if not messagebox.askyesno("Save changes?", prompt):
            return

        old_name = str(self.nbt.get("LevelName", ""))
        self._apply_form(values)

        try:
            backup = write_level(self.path, self.nbt, self.version)
        except Exception as exc:
            messagebox.showerror("Save failed", f"Nothing was replaced.\n\n{exc}")
            self.log(f"ERROR saving: {exc}")
            return

        if values["name"] != old_name:
            try:
                (self.path.parent / "levelname.txt").write_text(
                    values["name"], encoding="utf-8"
                )
            except OSError as exc:
                self.log(f"Warning: could not update levelname.txt: {exc}")

        self.log(f"Saved. Backup: {backup.name}")
        self.open_path(self.path)
        self.refresh_worlds()

        messagebox.showinfo(
            "Saved", "Changes saved successfully.\n\nBackup created:\n" + backup.name
        )

    # ---------- extras ----------

    def restore_backup(self):
        if self.path is None:
            return
        if not self._confirm_discard():
            return
        if minecraft_is_running():
            self._set_running_state(True)
            messagebox.showwarning(
                "Minecraft is running", "Close Minecraft completely, then try again."
            )
            return

        backups = sorted(
            self.path.parent.glob("level.dat.backup-*"), key=lambda p: p.name
        )
        if not backups:
            messagebox.showinfo(
                "No backups", "No level.dat backups were found next to this world."
            )
            return

        newest = backups[-1]
        if not messagebox.askyesno(
            "Restore backup?",
            f"Restore this backup?\n\n{newest.name}\n\n"
            "The current level.dat is saved as a pre-restore backup first.",
        ):
            return

        try:
            stamp = time.strftime("%Y%m%d-%H%M%S")
            pre = self.path.with_name(f"level.dat.prerestore-{stamp}")
            shutil.copy2(self.path, pre)
            shutil.copy2(newest, self.path)
            self.log(f"Restored {newest.name} (current saved as {pre.name})")
        except OSError as exc:
            messagebox.showerror("Restore failed", str(exc))
            self.log(f"ERROR restoring: {exc}")
            return

        self.open_path(self.path)
        self.refresh_worlds()

        try:
            name = str(self.nbt.get("LevelName", "")).strip()
            if name:
                (self.path.parent / "levelname.txt").write_text(name, encoding="utf-8")
        except OSError:
            pass

        messagebox.showinfo("Restored", f"Restored backup:\n{newest.name}")

    def open_folder(self):
        if self.path is None:
            return
        try:
            os.startfile(str(self.path.parent))
        except OSError as exc:
            self.log(f"Could not open folder: {exc}")

    def _on_close(self):
        if self._confirm_discard():
            self.destroy()


def run_selftest(report_path):
    """Headless-ish validation used to test the frozen executable."""
    result = {"ok": False}
    app = None
    try:
        app = EditorApp()
        app.withdraw()
        app.refresh_worlds()
        app.update_idletasks()
        result["worlds"] = len(app.world_infos)
        result["cards"] = len(app.cards)
        result["photos"] = len(app._photo_cache)
        if app.world_infos:
            target = Path(app.world_infos[0]["path"]) / "level.dat"
            app.open_path(target)
            app.update_idletasks()
            result["selected"] = app.selected_path
            result["name"] = app.name_var.get()
            result["days"] = app.days_var.get()
            result["game_mode"] = app.gamemode_combo.get()
            result["cheats"] = bool(app.cheats_var.get())
            result["tabs"] = len(app.notebook.tabs())
            result["gamerules"] = len(app.gamerule_vars)
            result["experiments"] = len(app.experiment_vars)
            result["achievements"] = app.ach_status_label.cget("text")
            result["dirty_on_load"] = app._is_dirty()
            result["preview"] = bool(app.preview_label.cget("image"))
        result["ok"] = (
            result["cards"] > 0
            and result.get("photos", 0) > 0
            and result.get("tabs") == 5
            and result.get("gamerules") == len(BOOLEAN_GAMERULES)
            and result.get("experiments") == len(EXPERIMENTS)
            and result.get("dirty_on_load") is False
        )
    except Exception:
        result["error"] = traceback.format_exc()
    finally:
        if app is not None:
            try:
                app.destroy()
            except Exception:
                pass

    report = Path(report_path)
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps(result, indent=2), encoding="utf-8")


def main():
    enable_dpi_awareness()

    args = sys.argv[1:]
    if args and args[0] == "--selftest":
        report = (
            args[1]
            if len(args) > 1
            else str(Path(tempfile.gettempdir()) / "mc_editor_selftest.json")
        )
        run_selftest(report)
        return

    initial = None
    if args:
        candidate = Path(args[0])
        if candidate.is_dir():
            candidate = candidate / "level.dat"
        if candidate.is_file():
            initial = candidate

    app = EditorApp(initial_path=initial)
    app.mainloop()


if __name__ == "__main__":
    main()

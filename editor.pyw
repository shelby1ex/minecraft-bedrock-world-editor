#!/usr/bin/env pythonw
"""
Minecraft Bedrock World Editor - a small level.dat editor with a world gallery.

Features:
- Thumbnail gallery of detected Bedrock worlds (world_icon.jpeg).
- Change "days played", name, difficulty, spawn, display toggles.
- See whether achievements are available, and optionally clear the flags the
  game uses to lock them (unofficial; see README).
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

THUMB_SIZE = (108, 61)
PREVIEW_SIZE = (300, 169)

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
                info["achievements"] = achievements_available(nbt)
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
            text="Pick a world by its picture, then edit days played and other settings.",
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

        preview_holder = tk.Frame(
            right,
            bg="#1e1f22",
            width=PREVIEW_SIZE[0],
            height=PREVIEW_SIZE[1],
            bd=0,
        )
        preview_holder.grid(row=0, column=0, sticky="w")
        preview_holder.grid_propagate(False)

        self.preview_label = tk.Label(
            preview_holder,
            text="No world selected",
            bg="#1e1f22",
            fg="#bbbbbb",
            bd=0,
        )
        self.preview_label.pack(fill="both", expand=True)

        self.path_label = ttk.Label(
            right, text="Choose a world from the gallery", style="Sub.TLabel",
            wraplength=420,
        )
        self.path_label.grid(row=1, column=0, sticky="w", pady=(6, 8))

        sf = ttk.Frame(right)
        sf.grid(row=2, column=0, sticky="ew")
        sf.columnconfigure(1, weight=1)

        ttk.Label(sf, text="World name").grid(row=0, column=0, sticky="w")
        self.name_var = tk.StringVar()
        ttk.Entry(sf, textvariable=self.name_var).grid(
            row=0, column=1, columnspan=2, sticky="ew", padx=(6, 0)
        )

        ttk.Label(sf, text="Days played").grid(row=1, column=0, sticky="w", pady=(8, 0))
        self.days_var = tk.StringVar(value="0")
        self.days_entry = ttk.Spinbox(
            sf, from_=0, to=MAX_DAYS, textvariable=self.days_var, width=11
        )
        self.days_entry.grid(row=1, column=1, sticky="w", padx=(6, 0), pady=(8, 0))
        self.days_hint = ttk.Label(sf, text="", style="Sub.TLabel")
        self.days_hint.grid(row=1, column=2, sticky="w", pady=(8, 0))
        self.days_var.trace_add("write", self._update_days_hint)

        ttk.Label(sf, text="Difficulty").grid(row=2, column=0, sticky="w", pady=(8, 0))
        self.difficulty_combo = ttk.Combobox(
            sf, state="readonly", values=list(DIFFICULTIES), width=13
        )
        self.difficulty_combo.grid(
            row=2, column=1, sticky="w", padx=(6, 0), pady=(8, 0)
        )

        ttk.Label(sf, text="Spawn X / Y / Z").grid(
            row=3, column=0, sticky="w", pady=(8, 0)
        )
        spawn_frame = ttk.Frame(sf)
        spawn_frame.grid(row=3, column=1, columnspan=2, sticky="w", padx=(6, 0), pady=(8, 0))
        self.spawn_vars = [tk.StringVar() for _ in range(3)]
        for i, var in enumerate(self.spawn_vars):
            ttk.Entry(spawn_frame, textvariable=var, width=10).grid(
                row=0, column=i, padx=(0, 5)
            )

        of = ttk.Frame(right)
        of.grid(row=3, column=0, sticky="ew", pady=(10, 0))
        of.columnconfigure(1, weight=1)

        self.show_days_var = tk.BooleanVar()
        self.show_coords_var = tk.BooleanVar()
        self.keep_inv_var = tk.BooleanVar()

        ttk.Checkbutton(
            of, text="Show days played", variable=self.show_days_var
        ).grid(row=0, column=0, sticky="w")
        ttk.Checkbutton(
            of, text="Show coordinates", variable=self.show_coords_var
        ).grid(row=0, column=1, sticky="w", padx=(20, 0))
        ttk.Checkbutton(
            of, text="Keep inventory after death", variable=self.keep_inv_var
        ).grid(row=1, column=0, columnspan=2, sticky="w", pady=(4, 0))

        af = ttk.LabelFrame(right, text="Achievements", padding=8)
        af.grid(row=4, column=0, sticky="ew", pady=(10, 0))
        af.columnconfigure(0, weight=1)

        self.ach_status_label = ttk.Label(af, text="Achievements: -")
        self.ach_status_label.grid(row=0, column=0, sticky="w")

        self.ach_var = tk.BooleanVar()
        self.unlock_check = ttk.Checkbutton(
            af,
            text="Unlock achievements (unofficial)",
            variable=self.ach_var,
        )
        self.unlock_check.grid(row=1, column=0, sticky="w", pady=(4, 0))

        ttk.Label(
            af,
            text="Clears the creative/cheats flags. Add-ons or experiments may still block achievements.",
            style="Sub.TLabel",
            wraplength=410,
        ).grid(row=2, column=0, sticky="w", pady=(2, 0))

        bf = ttk.Frame(right)
        bf.grid(row=5, column=0, sticky="ew", pady=(10, 0))
        self.save_btn = ttk.Button(
            bf, text="Save changes", style="Save.TButton", command=self.save
        )
        self.save_btn.pack(side="left")
        ttk.Button(bf, text="Restore backup", command=self.restore_backup).pack(
            side="left", padx=6
        )
        ttk.Button(bf, text="Open folder", command=self.open_folder).pack(side="left")

        self.game_state_label = ttk.Label(right, text="")
        self.game_state_label.grid(row=6, column=0, sticky="w", pady=(6, 0))

        self._update_save_state()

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
        self.path_label.config(text=str(path))
        self._populate()
        self._update_preview()
        self._refresh_selection()
        self._set_running_state(minecraft_is_running())
        self.log(f"Opened: {self.selected_path}")

    def _populate(self):
        n = self.nbt
        self.name_var.set(str(n.get("LevelName", "")))

        time_day = self._int("Time") // DAY_TICKS
        tick_day = self._int("currentTick") // DAY_TICKS
        self.days_var.set(str(time_day))
        self._update_days_hint()

        diff = self._int("Difficulty", 2)
        self.difficulty_combo.set(DIFFICULTY_NAMES.get(diff, "Normal"))

        for var, key in zip(self.spawn_vars, ("SpawnX", "SpawnY", "SpawnZ")):
            var.set(str(self._int(key)))

        self.show_days_var.set(bool(self._int("showdaysplayed")))
        self.show_coords_var.set(bool(self._int("showcoordinates")))
        self.keep_inv_var.set(bool(self._int("keepinventory")))

        self._update_achievement_ui()

        if time_day != tick_day:
            self.log(
                f"Note: stored clocks disagree (Time=Day {time_day}, "
                f"currentTick=Day {tick_day}); saving a new day count will sync them."
            )

    def _update_achievement_ui(self):
        on = achievements_available(self.nbt)
        if on:
            self.ach_status_label.config(
                text="Achievements: available", style="Good.TLabel"
            )
            self.ach_var.set(True)
            self.unlock_check.state(["disabled"])
        else:
            self.ach_status_label.config(
                text="Achievements: locked", style="Bad.TLabel"
            )
            self.ach_var.set(False)
            self.unlock_check.state(["!disabled"])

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

        return {
            "name": name,
            "days": days,
            "difficulty": DIFFICULTIES[diff_name],
            "difficulty_name": diff_name,
            "spawn": spawn,
            "show_days": bool(self.show_days_var.get()),
            "show_coords": bool(self.show_coords_var.get()),
            "keep_inv": bool(self.keep_inv_var.get()),
            "unlock_achievements": bool(self.ach_var.get()),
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

        old_spawn = [self._int("SpawnX"), self._int("SpawnY"), self._int("SpawnZ")]
        if values["spawn"] != old_spawn:
            changes.append(
                "Spawn: "
                + ", ".join(str(v) for v in old_spawn)
                + " -> "
                + ", ".join(str(v) for v in values["spawn"])
            )

        for label, key, new in (
            ("Show days played", "showdaysplayed", values["show_days"]),
            ("Show coordinates", "showcoordinates", values["show_coords"]),
            ("Keep inventory", "keepinventory", values["keep_inv"]),
        ):
            old = bool(self._int(key))
            if old != new:
                changes.append(
                    f"{label}: {'on' if old else 'off'} -> {'on' if new else 'off'}"
                )

        if values["unlock_achievements"] and not achievements_available(self.nbt):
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
        n["SpawnX"], n["SpawnY"], n["SpawnZ"] = (
            nbtlib.Int(values["spawn"][0]),
            nbtlib.Int(values["spawn"][1]),
            nbtlib.Int(values["spawn"][2]),
        )
        n["showdaysplayed"] = nbtlib.Byte(1 if values["show_days"] else 0)
        n["showcoordinates"] = nbtlib.Byte(1 if values["show_coords"] else 0)
        n["keepinventory"] = nbtlib.Byte(1 if values["keep_inv"] else 0)

        if values["unlock_achievements"] and not achievements_available(n):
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
            result["achievements"] = app.ach_status_label.cget("text")
            result["preview"] = bool(app.preview_label.cget("image"))
        result["ok"] = result["cards"] > 0 and result.get("photos", 0) > 0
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

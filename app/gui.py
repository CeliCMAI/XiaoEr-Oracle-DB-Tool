"""
XiaoEr Oracle Docker DB Tool - main graphical interface (v2).

Built with Tkinter / ttk. Every Docker, SQL*Plus, expdp and impdp call runs on a
background thread; results come back to the Tk main thread through a queue, so
widgets are only ever touched from one thread.

Tabs: Dashboard, Backup, Restore, Profiles, Settings, Logs.
"""

import os
import subprocess
import sys
import queue
import threading
import traceback
from pathlib import Path
import datetime
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk, messagebox, filedialog

from app.branding import APP_NAME, APP_VERSION, APP_TAGLINE, WATERMARK, LOGO_PNG, BACKGROUND_PNG
from app.config_manager import ConfigManager
from app.profile_manager import ProfileManager
from app.docker_manager import DockerManager
from app.oracle_manager import OracleManager
from app.backup_manager import BackupManager
from app.restore_manager import RestoreManager
from app.logger import logger
from app.utils import sanitize_windows_path, format_bytes, get_resource_dir

# ---------------------------------------------------------------------------
# Palette and typography
# ---------------------------------------------------------------------------
FONT = "Segoe UI"
FONT_DISPLAY = "Segoe UI"
ICON_FONT = "Segoe MDL2 Assets"
MONO = "Consolas"
from app import theme as T

BG = CARD = BAR = BORDER = PRIMARY = PRIMARY_DARK = SUCCESS = WARNING = DANGER = TEXT = MUTED = FOOTER_BG = None
LEVEL_COLORS = {}


def _refresh_palette():
    """Re-read the colour aliases from the active theme mode."""
    global BG, CARD, BAR, BORDER, PRIMARY, PRIMARY_DARK, SUCCESS, WARNING, DANGER, TEXT, MUTED, FOOTER_BG
    global LEVEL_COLORS
    BG = T.BG                 # page
    CARD = T.CARD             # glass card
    BAR = T.BAR               # header and footer bars
    BORDER = T.CARD_EDGE      # card rim
    PRIMARY = T.ACCENT        # primary action
    PRIMARY_DARK = T.ACCENT_HOVER
    SUCCESS = T.SUCCESS_TEXT  # text colour for success words
    WARNING = T.WARNING_TEXT
    DANGER = T.ERROR_TEXT
    TEXT = T.TEXT
    MUTED = T.MUTED
    FOOTER_BG = T.BAR
    LEVEL_COLORS = {"info": TEXT, "success": T.SUCCESS_TEXT, "warning": T.WARNING_TEXT, "error": T.ERROR_TEXT}


_refresh_palette()


# Restore strategies offered in the confirmation dialog
STRATEGY_FORM = "FORM"
STRATEGY_DROP_RESTORE = "DROP_AND_RESTORE"
STRATEGY_REPLACE = "REPLACE"
STRATEGY_APPEND = "APPEND"
STRATEGY_DROP_ONLY = "DROP_ONLY"
DESTRUCTIVE_STRATEGIES = (STRATEGY_DROP_RESTORE, STRATEGY_DROP_ONLY)

TABLE_EXISTS_OPTIONS = ["DEFAULT", "REPLACE", "APPEND", "TRUNCATE", "SKIP"]

# Sidebar groups: (tab index, title, Segoe MDL2 icon)
NAV_GROUPS = [
    ("WORKSPACE", [(0, "Dashboard", "\uE80F"), (3, "Profiles", "\uE716")]),
    ("OPERATIONS", [(1, "Backup", "\uE74E"), (2, "Restore", "\uE7A7")]),
    ("SYSTEM", [(4, "Settings", "\uE713"), (5, "Logs", "\uE8FD")]),
]
TAB_TITLES = {0: "Dashboard", 1: "Backup", 2: "Restore", 3: "Profiles", 4: "Settings", 5: "Logs"}
SEARCH_HINT = "Search pages and profiles"


def _open_in_file_manager(folder: Path):
    """Open a folder in Explorer (Windows) or Finder (macOS)."""
    if sys.platform == "win32":
        os.startfile(str(folder))
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(folder)])
    else:
        subprocess.Popen(["xdg-open", str(folder)])


class ProfileForm:
    """
    A profile editor. Each tab that edits profiles owns its own instance, so the
    Profiles tab and the Settings tab can never share or overwrite each other's values.
    """

    FIELDS = [
        ("name", "Profile name"),
        ("container", "Docker container"),
        ("service", "Oracle service / SID"),
        ("username", "Oracle username"),
        ("password", "Oracle password"),
        ("port", "Oracle port"),
        ("win_dump", "Windows dump folder"),
        ("ctr_dump", "Container dump folder"),
        ("docker_path", "Docker executable"),
    ]

    def __init__(self, gui: "OracleDBToolGUI", parent: ttk.Frame, name_editable: bool = True, start_row: int = 1):
        self.gui = gui
        self.vars = {key: tk.StringVar() for key, _ in self.FIELDS}
        self.entries = {}
        self.show_pwd = tk.BooleanVar(value=False)

        for row, (key, label) in enumerate(self.FIELDS, start=start_row):
            ttk.Label(parent, text=label, style="CardText.TLabel").grid(
                row=row, column=0, sticky="w", pady=5, padx=(0, 14))
            entry = ttk.Entry(parent, textvariable=self.vars[key], width=40)
            entry.grid(row=row, column=1, sticky="ew", pady=5)
            self.entries[key] = entry

            if key == "password":
                entry.configure(show="*")
                ttk.Checkbutton(parent, text="Show", variable=self.show_pwd,
                                style="Card.TCheckbutton", command=self._toggle_password
                                ).grid(row=row, column=2, sticky="w", padx=(8, 0))
            if key == "win_dump":
                ttk.Button(parent, text="Browse…", command=self._browse
                           ).grid(row=row, column=2, sticky="w", padx=(8, 0))

        if not name_editable:
            self.entries["name"].state(["readonly"])

        actions = ttk.Frame(parent, style="CardInner.TFrame")
        actions.grid(row=start_row + len(self.FIELDS), column=0, columnspan=3, sticky="w", pady=(16, 0))
        gui.btn(actions, "Save profile", lambda: gui.save_form(self), "Primary.TButton")
        gui.btn(actions, "Test connection", lambda: gui.test_oracle_for_form(self))
        gui.btn(actions, "Check mount", lambda: gui.check_mount_for_form(self))

        parent.columnconfigure(1, weight=1)

    def load(self, name: str, data: dict):
        self.vars["name"].set(name)
        self.vars["container"].set(data.get("container", ""))
        self.vars["service"].set(data.get("service", ""))
        self.vars["username"].set(data.get("username", ""))
        self.vars["password"].set(data.get("password", ""))
        self.vars["port"].set(str(data.get("port", 1521)))
        self.vars["win_dump"].set(data.get("windows_dump_path", ""))
        self.vars["ctr_dump"].set(data.get("container_dump_path", ""))
        self.vars["docker_path"].set(data.get("docker_path", "docker"))

    def _toggle_password(self):
        self.entries["password"].configure(show="" if self.show_pwd.get() else "*")

    def _browse(self):
        current = self.vars["win_dump"].get().strip()
        initial = current if os.path.exists(current) else (
            "C:\\" if sys.platform == "win32" else str(Path.home()))
        folder = filedialog.askdirectory(parent=self.gui.root, title="Select Windows dump folder", initialdir=initial)
        if folder:
            self.vars["win_dump"].set(folder)


class OracleDBToolGUI:
    """Main application window."""

    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title(f"{APP_NAME}  v{APP_VERSION}")
        self.root.geometry("1180x860")
        self.root.minsize(1060, 760)

        # Core managers (unchanged functionality)
        self.config_mgr = ConfigManager()
        self.profile_mgr = ProfileManager(self.config_mgr)
        self.docker_mgr = DockerManager()
        self.oracle_mgr = OracleManager(self.docker_mgr)
        self.backup_mgr = BackupManager(self.docker_mgr, self.oracle_mgr, self.config_mgr)
        self.restore_mgr = RestoreManager(self.docker_mgr, self.oracle_mgr, self.config_mgr)

        # Main-thread task plumbing
        self.ui_queue: "queue.Queue" = queue.Queue()
        self.is_busy = False
        self._action_buttons = []
        self._refresh_pending = False
        self._dmp_cache = []
        self._selected_dmp_path = None
        self._logo = None

        self.theme_mode = self._saved_theme()
        T.apply(self.theme_mode)
        _refresh_palette()

        self._pick_fonts()
        self._load_logo()
        self._build_ui()

        logger.subscribe(self._on_log_received)
        self.profile_mgr.register_change_listener(self._on_profile_changed)

        self._process_ui_queue()
        self.root.after(500, self._async_refresh_status)

    # =========================================================================
    # THEME
    # =========================================================================
    def _saved_theme(self) -> str:
        mode = self.config_mgr.data.get("theme", T.DEFAULT_MODE)
        return mode if mode in T.PALETTES else T.DEFAULT_MODE

    def _build_ui(self):
        """Build every widget for the active theme. Runs at start-up and again after a theme switch."""
        self._action_buttons = []
        self._setup_styles()
        self._build_header()
        self._build_footer()   # pack the footer before the notebook so it always stays visible
        self._build_notebook()
        self._load_active_profile_into_ui()
        self._render_logs()

    def _rebuild_ui(self):
        """Destroy and rebuild the window so every widget picks up the new palette."""
        index = self.notebook.index("current") if hasattr(self, "notebook") else 0
        for child in self.root.winfo_children():
            child.destroy()
        self._build_ui()
        self.notebook.select(index)
        self._refresh_nav(index)
        self.root.after(100, self._async_refresh_status)

    def _theme_button_text(self) -> str:
        return "Light mode" if self.theme_mode == "dark" else "Dark mode"

    def _toggle_theme(self):
        if self.is_busy:
            self._set_status("Wait for the running task to finish before switching theme.", "warning")
            return
        new_mode = "dark" if self.theme_mode == "light" else "light"
        self.theme_mode = new_mode
        T.apply(new_mode)
        _refresh_palette()
        self.config_mgr.data["theme"] = new_mode
        self.config_mgr.save()
        self._rebuild_ui()
        self._set_status(f"Switched to {new_mode} mode.", "success")

    def _setup_styles(self):
        self.style = ttk.Style(self.root)
        try:
            self.style.theme_use("clam")
        except tk.TclError:
            pass
        self.root.configure(bg=BG)
        s = self.style

        # Base
        s.configure(".", font=(FONT, 9), background=BG, foreground=TEXT, bordercolor=BORDER,
                    focuscolor=T.ACCENT_TEXT, troughcolor=T.WELL, insertcolor=TEXT,
                    lightcolor=T.EDGE, darkcolor=T.WELL)
        s.configure("TFrame", background=BG)
        # The sidebar replaces the tab strip; pages are switched by the sidebar
        s.layout("TNotebook.Tab", [])
        s.configure("TPanedwindow", background=BG)

        # Glass cards: opaque pre-composited pane with a rim
        s.configure("Card.TFrame", background=CARD, bordercolor=BORDER, relief="solid", borderwidth=1)
        s.configure("CardInner.TFrame", background=CARD, relief="flat", borderwidth=0)
        s.configure("CardText.TLabel", background=CARD, foreground=TEXT, font=(FONT, 9))
        s.configure("CardMuted.TLabel", background=CARD, foreground=MUTED, font=(FONT, 8))
        s.configure("CardTitle.TLabel", background=CARD, foreground=MUTED, font=(FONT, 8, "bold"))
        s.configure("CardHead.TLabel", background=CARD, foreground=TEXT, font=(FONT, 11, "bold"))
        s.configure("CardValue.TLabel", background=CARD, foreground=TEXT, font=(FONT_DISPLAY, 20, "bold"))
        s.configure("CardBody.TLabel", background=CARD, foreground=TEXT, font=(FONT, 10, "bold"))
        s.configure("Card.TCheckbutton", background=CARD, foreground=TEXT, font=(FONT, 9),
                    indicatorbackground=T.FIELD_BG, indicatorforeground=T.ACCENT_TEXT)
        s.map("Card.TCheckbutton", background=[("active", CARD)])
        s.configure("Card.TRadiobutton", background=CARD, foreground=TEXT, font=(FONT, 9),
                    indicatorbackground=T.FIELD_BG, indicatorforeground=T.ACCENT_TEXT)
        s.map("Card.TRadiobutton", background=[("active", CARD)])

        # Page-level text (sits on the page backdrop)
        s.configure("Section.TLabel", background=BG, foreground=TEXT, font=(FONT, 13, "bold"))
        s.configure("Muted.TLabel", background=BG, foreground=MUTED, font=(FONT, 9))
        s.configure("Display.TLabel", background=BG, foreground=TEXT, font=(FONT_DISPLAY, 20, "bold"))

        # Header and footer bars
        s.configure("Header.TFrame", background=BAR)
        s.configure("HeaderTitle.TLabel", background=BAR, foreground=TEXT, font=(FONT, 15, "bold"))
        s.configure("HeaderSub.TLabel", background=BAR, foreground=MUTED, font=(FONT, 9))
        s.configure("HeaderKey.TLabel", background=BAR, foreground=MUTED, font=(FONT, 8, "bold"))
        s.configure("Footer.TFrame", background=BAR)
        s.configure("Footer.TLabel", background=BAR, foreground=MUTED, font=(FONT, 9))
        s.configure("Watermark.TLabel", background=BAR, foreground=T.ACCENT_TEXT, font=(FONT, 9, "italic"))

        # Buttons: one primary per group, ghost for the rest, red only for destructive
        raised = T.RAISED
        s.configure("TButton", padding=(12, 6), font=(FONT, 9), background=raised, foreground=TEXT,
                    bordercolor=BORDER, focusthickness=0)
        s.map("TButton",
              background=[("disabled", T.FIELD_BG), ("pressed", T.TABLE_HEAD), ("active", T.TABLE_HEAD)],
              foreground=[("disabled", T.FAINT)])
        s.configure("Primary.TButton", font=(FONT, 9, "bold"), background=T.ACCENT, foreground="#ffffff",
                    bordercolor=T.ACCENT, padding=(16, 7))
        s.map("Primary.TButton",
              background=[("disabled", T.RAISED), ("pressed", T.ACCENT_HOVER), ("active", T.ACCENT_HOVER)],
              foreground=[("disabled", T.FAINT)])
        s.configure("Danger.TButton", font=(FONT, 9, "bold"), background=T.ERROR_SOFT, foreground=T.ERROR_TEXT,
                    bordercolor=T.ERROR_TEXT)
        s.map("Danger.TButton",
              background=[("disabled", T.RAISED), ("active", T.ERROR_TEXT), ("pressed", T.ERROR_TEXT)],
              foreground=[("disabled", T.FAINT), ("active", "#ffffff")])
        s.configure("DangerSolid.TButton", font=(FONT, 9, "bold"), background=T.ERROR, foreground="#ffffff",
                    bordercolor=T.ERROR, padding=(16, 7))
        s.map("DangerSolid.TButton",
              background=[("disabled", T.RAISED), ("pressed", "#991b1b"), ("active", "#b91c1c")],
              foreground=[("disabled", T.FAINT)])
        s.configure("Header.TButton", background=T.RAISED, foreground=TEXT, bordercolor=BORDER)
        s.map("Header.TButton", background=[("pressed", T.TABLE_HEAD), ("active", T.TABLE_HEAD)])

        # Notebook: selected tab is the glass pane, others recede
        s.configure("TNotebook", background=BG, borderwidth=0, tabmargins=(0, 8, 0, 0))
        s.configure("TNotebook.Tab", font=(FONT, 10, "bold"), padding=(18, 9), background=BAR, foreground=MUTED,
                    bordercolor=BAR)
        s.map("TNotebook.Tab",
              background=[("selected", CARD), ("active", T.TABLE_HEAD)],
              foreground=[("selected", T.ACCENT_TEXT), ("active", TEXT)])

        # Inputs sit in sunken wells
        s.configure("TEntry", padding=4, fieldbackground=T.FIELD_BG, foreground=TEXT, bordercolor=BORDER,
                    insertcolor=TEXT)
        s.map("TEntry", bordercolor=[("focus", T.ACCENT)])
        s.configure("TCombobox", padding=3, fieldbackground=T.FIELD_BG, foreground=TEXT, background=raised,
                    arrowcolor=TEXT, bordercolor=BORDER)
        s.map("TCombobox", fieldbackground=[("readonly", T.FIELD_BG)], bordercolor=[("focus", T.ACCENT)])

        # Tables
        s.configure("Treeview", font=(FONT, 9), rowheight=26, background=CARD, fieldbackground=CARD,
                    foreground=TEXT, bordercolor=BORDER)
        s.configure("Treeview.Heading", font=(FONT, 9, "bold"), background=T.TABLE_HEAD, foreground=MUTED,
                    relief="flat", bordercolor=BORDER)
        s.map("Treeview", background=[("selected", T.ACCENT_SOFT)], foreground=[("selected", TEXT)])

        # Progress and scrollbars
        s.configure("Horizontal.TProgressbar", background=T.ACCENT, troughcolor=T.WELL,
                    bordercolor=T.WELL, lightcolor=T.ACCENT, darkcolor=T.ACCENT)
        s.configure("Vertical.TScrollbar", background=raised, troughcolor=CARD, bordercolor=CARD,
                    arrowcolor=MUTED)
        s.map("Vertical.TScrollbar", background=[("active", T.TABLE_HEAD)])

    def _load_logo(self):
        path = get_resource_dir() / LOGO_PNG
        try:
            img = tk.PhotoImage(file=str(path))
            factor = max(1, img.width() // 44)
            self._logo = img.subsample(factor, factor)
        except Exception:
            self._logo = None

    # =========================================================================
    # HELPERS
    # =========================================================================
    def _card(self, parent, padding=(16, 14)) -> ttk.Frame:
        return ttk.Frame(parent, style="Card.TFrame", padding=padding)

    def btn(self, parent, text, command, style="TButton", action=True, **pack_kw):
        """Create a button. Action buttons are disabled while a background task runs."""
        button = ttk.Button(parent, text=text, command=command, style=style)
        if pack_kw:
            button.pack(**pack_kw)
        else:
            button.pack(side="left", padx=(0, 8))
        if action:
            self._action_buttons.append(button)
        return button

    def _set_status(self, text: str, level: str = "info"):
        self.lbl_status.config(text=text, foreground=LEVEL_COLORS.get(level, TEXT))

    def _set_banner(self, label: ttk.Label, text: str, level: str = "info"):
        label.config(text=text, foreground=LEVEL_COLORS.get(level, TEXT))

    def post(self, func, *args):
        """Thread-safe: schedule func(*args) to run on the Tk main thread."""
        self.ui_queue.put((func, args))

    def _process_ui_queue(self):
        processed = 0
        try:
            while processed < 300:
                func, args = self.ui_queue.get_nowait()
                processed += 1
                try:
                    func(*args)
                except Exception as e:
                    logger.error(f"UI callback error: {e}\n{traceback.format_exc()}")
        except queue.Empty:
            pass
        self.root.after(80, self._process_ui_queue)

    def _set_busy(self, busy: bool, message: str = ""):
        self.is_busy = busy
        state = ["disabled"] if busy else ["!disabled"]
        for button in self._action_buttons:
            button.state(state)
        if busy:
            self.busy_bar.pack(side="right", padx=(0, 10), before=self.lbl_status_profile)
            self.busy_bar.start(12)
            self._set_status(message or "Working…", "info")
        else:
            self.busy_bar.stop()
            self.busy_bar.pack_forget()

    def _run_task(self, label: str, func, on_done=None) -> bool:
        """
        Run func() on a worker thread, then call on_done(result) on the main thread.
        Exceptions are logged and reported; the busy state is always cleared.
        """
        if self.is_busy:
            self._set_status("Another task is running. Please wait.", "warning")
            return False
        self._set_busy(True, label)

        def runner():
            result, error = None, None
            try:
                result = func()
            except Exception as e:  # noqa: BLE001 - reported to the user below
                error = e
                logger.error(f"{label} failed: {e}\n{traceback.format_exc()}")
            self.post(self._finish_task, label, result, error, on_done)

        threading.Thread(target=runner, daemon=True).start()
        return True

    def _finish_task(self, label, result, error, on_done):
        self._set_busy(False)
        if error is not None:
            self._set_status(f"{label} failed.", "error")
            messagebox.showerror("Operation failed", f"{label} failed:\n\n{error}", parent=self.root)
        elif on_done:
            on_done(result)

        if self._refresh_pending and not self.is_busy:
            self._refresh_pending = False
            self._async_refresh_status()

    def _dialog(self, title: str, width: int, height: int) -> tk.Toplevel:
        dlg = tk.Toplevel(self.root)
        dlg.title(title)
        dlg.configure(bg=BG)
        dlg.transient(self.root)
        dlg.resizable(False, False)
        x = max(40, self.root.winfo_rootx() + (self.root.winfo_width() - width) // 2)
        y = max(40, self.root.winfo_rooty() + (self.root.winfo_height() - height) // 3)
        dlg.geometry(f"{width}x{height}+{x}+{y}")
        dlg.bind("<Escape>", lambda _e: dlg.destroy())
        dlg.grab_set()
        return dlg

    # =========================================================================
    # HEADER / FOOTER / NOTEBOOK
    # =========================================================================
    def _pick_fonts(self):
        """Prefer Windows 11's clean variable faces (close to Inter); fall back to Segoe UI."""
        global FONT, FONT_DISPLAY
        families = set(tkfont.families(self.root))
        if "Segoe UI Variable Text" in families:
            FONT = "Segoe UI Variable Text"
        if "Segoe UI Variable Display" in families:
            FONT_DISPLAY = "Segoe UI Variable Display"

    def _load_sidebar_art(self):
        """Crop the background art for the sidebar: left half in light mode, right half in dark mode."""
        self._sidebar_art = None
        try:
            src = tk.PhotoImage(file=str(get_resource_dir() / BACKGROUND_PNG))
            half = src.width() // 2
            x0 = 0 if self.theme_mode == "light" else half
            art = tk.PhotoImage()
            art.tk.call(art, "copy", src, "-from", x0, 0, x0 + half, src.height(), "-zoom", 2)
            self._sidebar_art = art
        except Exception:
            self._sidebar_art = None

    def _build_header(self):
        # Sidebar, full height on the left: a canvas so the background art shows behind the nav
        self._build_sidebar()

        # Main column: top bar, footer, then the pages
        self.main = ttk.Frame(self.root)
        self.main.pack(side="left", fill="both", expand=True)

        # Top bar
        bar = tk.Frame(self.main, bg=T.BAR, height=64)
        bar.pack(fill="x", side="top")
        bar.pack_propagate(False)
        self.crumb = tk.Label(bar, text="", font=(FONT, 10), bg=T.BAR, fg=T.MUTED)
        self.crumb.pack(side="left", padx=(24, 18))

        # Right-hand group is packed first so it keeps its space
        self.btn(bar, "+  New profile", self._on_new_profile_dialog, "Primary.TButton",
                 action=False, side="right", padx=(8, 22))
        self.btn_theme = self.btn(bar, self._theme_button_text(), self._toggle_theme, "TButton",
                                  action=False, side="right", padx=(8, 0))
        self.profile_var = tk.StringVar()
        self.profile_combo = ttk.Combobox(bar, textvariable=self.profile_var, state="readonly", width=16)
        self.profile_combo.pack(side="right", padx=(8, 0))
        self.profile_combo.bind("<<ComboboxSelected>>", self._on_profile_selected)
        pill = tk.Frame(bar, bg=T.BAR)
        pill.pack(side="right", padx=(8, 0))
        self.status_dot = tk.Label(pill, text="\u25cf", font=(FONT, 10), bg=T.BAR, fg=T.MUTED)
        self.status_dot.pack(side="left", padx=(0, 6))
        self.status_text = tk.Label(pill, text="Checking Docker", font=(FONT, 9), bg=T.BAR, fg=T.TEXT)
        self.status_text.pack(side="left")

        # Search (Ctrl+K): jumps to a page or switches to a profile
        search = tk.Frame(bar, bg=T.FIELD_BG, highlightthickness=1, highlightbackground=T.EDGE)
        search.pack(side="left", pady=14)
        tk.Label(search, text="\uE721", font=(ICON_FONT, 10), bg=T.FIELD_BG, fg=T.MUTED
                 ).pack(side="left", padx=(10, 6))
        self.search_entry = tk.Entry(search, width=36, relief="flat", bg=T.FIELD_BG, fg=T.MUTED,
                                     insertbackground=T.TEXT, font=(FONT, 10), highlightthickness=0, bd=0)
        self.search_entry.pack(side="left", ipady=6)
        tk.Label(search, text="Ctrl K", font=(FONT, 8), bg=T.FIELD_BG, fg=T.MUTED).pack(side="left", padx=10)
        self._search_hint_on()
        self.search_entry.bind("<FocusIn>", self._search_focus_in)
        self.search_entry.bind("<FocusOut>", self._search_focus_out)
        self.search_entry.bind("<Return>", self._on_search)
        self.root.bind_all("<Control-k>", lambda _e: (self.search_entry.focus_set(), "break")[1])

    def _build_sidebar(self):
        """Sidebar canvas: background art, brand, and the nav drawn as canvas items."""
        self._load_sidebar_art()
        c = tk.Canvas(self.root, width=248, bg=T.SIDE, highlightthickness=0, bd=0)
        c.pack(side="left", fill="y")
        self.sidebar = c
        if self._sidebar_art is not None:
            c.create_image(0, 0, image=self._sidebar_art, anchor="nw")

        x, y = 18, 22
        text_x = x
        if self._logo is not None:
            c.create_image(x, y, image=self._logo, anchor="nw")
            text_x = x + self._logo.width() + 12
        c.create_text(text_x, y + 2, text="XiaoEr", font=(FONT_DISPLAY, 14, "bold"), fill=T.TEXT, anchor="nw")
        c.create_text(text_x, y + 28, text="Oracle DB Tool", font=(FONT, 9), fill=T.TEXT, anchor="nw")

        self.nav_items = {}
        y = 120
        for group, items in NAV_GROUPS:
            c.create_text(22, y, text=group, font=(FONT, 8, "bold"), fill=T.TEXT, anchor="w")
            y += 26
            for idx, title, glyph in items:
                self._nav_item(idx, title, glyph, y)
                y += 40
            y += 10

    def _nav_item(self, idx, title, glyph, y):
        c = self.sidebar
        rect = c.create_polygon(self._rounded_points(12, y, 236, y + 34, 12), smooth=True,
                                fill="", outline="")
        icon = c.create_text(34, y + 17, text=glyph, font=(ICON_FONT, 11), fill=T.MUTED, anchor="center")
        text = c.create_text(60, y + 17, text=title, font=(FONT, 10, "bold"), fill=T.MUTED, anchor="w")
        tag = f"nav{idx}"
        for item in (rect, icon, text):
            c.addtag_withtag(tag, item)
        c.tag_bind(tag, "<Button-1>", lambda _e, i=idx: self._navigate(i))
        c.tag_bind(tag, "<Enter>", lambda _e: c.configure(cursor="hand2"))
        c.tag_bind(tag, "<Leave>", lambda _e: c.configure(cursor=""))
        self.nav_items[idx] = (rect, icon, text)

    def _navigate(self, idx):
        self.notebook.select(idx)
        self._refresh_nav(idx)

    def _on_tab_changed(self, _event=None):
        self._refresh_nav(self.notebook.index("current"))

    def _refresh_nav(self, idx):
        c = self.sidebar
        for key, (rect, icon, text) in self.nav_items.items():
            if key == idx:
                c.itemconfigure(rect, fill=T.ACCENT, outline="")
                fg = "#ffffff"
            else:
                c.itemconfigure(rect, fill="", outline="")
                fg = T.TEXT
            c.itemconfigure(icon, fill=fg)
            c.itemconfigure(text, fill=fg)
        group = ""
        for name, items in NAV_GROUPS:
            if any(i == idx for i, _t, _g in items):
                group = name.title()
        self.crumb.config(text=f"{group}   \u203a   {TAB_TITLES.get(idx, '')}")

    def _search_hint_on(self):
        self.search_entry.delete(0, "end")
        self.search_entry.insert(0, SEARCH_HINT)
        self.search_entry.config(fg=MUTED)

    def _search_focus_in(self, _event=None):
        if self.search_entry.get() == SEARCH_HINT:
            self.search_entry.delete(0, "end")
            self.search_entry.config(fg=T.TEXT)

    def _search_focus_out(self, _event=None):
        if not self.search_entry.get().strip():
            self._search_hint_on()

    def _on_search(self, _event=None):
        query = self.search_entry.get().strip()
        if not query or query == SEARCH_HINT:
            return
        q = query.lower()
        for idx, title in TAB_TITLES.items():
            if q in title.lower():
                self._navigate(idx)
                break
        else:
            for name in self.profile_mgr.get_profile_names():
                if q in name.lower():
                    self.profile_mgr.switch_profile(name)
                    break
            else:
                self._set_status(f"No page or profile matches '{query}'.", "warning")
                return
        self.search_entry.delete(0, "end")
        self._search_hint_on()
        self.root.focus_set()

    def _set_pill(self, state: str, text: str):
        colour = {"ok": T.SUCCESS_TEXT, "bad": T.ERROR_TEXT}.get(state, T.MUTED)
        self.status_dot.config(fg=colour)
        self.status_text.config(text=text)

    def _build_footer(self):
        footer = ttk.Frame(self.main, style="Footer.TFrame", padding=(14, 6))
        footer.pack(fill="x", side="bottom")

        self.lbl_watermark = ttk.Label(footer, text=WATERMARK, style="Watermark.TLabel")
        self.lbl_watermark.pack(side="right")
        ttk.Label(footer, text="   •   ", style="Footer.TLabel").pack(side="right")
        self.lbl_status_profile = ttk.Label(footer, text="", style="Footer.TLabel", font=(FONT, 9, "bold"))
        self.lbl_status_profile.pack(side="right")

        self.busy_bar = ttk.Progressbar(footer, mode="indeterminate", length=120)

        self.lbl_status = ttk.Label(footer, text="Ready", style="Footer.TLabel")
        self.lbl_status.pack(side="left", fill="x", expand=True)

    def _build_notebook(self):
        self.notebook = ttk.Notebook(self.main)
        self.notebook.pack(fill="both", expand=True, padx=24, pady=(16, 0))
        self.notebook.bind("<<NotebookTabChanged>>", self._on_tab_changed)

        self.tab_dashboard = ttk.Frame(self.notebook, padding=14)
        self.tab_backup = ttk.Frame(self.notebook, padding=14)
        self.tab_restore = ttk.Frame(self.notebook, padding=14)
        self.tab_profiles = ttk.Frame(self.notebook, padding=14)
        self.tab_settings = ttk.Frame(self.notebook, padding=14)
        self.tab_logs = ttk.Frame(self.notebook, padding=14)

        self.notebook.add(self.tab_dashboard, text="Dashboard")
        self.notebook.add(self.tab_backup, text="Backup")
        self.notebook.add(self.tab_restore, text="Restore")
        self.notebook.add(self.tab_profiles, text="Profiles")
        self.notebook.add(self.tab_settings, text="Settings")
        self.notebook.add(self.tab_logs, text="Logs")

        self._build_dashboard_tab()
        self._build_backup_tab()
        self._build_restore_tab()
        self._build_profiles_tab()
        self._build_settings_tab()
        self._build_logs_tab()
        self._refresh_nav(0)

    # =========================================================================
    # TAB 1: DASHBOARD
    # =========================================================================
    def _build_dashboard_tab(self):
        tab = self.tab_dashboard
        ttk.Label(tab, text="Welcome to your database studio", style="Display.TLabel").pack(anchor="w")
        ttk.Label(tab, text="Everything below is measured from the active profile and this computer.",
                  style="Muted.TLabel").pack(anchor="w", pady=(4, 14))

        # Applications: category filter plus a grid of app tiles
        apps = self._card(tab, padding=(18, 14))
        apps.pack(fill="x")
        head = ttk.Frame(apps, style="CardInner.TFrame")
        head.pack(fill="x")
        tk.Label(head, text="\uE71D", font=(ICON_FONT, 14), bg=CARD, fg=T.ACCENT_TEXT).pack(side="left", padx=(0, 10))
        ttk.Label(head, text="Applications", style="CardHead.TLabel").pack(side="left")

        self.app_filter = tk.StringVar(value="All")
        cats = ttk.Frame(apps, style="CardInner.TFrame")
        cats.pack(fill="x", pady=(12, 12))
        self._cat_buttons = {}
        for cat in ("All", "Workspace", "Operations", "Tools", "System"):
            b = ttk.Button(cats, text=cat, command=lambda c=cat: self._filter_apps(c))
            b.pack(side="left", fill="x", expand=True, padx=4)
            self._cat_buttons[cat] = b

        self.app_grid = ttk.Frame(apps, style="CardInner.TFrame")
        self.app_grid.pack(fill="x")
        self._filter_apps("All")

        # Stat strip
        kpis = ttk.Frame(tab)
        kpis.pack(fill="x", pady=(14, 0))
        for i in range(5):
            kpis.columnconfigure(i, weight=1, uniform="kpi")
        self.lbl_card_docker, self.lbl_card_docker_detail = self._kpi_card(
            kpis, 0, "DOCKER ENGINE", "\uE968", T.ACCENT, "CHECKING", "Status checking")
        self.lbl_card_container, self.lbl_card_container_detail = self._kpi_card(
            kpis, 1, "CONTAINER", "\uE753", T.SECONDARY, "CHECKING", "Status checking")
        self.lbl_card_oracle, self.lbl_card_oracle_detail = self._kpi_card(
            kpis, 2, "ORACLE DATABASE", "\uE8F1", T.SUCCESS, "CHECKING", "Status checking")
        self.lbl_card_dumps, self.lbl_card_dumps_detail = self._kpi_card(
            kpis, 3, "DUMP FILES", "\uE8B2", T.WARNING, "\u2014", "Not listed yet")
        self.lbl_card_last_backup, self.lbl_card_last_restore = self._kpi_card(
            kpis, 4, "LAST BACKUP", "\uE81C", T.ACCENT, "Never", "Last restore: Never")

        row = ttk.Frame(tab)
        row.pack(fill="both", expand=True, pady=(14, 0))
        row.columnconfigure(0, weight=3, uniform="pan")
        row.columnconfigure(1, weight=2, uniform="pan")

        overview = self._card(row, padding=(18, 16))
        overview.grid(row=0, column=0, sticky="nsew", padx=6)
        ttk.Label(overview, text="Active configuration", style="CardHead.TLabel").pack(anchor="w", pady=(0, 8))
        self.overview_text = tk.Text(overview, height=9, bg=CARD, fg=TEXT, font=(MONO, 10), wrap="word",
                                     relief="flat", borderwidth=0, padx=4, pady=4)
        self.overview_text.pack(fill="both", expand=True)
        self.overview_text.config(state="disabled")

        check = self._card(row, padding=(18, 16))
        check.grid(row=0, column=1, sticky="nsew", padx=6)
        ttk.Label(check, text="Status check", style="CardHead.TLabel").pack(anchor="w")
        ttk.Label(check, text="Re-checks Docker, the container, Oracle and the bind mount for the active profile.",
                  style="CardMuted.TLabel", wraplength=260, justify="left").pack(anchor="w", pady=(6, 14))
        self.btn(check, "Refresh status", self._async_refresh_status, "Primary.TButton")
        self.lbl_last_checked = ttk.Label(check, text="Last checked: never", style="CardMuted.TLabel")
        self.lbl_last_checked.pack(anchor="w", pady=(12, 0))

    def _app_entries(self):
        """(category, title, glyph, tile colour, command) for each app tile on the dashboard."""
        return [
            ("Workspace", "New profile", "\uE710", T.ACCENT, self._on_new_profile_dialog),
            ("Workspace", "Profiles", "\uE716", T.SECONDARY, lambda: self._navigate(3)),
            ("Operations", "Start backup", "\uE898", T.SUCCESS, lambda: self._navigate(1)),
            ("Operations", "Restore database", "\uE896", T.WARNING, lambda: self._navigate(2)),
            ("Tools", "Test Docker", "\uE968", T.SECONDARY, self._async_test_docker),
            ("Tools", "Test Oracle", "\uE8F1", T.SUCCESS, self._async_test_oracle),
            ("Tools", "Check mount", "\uE8B7", T.WARNING, self._async_check_mount),
            ("Tools", "Refresh status", "\uE72C", T.ACCENT, self._async_refresh_status),
            ("System", "Settings", "\uE713", "#4b5563", lambda: self._navigate(4)),
            ("System", "Logs", "\uE8FD", "#4b5563", lambda: self._navigate(5)),
        ]

    def _filter_apps(self, category: str):
        """Show the app tiles for one category ('All' shows every tile)."""
        self.app_filter.set(category)
        for cat, b in self._cat_buttons.items():
            b.configure(style="Primary.TButton" if cat == category else "TButton")
        for child in self.app_grid.winfo_children():
            child.destroy()
        entries = [e for e in self._app_entries() if category == "All" or e[0] == category]
        columns = 5
        for c in range(columns):
            self.app_grid.columnconfigure(c, weight=1, uniform="app")
        for i, (_cat, title, glyph, color, command) in enumerate(entries):
            self._app_tile(self.app_grid, i // columns, i % columns, glyph, title, color, command)

    @staticmethod
    def _rounded_points(x0, y0, x1, y1, r):
        """Polygon points for a rounded rectangle (use with smooth=True)."""
        import math
        pts = []
        for cx, cy, a0 in ((x1 - r, y0 + r, -90), (x1 - r, y1 - r, 0),
                           (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180)):
            for step in range(0, 91, 15):
                ang = math.radians(a0 + step)
                pts += [cx + r * math.cos(ang), cy + r * math.sin(ang)]
        return pts

    def _app_tile(self, parent, row, col, glyph, title, color, command):
        # macOS-style: a white circular badge holding a coloured symbol
        cw, ch = 150, 128
        cv = tk.Canvas(parent, width=cw, height=ch, bg=CARD, highlightthickness=0, bd=0, cursor="hand2")
        cv.grid(row=row, column=col, padx=8, pady=8)
        x0, y0 = cw / 2 - 36, 10
        icon = cv.create_oval(x0, y0, x0 + 72, y0 + 72, fill=T.BADGE, outline=T.CARD_EDGE, width=1)
        cv.create_text(cw / 2, y0 + 36, text=glyph, font=(ICON_FONT, 22), fill=color)
        cv.create_text(cw / 2, 106, text=title, font=(FONT, 9), fill=TEXT, width=140, justify="center")
        cv.bind("<Enter>", lambda _e: cv.itemconfig(icon, outline=T.ACCENT, width=2))
        cv.bind("<Leave>", lambda _e: cv.itemconfig(icon, outline=T.CARD_EDGE, width=1))
        cv.bind("<Button-1>", lambda _e, c=command: c())

    def _kpi_card(self, parent, col, title, glyph, tile, value, detail):
        card = self._card(parent, padding=(16, 14))
        card.grid(row=0, column=col, sticky="nsew", padx=6)
        head = ttk.Frame(card, style="CardInner.TFrame")
        head.pack(fill="x")
        tk.Label(head, text=glyph, font=(ICON_FONT, 12), bg=tile, fg="#ffffff", width=3).pack(side="left")
        ttk.Label(head, text=title, style="CardTitle.TLabel").pack(side="left", padx=(10, 0))
        value_label = ttk.Label(card, text=value, style="CardValue.TLabel")
        value_label.pack(anchor="w", pady=(14, 2))
        detail_label = ttk.Label(card, text=detail, style="CardMuted.TLabel", wraplength=170, justify="left")
        detail_label.pack(anchor="w")
        return value_label, detail_label

    # =========================================================================
    # TAB 2: BACKUP
    # =========================================================================
    def _build_backup_tab(self):
        tab = self.tab_backup
        ttk.Label(tab, text="Back up database", style="Section.TLabel").pack(anchor="w")
        ttk.Label(tab, text="Data Pump export (expdp) written to the Windows dump folder of the active profile.",
                  style="Muted.TLabel").pack(anchor="w", pady=(0, 12))

        config = self._card(tab)
        config.pack(fill="x")
        ttk.Label(config, text="Backup configuration", style="CardHead.TLabel").grid(
            row=0, column=0, columnspan=3, sticky="w", pady=(0, 10))

        ttk.Label(config, text="Scope", style="CardText.TLabel").grid(row=1, column=0, sticky="w", padx=(0, 14))
        self.backup_mode_var = tk.StringVar(value="FULL")
        scope = ttk.Frame(config, style="CardInner.TFrame")
        scope.grid(row=1, column=1, columnspan=2, sticky="w")
        for text, value in (("Full database", "FULL"), ("Schema(s)", "SCHEMA"), ("Table(s)", "TABLES")):
            ttk.Radiobutton(scope, text=text, value=value, variable=self.backup_mode_var,
                            style="Card.TRadiobutton", command=self._on_backup_mode_change).pack(side="left", padx=(0, 18))

        ttk.Label(config, text="Target names", style="CardText.TLabel").grid(row=2, column=0, sticky="w", pady=6, padx=(0, 14))
        self.backup_target_var = tk.StringVar()
        self.entry_backup_target = ttk.Entry(config, textvariable=self.backup_target_var, width=44, state="disabled")
        self.entry_backup_target.grid(row=2, column=1, sticky="w", pady=6)
        ttk.Label(config, text="Comma-separated, e.g. HR,SCOTT or HR.EMPLOYEES", style="CardMuted.TLabel").grid(
            row=2, column=2, sticky="w", padx=(10, 0))

        ttk.Label(config, text="Filename prefix", style="CardText.TLabel").grid(row=3, column=0, sticky="w", padx=(0, 14))
        self.backup_prefix_var = tk.StringVar(value="ORACLE_BACKUP")
        ttk.Entry(config, textvariable=self.backup_prefix_var, width=30).grid(row=3, column=1, sticky="w")
        ttk.Label(config, text="Creates <PREFIX>_YYYYMMDD_HHMMSS.DMP", style="CardMuted.TLabel").grid(
            row=3, column=2, sticky="w", padx=(10, 0))
        config.columnconfigure(2, weight=1)

        actions = ttk.Frame(tab)
        actions.pack(fill="x", pady=(12, 12))
        self.btn_start_backup = self.btn(actions, "Start database backup", self._async_start_backup, "Primary.TButton")
        self.btn(actions, "Open DMP folder", self._open_windows_dump_folder, action=False)

        progress = self._card(tab)
        progress.pack(fill="x")
        self.lbl_backup_status = ttk.Label(progress, text="Ready to back up.", style="CardBody.TLabel")
        self.lbl_backup_status.pack(anchor="w")
        self.backup_prog_bar = ttk.Progressbar(progress, mode="determinate", maximum=100)
        self.backup_prog_bar.pack(fill="x", pady=8)
        self.lbl_backup_result = ttk.Label(progress, text="", style="CardText.TLabel", wraplength=900, justify="left")
        self.lbl_backup_result.pack(anchor="w")

        existing = self._card(tab)
        existing.pack(fill="both", expand=True, pady=(12, 0))
        ttk.Label(existing, text="Dump files in the Windows dump folder", style="CardHead.TLabel").pack(anchor="w", pady=(0, 8))
        self.backup_tree = self._make_dmp_tree(existing, height=6)

    def _on_backup_mode_change(self):
        state = "disabled" if self.backup_mode_var.get() == "FULL" else "normal"
        self.entry_backup_target.config(state=state)

    # =========================================================================
    # TAB 3: RESTORE
    # =========================================================================
    def _build_restore_tab(self):
        tab = self.tab_restore
        ttk.Label(tab, text="Restore database", style="Section.TLabel").pack(anchor="w")
        ttk.Label(tab, text="Pick a dump file, choose options, then confirm. Destructive actions ask you to type the service name.",
                  style="Muted.TLabel").pack(anchor="w", pady=(0, 12))

        pick = self._card(tab)
        pick.pack(fill="both", expand=True)
        ttk.Label(pick, text="1. Choose a dump file", style="CardHead.TLabel").pack(anchor="w", pady=(0, 8))

        toolbar = ttk.Frame(pick, style="CardInner.TFrame")
        toolbar.pack(fill="x", pady=(0, 8))
        self.btn(toolbar, "Refresh list", self._refresh_dmp_files)
        self.btn(toolbar, "Open DMP folder", self._open_windows_dump_folder, action=False)
        ttk.Label(toolbar, text="Filter", style="CardText.TLabel").pack(side="left", padx=(16, 6))
        self.dmp_filter_var = tk.StringVar()
        self.dmp_filter_var.trace_add("write", lambda *_a: self._render_dmp_lists())
        ttk.Entry(toolbar, textvariable=self.dmp_filter_var, width=24).pack(side="left")

        self.restore_dmp_tree = self._make_dmp_tree(pick, height=5)
        self.restore_dmp_tree.bind("<<TreeviewSelect>>", self._on_dmp_selected)
        self.lbl_selected_dmp = ttk.Label(pick, text="No file selected", style="CardBody.TLabel")
        self.lbl_selected_dmp.pack(anchor="w", pady=(8, 0))

        opts = self._card(tab)
        opts.pack(fill="x", pady=(12, 0))
        ttk.Label(opts, text="2. Restore options", style="CardHead.TLabel").grid(
            row=0, column=0, columnspan=4, sticky="w", pady=(0, 8))

        ttk.Label(opts, text="Restore mode", style="CardText.TLabel").grid(row=1, column=0, sticky="w", padx=(0, 14))
        self.restore_mode_var = tk.StringVar(value="FULL")
        mode_row = ttk.Frame(opts, style="CardInner.TFrame")
        mode_row.grid(row=1, column=1, columnspan=3, sticky="w")
        for text, value in (("Full database", "FULL"), ("Schema(s)", "SCHEMA"), ("Table(s)", "TABLES")):
            ttk.Radiobutton(mode_row, text=text, value=value, variable=self.restore_mode_var,
                            style="Card.TRadiobutton", command=self._on_restore_mode_change).pack(side="left", padx=(0, 18))

        ttk.Label(opts, text="Schemas / tables", style="CardText.TLabel").grid(row=2, column=0, sticky="w", pady=4, padx=(0, 14))
        self.restore_target_var = tk.StringVar()
        self.entry_restore_target = ttk.Entry(opts, textvariable=self.restore_target_var, width=34, state="disabled")
        self.entry_restore_target.grid(row=2, column=1, sticky="w", pady=4)

        ttk.Label(opts, text="REMAP_SCHEMA", style="CardText.TLabel").grid(row=3, column=0, sticky="w", pady=4, padx=(0, 14))
        self.remap_schema_var = tk.StringVar()
        ttk.Entry(opts, textvariable=self.remap_schema_var, width=34).grid(row=3, column=1, sticky="w", pady=4)
        ttk.Label(opts, text="OLD_SCHEMA:NEW_SCHEMA", style="CardMuted.TLabel").grid(row=3, column=2, sticky="w", padx=(10, 0))

        ttk.Label(opts, text="REMAP_TABLESPACE", style="CardText.TLabel").grid(row=4, column=0, sticky="w", pady=4, padx=(0, 14))
        self.remap_tbs_var = tk.StringVar()
        ttk.Entry(opts, textvariable=self.remap_tbs_var, width=34).grid(row=4, column=1, sticky="w", pady=4)
        ttk.Label(opts, text="OLD_TBS:NEW_TBS", style="CardMuted.TLabel").grid(row=4, column=2, sticky="w", padx=(10, 0))

        ttk.Label(opts, text="TABLE_EXISTS_ACTION", style="CardText.TLabel").grid(row=5, column=0, sticky="w", pady=4, padx=(0, 14))
        self.table_exists_var = tk.StringVar(value="DEFAULT")
        ttk.Combobox(opts, textvariable=self.table_exists_var, values=TABLE_EXISTS_OPTIONS,
                     state="readonly", width=16).grid(row=5, column=1, sticky="w", pady=4)

        checks = ttk.Frame(opts, style="CardInner.TFrame")
        checks.grid(row=6, column=0, columnspan=4, sticky="w", pady=(8, 0))
        self.chk_disable_const = tk.BooleanVar(value=False)
        self.chk_skip_stats = tk.BooleanVar(value=True)
        self.chk_drop_schema = tk.BooleanVar(value=False)
        ttk.Checkbutton(checks, text="Disable constraints", variable=self.chk_disable_const,
                        style="Card.TCheckbutton").pack(side="left", padx=(0, 18))
        ttk.Checkbutton(checks, text="Skip statistics", variable=self.chk_skip_stats,
                        style="Card.TCheckbutton").pack(side="left", padx=(0, 18))
        ttk.Checkbutton(checks, text="Drop schema CASCADE before restore", variable=self.chk_drop_schema,
                        style="Card.TCheckbutton").pack(side="left")

        actions = ttk.Frame(tab)
        actions.pack(fill="x", pady=(12, 10))
        self.btn_restore = self.btn(actions, "Restore database…", self._confirm_and_restore, "Primary.TButton")
        self.btn(actions, "Validate dump", self._validate_selected_dmp)
        self.btn(actions, "Drop schema…", self._on_drop_schema_dialog, "Danger.TButton")

        progress = self._card(tab)
        progress.pack(fill="x")
        self.lbl_restore_status = ttk.Label(progress, text="Select a DMP file to restore.", style="CardBody.TLabel")
        self.lbl_restore_status.pack(anchor="w")
        self.restore_prog_bar = ttk.Progressbar(progress, mode="determinate", maximum=100)
        self.restore_prog_bar.pack(fill="x", pady=8)
        self.lbl_restore_result = ttk.Label(progress, text="", style="CardText.TLabel", wraplength=900, justify="left")
        self.lbl_restore_result.pack(anchor="w")

    def _on_restore_mode_change(self):
        state = "disabled" if self.restore_mode_var.get() == "FULL" else "normal"
        self.entry_restore_target.config(state=state)

    def _on_dmp_selected(self, _event=None):
        sel = self.restore_dmp_tree.selection()
        if sel:
            self._selected_dmp_path = sel[0]
            name = Path(sel[0]).name
            size = self.restore_dmp_tree.set(sel[0], "size")
            self.lbl_selected_dmp.config(text=f"Selected: {name} ({size})")
        else:
            self._selected_dmp_path = None
            self.lbl_selected_dmp.config(text="No file selected")

    def _selected_dmp(self):
        """Return (full_path, filename) of the selected dump file, or (None, None)."""
        if not self._selected_dmp_path:
            return None, None
        return self._selected_dmp_path, Path(self._selected_dmp_path).name

    def _restore_options_from_form(self) -> dict:
        mode = self.restore_mode_var.get()
        target = self.restore_target_var.get().strip()
        return {
            "mode": mode,
            "schemas": target if mode == "SCHEMA" else "",
            "tables": target if mode == "TABLES" else "",
            "remap_schema": self.remap_schema_var.get().strip(),
            "remap_tablespace": self.remap_tbs_var.get().strip(),
            "table_exists_action": self.table_exists_var.get(),
            "disable_constraints": self.chk_disable_const.get(),
            "skip_statistics": self.chk_skip_stats.get(),
            "drop_schema_before_restore": self.chk_drop_schema.get(),
        }

    # =========================================================================
    # TAB 4: PROFILES
    # =========================================================================
    def _build_profiles_tab(self):
        tab = self.tab_profiles
        ttk.Label(tab, text="Profiles", style="Section.TLabel").pack(anchor="w")
        ttk.Label(tab, text="One profile per Oracle container. Select a profile to edit it.",
                  style="Muted.TLabel").pack(anchor="w", pady=(0, 12))

        paned = ttk.PanedWindow(tab, orient="horizontal")
        paned.pack(fill="both", expand=True)

        left = self._card(paned)
        paned.add(left, weight=1)
        ttk.Label(left, text="Configured profiles", style="CardHead.TLabel").pack(anchor="w", pady=(0, 8))
        self.prof_tree = ttk.Treeview(left, columns=("name", "container", "service"), show="headings", height=12)
        self.prof_tree.heading("name", text="Profile")
        self.prof_tree.heading("container", text="Container")
        self.prof_tree.heading("service", text="Service")
        self.prof_tree.column("name", width=150)
        self.prof_tree.column("container", width=100)
        self.prof_tree.column("service", width=80)
        self.prof_tree.pack(fill="both", expand=True)
        self.prof_tree.bind("<<TreeviewSelect>>", self._on_profile_tree_selected)

        buttons = ttk.Frame(left, style="CardInner.TFrame")
        buttons.pack(fill="x", pady=(10, 0))
        self.btn(buttons, "New", self._on_new_profile_dialog, action=False)
        self.btn(buttons, "Clone", self._on_clone_profile_dialog, action=False)
        self.btn(buttons, "Delete", self._on_delete_profile_dialog, action=False)
        self.btn(buttons, "Set active", self._on_set_active_from_tree, action=False)

        right = self._card(paned, padding=(18, 16))
        paned.add(right, weight=2)
        ttk.Label(right, text="Edit profile", style="CardHead.TLabel").grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 10))
        self.form_profiles = ProfileForm(self, right, name_editable=True)

    # =========================================================================
    # TAB 5: SETTINGS (active profile)
    # =========================================================================
    def _build_settings_tab(self):
        tab = self.tab_settings
        ttk.Label(tab, text="Settings", style="Section.TLabel").pack(anchor="w")
        ttk.Label(tab, text="Connection settings for the active profile. Switch profiles from the header.",
                  style="Muted.TLabel").pack(anchor="w", pady=(0, 12))

        card = self._card(tab, padding=(18, 16))
        card.pack(fill="x")
        ttk.Label(card, text="Active profile", style="CardHead.TLabel").grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 10))
        self.form_settings = ProfileForm(self, card, name_editable=False)

    # =========================================================================
    # TAB 6: LOGS
    # =========================================================================
    def _build_logs_tab(self):
        tab = self.tab_logs
        bar = ttk.Frame(tab)
        bar.pack(fill="x", pady=(0, 10))
        self.btn(bar, "Clear logs", self._clear_logs, action=False)
        self.btn(bar, "Save log as…", self._save_log_file, action=False)
        self.btn(bar, "Open log folder", self._open_log_folder, action=False)
        ttk.Label(bar, text="Filter", style="Muted.TLabel").pack(side="left", padx=(18, 6))
        self.log_filter_var = tk.StringVar()
        self.log_filter_var.trace_add("write", lambda *_a: self._render_logs())
        ttk.Entry(bar, textvariable=self.log_filter_var, width=24).pack(side="left")
        self.chk_autoscroll = tk.BooleanVar(value=True)
        ttk.Checkbutton(bar, text="Auto-scroll", variable=self.chk_autoscroll).pack(side="right")

        box = ttk.Frame(tab)
        box.pack(fill="both", expand=True)
        self.log_text = tk.Text(box, wrap="word", bg=T.WELL, fg=T.LOG_INFO, insertbackground=TEXT,
                                font=(MONO, 10), relief="flat", borderwidth=0, padx=10, pady=8)
        scroll = ttk.Scrollbar(box, orient="vertical", command=self.log_text.yview)
        self.log_text.configure(yscrollcommand=scroll.set)
        self.log_text.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

        self.log_text.tag_config("INFO", foreground=T.LOG_INFO)
        self.log_text.tag_config("SUCCESS", foreground=T.SUCCESS_TEXT, font=(MONO, 10, "bold"))
        self.log_text.tag_config("WARNING", foreground=T.WARNING_TEXT, font=(MONO, 10, "bold"))
        self.log_text.tag_config("ERROR", foreground=T.ERROR_TEXT, font=(MONO, 10, "bold"))
        self.log_text.tag_config("DEBUG", foreground=T.LOG_DEBUG)

    # =========================================================================
    # DMP TREES (shared by Backup and Restore)
    # =========================================================================
    def _make_dmp_tree(self, parent, height: int) -> ttk.Treeview:
        frame = ttk.Frame(parent, style="CardInner.TFrame")
        frame.pack(fill="both", expand=True)
        tree = ttk.Treeview(frame, columns=("filename", "size", "modified"), show="headings", height=height,
                            selectmode="browse")
        tree.heading("filename", text="File name")
        tree.heading("size", text="Size")
        tree.heading("modified", text="Modified")
        tree.column("filename", width=320)
        tree.column("size", width=110, anchor="e")
        tree.column("modified", width=170)
        scroll = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=scroll.set)
        tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        return tree

    def _fill_tree(self, tree: ttk.Treeview, items: list, keep_selection: bool = False):
        previous = tree.selection() if keep_selection else ()
        tree.delete(*tree.get_children())
        for f in items:
            tree.insert("", "end", iid=f["path"], values=(f["filename"], f["size_formatted"], f["modified_formatted"]))
        for iid in previous:
            if tree.exists(iid):
                tree.selection_set(iid)

    def _refresh_dmp_files(self):
        profile = self.profile_mgr.get_active_profile_data()
        self._dmp_cache = self.restore_mgr.list_available_dump_files(profile.get("windows_dump_path", ""))
        self._render_dmp_lists()

    def _render_dmp_lists(self):
        """Redraw both dump lists. Filtering is in memory, so it never touches the disk."""
        self._fill_tree(self.backup_tree, self._dmp_cache)
        self.lbl_card_dumps.config(text=str(len(self._dmp_cache)))
        self.lbl_card_dumps_detail.config(
            text="in the Windows dump folder" if self._dmp_cache else "No .DMP files found")
        query = self.dmp_filter_var.get().strip().lower()
        visible = [f for f in self._dmp_cache if not query or query in f["filename"].lower()]
        self._fill_tree(self.restore_dmp_tree, visible, keep_selection=True)
        if self._selected_dmp_path and not self.restore_dmp_tree.exists(self._selected_dmp_path):
            self._selected_dmp_path = None
            self.lbl_selected_dmp.config(text="No file selected")

    # =========================================================================
    # PROFILE BINDING
    # =========================================================================
    def _load_active_profile_into_ui(self):
        all_profiles = self.profile_mgr.get_profile_names()
        active_name = self.profile_mgr.get_active_profile_name()
        active_data = self.profile_mgr.get_active_profile_data()

        self.profile_combo["values"] = all_profiles
        self.profile_var.set(active_name)
        self.lbl_status_profile.config(text=f"Profile: {active_name}")
        logger.set_active_password(active_data.get("password", ""))

        self.form_settings.load(active_name, active_data)
        self._refresh_profile_lists()
        self._refresh_dmp_files()
        self._update_overview_text()

    def _refresh_profile_lists(self):
        self.profile_combo["values"] = self.profile_mgr.get_profile_names()
        self.profile_var.set(self.profile_mgr.get_active_profile_name())
        self.prof_tree.delete(*self.prof_tree.get_children())
        for name in self.profile_mgr.get_profile_names():
            data = self.profile_mgr.get_profile_data(name) or {}
            self.prof_tree.insert("", "end", iid=name, values=(name, data.get("container", ""), data.get("service", "")))
        active = self.profile_mgr.get_active_profile_name()
        if self.prof_tree.exists(active):
            self.prof_tree.selection_set(active)

    def _on_profile_changed(self, _name: str, _data: dict):
        self._load_active_profile_into_ui()
        self._async_refresh_status()

    def _on_profile_selected(self, _event=None):
        name = self.profile_var.get()
        if name and name != self.profile_mgr.get_active_profile_name():
            self.profile_mgr.switch_profile(name)

    def _on_profile_tree_selected(self, _event=None):
        sel = self.prof_tree.selection()
        if sel:
            name = sel[0]
            data = self.profile_mgr.get_profile_data(name)
            if data:
                self.form_profiles.load(name, data)

    def _on_set_active_from_tree(self):
        sel = self.prof_tree.selection()
        if sel:
            self.profile_mgr.switch_profile(sel[0])

    def _parse_form(self, form: ProfileForm):
        """Return (name, data) from a form, or None after showing a validation message."""
        v = {k: var.get() for k, var in form.vars.items()}
        name = v["name"].strip()
        if not name:
            messagebox.showwarning("Validation", "Profile name cannot be empty.", parent=self.root)
            return None
        try:
            port = int(v["port"].strip() or "1521")
        except ValueError:
            messagebox.showwarning("Validation", "Port must be a valid number.", parent=self.root)
            return None
        data = {
            "container": v["container"].strip(),
            "service": v["service"].strip(),
            "username": v["username"].strip(),
            "password": v["password"].strip(),
            "port": port,
            "windows_dump_path": v["win_dump"].strip(),
            "container_dump_path": v["ctr_dump"].strip(),
            "docker_path": v["docker_path"].strip() or "docker",
        }
        return name, data

    def save_form(self, form: ProfileForm):
        parsed = self._parse_form(form)
        if not parsed:
            return
        name, data = parsed
        existing = self.profile_mgr.get_profile_data(name) or {}
        data["last_backup"] = existing.get("last_backup", "")
        data["last_restore"] = existing.get("last_restore", "")
        ok, msg = self.profile_mgr.save_profile(name, data)
        if ok:
            self._refresh_profile_lists()
            self._set_status(f"Saved profile '{name}'.", "success")
        else:
            messagebox.showerror("Save failed", msg, parent=self.root)

    def _on_quick_save_profile(self):
        self.save_form(self.form_settings)

    def _form_profile(self, form: ProfileForm):
        parsed = self._parse_form(form)
        return parsed[1] if parsed else None

    def _on_new_profile_dialog(self):
        dlg = self._dialog("New profile", 420, 200)
        ttk.Label(dlg, text="Profile name", style="Muted.TLabel").pack(pady=(22, 6))
        name_var = tk.StringVar(value="Oracle New Profile")
        entry = ttk.Entry(dlg, textvariable=name_var, width=38)
        entry.pack()
        entry.focus_set()
        entry.select_range(0, "end")

        def create(_e=None):
            ok, msg = self.profile_mgr.create_new_profile(name_var.get())
            if ok:
                dlg.destroy()
                self._set_status("Created a new profile.", "success")
            else:
                messagebox.showerror("Error", msg, parent=dlg)

        dlg.bind("<Return>", create)
        row = ttk.Frame(dlg)
        row.pack(pady=18)
        self.btn(row, "Create", create, "Primary.TButton", action=False)
        self.btn(row, "Cancel", dlg.destroy, action=False)

    def _on_clone_profile_dialog(self):
        source = self._selected_profile_name()
        dlg = self._dialog("Clone profile", 420, 200)
        ttk.Label(dlg, text=f"New name for a copy of '{source}'", style="Muted.TLabel").pack(pady=(22, 6))
        name_var = tk.StringVar(value=f"{source} (Copy)")
        entry = ttk.Entry(dlg, textvariable=name_var, width=38)
        entry.pack()
        entry.focus_set()

        def clone(_e=None):
            ok, msg = self.profile_mgr.clone_profile(source, name_var.get())
            if ok:
                dlg.destroy()
                self._set_status(f"Cloned '{source}'.", "success")
            else:
                messagebox.showerror("Error", msg, parent=dlg)

        dlg.bind("<Return>", clone)
        row = ttk.Frame(dlg)
        row.pack(pady=18)
        self.btn(row, "Clone", clone, "Primary.TButton", action=False)
        self.btn(row, "Cancel", dlg.destroy, action=False)

    def _selected_profile_name(self) -> str:
        sel = self.prof_tree.selection()
        return sel[0] if sel else self.profile_mgr.get_active_profile_name()

    def _on_delete_profile_dialog(self):
        target = self._selected_profile_name()
        if len(self.profile_mgr.get_profile_names()) <= 1:
            messagebox.showwarning("Cannot delete", "Cannot delete the only remaining profile.", parent=self.root)
            return
        if messagebox.askyesno("Delete profile", f"Delete profile '{target}'?\n\nThis only removes the saved settings.",
                               parent=self.root):
            ok, msg = self.profile_mgr.delete_profile(target)
            if ok:
                self._set_status(f"Deleted profile '{target}'.", "success")
            else:
                messagebox.showerror("Error", msg, parent=self.root)

    # =========================================================================
    # OVERVIEW
    # =========================================================================
    def _update_overview_text(self, mount_status: str = ""):
        prof = self.profile_mgr.get_active_profile_data()
        self.overview_text.config(state="normal")
        self.overview_text.delete("1.0", "end")
        content = (
            f"Active profile         {self.profile_mgr.get_active_profile_name()}\n"
            f"Docker container       {prof.get('container')}\n"
            f"Oracle service / SID   {prof.get('service')}\n"
            f"Oracle user / port     {prof.get('username')} / {prof.get('port')}\n"
            f"Windows DMP folder     {prof.get('windows_dump_path')}\n"
            f"Container DMP folder   {prof.get('container_dump_path')}\n"
            f"Docker mount status    {mount_status or 'Not checked'}\n"
            f"Last backup            {prof.get('last_backup') or 'Never'}\n"
            f"Last restore           {prof.get('last_restore') or 'Never'}\n"
        )
        self.overview_text.insert("end", content)
        self.overview_text.config(state="disabled")
        self.lbl_card_last_backup.config(text=prof.get('last_backup') or 'Never')
        self.lbl_card_last_restore.config(text=f"Last restore: {prof.get('last_restore') or 'Never'}")

    # =========================================================================
    # LOGGING
    # =========================================================================
    def _on_log_received(self, formatted_entry: str, level: str):
        # Called from any thread: hand over to the main thread.
        self.post(self._append_log, formatted_entry, level)

    def _append_log(self, entry: str, level: str):
        query = self.log_filter_var.get().strip().lower()
        if query and query not in entry.lower():
            return
        self.log_text.insert("end", entry + "\n", level)
        if self.chk_autoscroll.get():
            self.log_text.see("end")

    def _render_logs(self):
        query = self.log_filter_var.get().strip().lower()
        self.log_text.delete("1.0", "end")
        for t, lvl, msg in logger.get_history():
            line = f"[{t}] [{lvl}] {msg}"
            if not query or query in line.lower():
                self.log_text.insert("end", line + "\n", lvl)
        if self.chk_autoscroll.get():
            self.log_text.see("end")

    def _clear_logs(self):
        self.log_text.delete("1.0", "end")
        logger.clear()

    def _save_log_file(self):
        target = filedialog.asksaveasfilename(
            parent=self.root, title="Save log file", defaultextension=".log",
            filetypes=[("Log files", "*.log"), ("Text files", "*.txt"), ("All files", "*.*")])
        if target and logger.save_to_custom_file(Path(target)):
            self._set_status(f"Log saved to {target}", "success")

    def _open_log_folder(self):
        log_dir = logger.get_log_dir()
        log_dir.mkdir(parents=True, exist_ok=True)
        _open_in_file_manager(log_dir)

    def _open_windows_dump_folder(self):
        clean = sanitize_windows_path(self.profile_mgr.get_active_profile_data().get("windows_dump_path", ""))
        if not clean:
            messagebox.showwarning("Folder", "Windows dump folder path is empty.", parent=self.root)
            return
        folder = Path(clean)
        folder.mkdir(parents=True, exist_ok=True)
        _open_in_file_manager(folder)

    # =========================================================================
    # STATUS & DIAGNOSTICS (background)
    # =========================================================================
    def _async_refresh_status(self):
        if self.is_busy:
            self._refresh_pending = True
            return
        prof = dict(self.profile_mgr.get_active_profile_data())

        def work():
            container = prof.get("container", "")
            dock_ok, dock_ver = self.docker_mgr.check_docker_engine()
            ctr_stat, _ctr_msg = self.docker_mgr.check_container_status(container) if dock_ok else ("DOWN", "Docker down")
            ora_ok, ora_info, _ora_msg = (False, {}, "")
            if dock_ok and ctr_stat == "running":
                ora_ok, ora_info, _ora_msg = self.oracle_mgr.test_oracle_connection(prof)
            mount = "UNKNOWN"
            if dock_ok and ctr_stat == "running":
                mount, _m, _mounts = self.docker_mgr.validate_mount_path(
                    container, prof.get("windows_dump_path", ""), prof.get("container_dump_path", ""))
            return {"docker_ok": dock_ok, "docker_ver": dock_ver, "container": container,
                    "ctr_stat": ctr_stat, "ora_ok": ora_ok, "ora_info": ora_info, "mount": mount}

        self._run_task("Refreshing status", work, self._apply_status)

    def _apply_status(self, r: dict):
        if r["docker_ok"]:
            self.lbl_card_docker.config(text="RUNNING", foreground=SUCCESS)
            self.lbl_card_docker_detail.config(text=r["docker_ver"])
        else:
            self.lbl_card_docker.config(text="STOPPED", foreground=DANGER)
            self.lbl_card_docker_detail.config(text="Docker not responding")

        if r["ctr_stat"] == "running":
            self.lbl_card_container.config(text="RUNNING", foreground=SUCCESS)
        elif r["ctr_stat"] == "paused":
            self.lbl_card_container.config(text="PAUSED", foreground=WARNING)
        else:
            self.lbl_card_container.config(text=str(r["ctr_stat"]).upper(), foreground=DANGER)
        self.lbl_card_container_detail.config(text=f"Container: {r['container']}")

        if r["ora_ok"]:
            self.lbl_card_oracle.config(text=r["ora_info"].get("open_mode", "OPEN"), foreground=SUCCESS)
            self.lbl_card_oracle_detail.config(
                text=f"DB: {r['ora_info'].get('name', 'ORCL')} ({r['ora_info'].get('service', '')})")
        else:
            self.lbl_card_oracle.config(text="UNAVAILABLE", foreground=DANGER)
            self.lbl_card_oracle_detail.config(text="Check credentials")

        self._update_overview_text(mount_status=r["mount"])
        self._set_pill("ok" if r["docker_ok"] else "bad",
                       "Docker online" if r["docker_ok"] else "Docker offline")
        self.lbl_last_checked.config(text=f"Last checked: {datetime.datetime.now():%H:%M:%S}")
        self._set_status("Status refreshed.", "success")

    def _async_test_docker(self):
        container = self.profile_mgr.get_active_profile_data().get("container", "")

        def work():
            ok, msg = self.docker_mgr.check_docker_engine()
            stat, stat_msg = self.docker_mgr.check_container_status(container)
            return ok, msg, stat, stat_msg

        def done(result):
            ok, msg, stat, stat_msg = result
            full = f"{msg}\n{stat_msg}"
            if ok and stat == "running":
                self._set_status("Docker test passed.", "success")
                messagebox.showinfo("Docker test: OK", full, parent=self.root)
            else:
                self._set_status("Docker test found issues.", "warning")
                messagebox.showwarning("Docker test: issues found", full, parent=self.root)
            self._async_refresh_status()

        self._run_task("Testing Docker", work, done)

    def _async_test_oracle(self):
        self._test_oracle_with(dict(self.profile_mgr.get_active_profile_data()))

    def test_oracle_for_form(self, form: ProfileForm):
        profile = self._form_profile(form)
        if profile:
            self._test_oracle_with(profile)

    def _test_oracle_with(self, profile: dict):
        def done(result):
            ok, _info, msg = result
            if ok:
                self._set_status("Oracle connection OK.", "success")
                messagebox.showinfo("Oracle test: success", msg, parent=self.root)
            else:
                self._set_status("Oracle connection failed.", "error")
                messagebox.showerror("Oracle test: failed", msg, parent=self.root)
            self._async_refresh_status()

        self._run_task("Testing Oracle connection",
                       lambda: self.oracle_mgr.test_oracle_connection(profile), done)

    def _async_check_mount(self):
        self._check_mount_with(dict(self.profile_mgr.get_active_profile_data()))

    def check_mount_for_form(self, form: ProfileForm):
        profile = self._form_profile(form)
        if profile:
            self._check_mount_with(profile)

    def _check_mount_with(self, profile: dict):
        def work():
            return self.docker_mgr.validate_mount_path(
                profile.get("container", ""), profile.get("windows_dump_path", ""),
                profile.get("container_dump_path", ""))

        def done(result):
            status, msg, mounts = result
            details = "\n".join(f"• [{m['type']}] {m['source']} -> {m['destination']} ({m['mode']})" for m in mounts)
            text = f"Status: {status}\n\n{msg}\n\nContainer mounts:\n{details or 'None found'}"
            self._update_overview_text(mount_status=status)
            if status == "OK":
                self._set_status("Mount check passed.", "success")
                messagebox.showinfo("Mount check: OK", text, parent=self.root)
            else:
                self._set_status("Mount check reported a problem.", "warning")
                messagebox.showwarning(f"Mount check: {status}", text, parent=self.root)

        self._run_task("Checking Docker bind mounts", work, done)

    # =========================================================================
    # BACKUP
    # =========================================================================
    def _async_start_backup(self):
        if self.is_busy:
            return
        prof = dict(self.profile_mgr.get_active_profile_data())
        mode = self.backup_mode_var.get()
        target = self.backup_target_var.get().strip()
        prefix = self.backup_prefix_var.get().strip() or "ORACLE_BACKUP"

        if mode in ("SCHEMA", "TABLES") and not target:
            messagebox.showwarning("Validation", f"Please enter target name(s) for {mode} backup mode.", parent=self.root)
            return
        if not messagebox.askyesno(
            "Confirm database backup",
            f"Start Oracle Data Pump export for profile '{self.profile_mgr.get_active_profile_name()}'?\n\n"
            f"Scope: {mode}\nDestination: {prof.get('windows_dump_path')}",
            parent=self.root):
            return

        self.lbl_backup_result.config(text="")
        self.backup_prog_bar["value"] = 0

        def progress(text, pct):
            self.post(self._on_backup_progress, text, pct)

        def work():
            return self.backup_mgr.execute_backup(
                profile=prof, progress_callback=progress, backup_type=mode,
                custom_target=target, custom_prefix=prefix)

        self._run_task("Running backup", work, self._on_backup_done)

    def _on_backup_progress(self, text: str, pct: float):
        self.lbl_backup_status.config(text=text)
        self.backup_prog_bar["value"] = pct

    def _on_backup_done(self, result):
        success, msg, _path = result
        self.lbl_backup_status.config(text="Backup finished." if success else "Backup failed.")
        if success:
            self._set_banner(self.lbl_backup_result, msg, "success")
            self._set_status("Backup completed.", "success")
            self._refresh_dmp_files()
            self._update_overview_text()
        else:
            self._set_banner(self.lbl_backup_result, msg, "error")
            self._set_status("Backup failed.", "error")
            messagebox.showerror("Backup failed", msg, parent=self.root)

    # =========================================================================
    # RESTORE
    # =========================================================================
    def _on_restore_progress(self, text: str, pct: float):
        self.lbl_restore_status.config(text=text)
        self.restore_prog_bar["value"] = pct

    def _validate_selected_dmp(self):
        path, name = self._selected_dmp()
        if not path:
            messagebox.showwarning("Selection", "Please select a DMP file from the list first.", parent=self.root)
            return
        prof = dict(self.profile_mgr.get_active_profile_data())

        def progress(text, pct):
            self.post(self._on_restore_progress, text, pct)

        def done(result):
            success, _details, msg = result
            self.lbl_restore_status.config(text="Validation complete." if success else "Validation failed.")
            if success:
                self._set_banner(self.lbl_restore_result, f"{name} passed validation.", "success")
                messagebox.showinfo("DMP validation passed", msg, parent=self.root)
            else:
                self._set_banner(self.lbl_restore_result, f"{name} failed validation.", "error")
                messagebox.showerror("DMP validation failed", msg, parent=self.root)

        self._run_task(f"Validating {name}",
                       lambda: self.restore_mgr.validate_dump_file(profile=prof, dmp_filename=name,
                                                                   progress_callback=progress), done)

    def _strategy_options(self, strategy: str, opts: dict) -> dict:
        """Translate the chosen strategy into impdp options, starting from the form values."""
        final = dict(opts)
        if strategy == STRATEGY_DROP_RESTORE:
            final["drop_schema_before_restore"] = True
        elif strategy == STRATEGY_REPLACE:
            final["table_exists_action"] = "REPLACE"
        elif strategy == STRATEGY_APPEND:
            final["table_exists_action"] = "APPEND"
        # STRATEGY_FORM uses the form exactly as shown
        return final

    def _confirm_and_restore(self):
        if self.is_busy:
            self._set_status("Please wait for the current task to finish.", "warning")
            return
        path, name = self._selected_dmp()
        if not path:
            messagebox.showwarning("Selection", "Please select a DMP file from the list to restore.", parent=self.root)
            return

        prof = dict(self.profile_mgr.get_active_profile_data())
        service = (prof.get("service") or "").strip()
        opts = self._restore_options_from_form()
        if opts["mode"] in ("SCHEMA", "TABLES") and not (opts["schemas"] or opts["tables"]):
            messagebox.showwarning("Validation", "Enter the schema(s) or table(s) to restore.", parent=self.root)
            return
        size = self.restore_dmp_tree.set(path, "size")

        dlg = self._dialog("Confirm restore", 680, 640)

        footer = ttk.Frame(dlg, padding=(18, 12))
        footer.pack(side="bottom", fill="x")
        body = ttk.Frame(dlg, padding=(18, 16))
        body.pack(fill="both", expand=True)

        ttk.Label(body, text="Confirm restore", style="Section.TLabel").pack(anchor="w")
        summary = self._card(body, padding=(14, 10))
        summary.pack(fill="x", pady=(10, 12))
        for line in (
            f"Dump file      {name} ({size})",
            f"Container      {prof.get('container')}   Service: {service}",
            f"Mode           {opts['mode']}" + (f"   Target: {opts['schemas'] or opts['tables']}"
                                                if opts["mode"] != "FULL" else ""),
            f"Form options   TABLE_EXISTS_ACTION={opts['table_exists_action']}   "
            f"Drop schema first: {'yes' if opts['drop_schema_before_restore'] else 'no'}",
        ):
            ttk.Label(summary, text=line, style="CardText.TLabel", font=(MONO, 9)).pack(anchor="w")

        ttk.Label(body, text="Strategy", style="CardHead.TLabel").pack(anchor="w")
        strategy_var = tk.StringVar(value=STRATEGY_FORM)
        strategies = self._card(body, padding=(14, 10))
        strategies.pack(fill="x", pady=(6, 10))
        choices = [
            (STRATEGY_FORM, "Use the options above, as shown"),
            (STRATEGY_REPLACE, "Replace existing objects (TABLE_EXISTS_ACTION=REPLACE)"),
            (STRATEGY_APPEND, "Append data to existing tables (TABLE_EXISTS_ACTION=APPEND)"),
            (STRATEGY_DROP_RESTORE, "DESTRUCTIVE: drop schema CASCADE, then restore fresh"),
            (STRATEGY_DROP_ONLY, "DESTRUCTIVE: drop schema CASCADE only, do not restore"),
        ]
        for value, text in choices:
            ttk.Radiobutton(strategies, text=text, value=value, variable=strategy_var,
                            style="Card.TRadiobutton", command=lambda: refresh()).pack(anchor="w", pady=2)

        preview = ttk.Label(body, text="", style="CardMuted.TLabel", wraplength=600, justify="left")
        preview.pack(anchor="w", pady=(0, 8))

        confirm_frame = ttk.Frame(body)
        confirm_frame.pack(fill="x")
        confirm_label = ttk.Label(confirm_frame, text="", style="Section.TLabel")
        confirm_var = tk.StringVar()
        confirm_entry = ttk.Entry(confirm_frame, textvariable=confirm_var, width=24)
        confirm_var.trace_add("write", lambda *_a: update_start())

        start_btn = ttk.Button(footer, text="Start restore", style="Primary.TButton", command=lambda: start())
        cancel_btn = ttk.Button(footer, text="Cancel", command=dlg.destroy)
        start_btn.pack(side="right", padx=(8, 0))
        cancel_btn.pack(side="right")

        def current_opts():
            return self._strategy_options(strategy_var.get(), opts)

        def is_destructive():
            s = strategy_var.get()
            return s in DESTRUCTIVE_STRATEGIES or (s == STRATEGY_FORM and opts["drop_schema_before_restore"])

        def refresh():
            s = strategy_var.get()
            drop_targets = self.restore_mgr.resolve_restore_schemas(name, current_opts())
            if is_destructive():
                confirm_label.config(text=f"Type {service.upper()} to confirm:")
                confirm_label.pack(side="left", padx=(0, 10))
                confirm_entry.pack(side="left")
                preview.config(text=("Will drop: " + (", ".join(drop_targets) or "nothing identified")
                                     + ". This cannot be undone.") if drop_targets else
                               "No schema could be identified for the drop. Enter schema(s) in the options.")
            else:
                confirm_label.pack_forget()
                confirm_entry.pack_forget()
                msg = "Missing Oracle users are created automatically (password 123, DBA rights)."
                if s == STRATEGY_FORM and not drop_targets:
                    msg = "Restore runs with the options above."
                preview.config(text=msg)
            update_start()

        def update_start():
            if not is_destructive():
                start_btn.state(["!disabled"])
                return
            ok = confirm_var.get().strip().upper() == service.upper() and bool(service)
            start_btn.state(["!disabled"] if ok else ["disabled"])

        def start():
            s = strategy_var.get()
            final = current_opts()
            dlg.destroy()
            if s == STRATEGY_DROP_ONLY:
                schemas = self.restore_mgr.resolve_restore_schemas(name, final)
                if not schemas:
                    messagebox.showwarning("Drop schema", "No schema could be identified to drop.", parent=self.root)
                    return
                self._run_task(
                    f"Dropping {', '.join(schemas)}",
                    lambda: [(sc,) + tuple(self.oracle_mgr.drop_schema_cascade(prof, sc)) for sc in schemas],
                    self._on_drop_results)
                return
            self.lbl_restore_result.config(text="")
            self.restore_prog_bar["value"] = 0

            def progress(text, pct):
                self.post(self._on_restore_progress, text, pct)

            self._run_task(
                f"Restoring {name}",
                lambda: self.restore_mgr.execute_restore(
                    profile=prof, dmp_filename=name, restore_options=final, progress_callback=progress),
                self._on_restore_done)

        refresh()
        dlg.bind("<Return>", lambda _e: None if "disabled" in start_btn.state() else start())

    def _on_restore_done(self, result):
        success, msg = result
        self.lbl_restore_status.config(text="Restore finished." if success else "Restore failed.")
        if success:
            self._set_banner(self.lbl_restore_result, msg, "success")
            self._set_status("Restore completed.", "success")
            self._update_overview_text()
        else:
            self._set_banner(self.lbl_restore_result, msg, "error")
            self._set_status("Restore failed.", "error")
            messagebox.showerror("Restore failed", msg, parent=self.root)

    def _on_drop_results(self, results: list):
        failed = [msg for _sc, ok, msg in results if not ok]
        if failed:
            self._set_status("Drop schema failed.", "error")
            messagebox.showerror("Drop schema failed", "\n\n".join(failed), parent=self.root)
        else:
            self._set_status("Schema dropped.", "success")
            messagebox.showinfo("Drop schema", "\n".join(msg for _sc, _ok, msg in results), parent=self.root)

    def _on_drop_schema_dialog(self):
        _path, name = self._selected_dmp()
        default = self.restore_target_var.get().strip()
        if not default and name:
            inferred = self.restore_mgr.resolve_restore_schemas(name, {})
            default = inferred[0] if inferred else ""
        prof = dict(self.profile_mgr.get_active_profile_data())
        service = (prof.get("service") or "").strip()

        dlg = self._dialog("Drop Oracle schema", 520, 360)
        body = ttk.Frame(dlg, padding=(22, 18))
        body.pack(fill="both", expand=True)
        footer = ttk.Frame(dlg, padding=(18, 12))
        footer.pack(side="bottom", fill="x")

        ttk.Label(body, text="Drop schema CASCADE", style="Section.TLabel").pack(anchor="w")
        ttk.Label(body, text="This permanently deletes the user and every object it owns.",
                  style="Muted.TLabel", wraplength=460).pack(anchor="w", pady=(4, 14))

        row = ttk.Frame(body)
        row.pack(anchor="w")
        ttk.Label(row, text="Schema name", style="Muted.TLabel").pack(side="left", padx=(0, 10))
        schema_var = tk.StringVar(value=default)
        ttk.Entry(row, textvariable=schema_var, width=26).pack(side="left")

        ttk.Label(body, text="Type the schema name again to confirm:", style="Muted.TLabel").pack(anchor="w", pady=(14, 4))
        confirm_var = tk.StringVar()
        ttk.Entry(body, textvariable=confirm_var, width=30).pack(anchor="w")

        drop_btn = ttk.Button(footer, text="Drop schema", style="DangerSolid.TButton", command=lambda: do_drop())
        drop_btn.pack(side="right", padx=(8, 0))
        ttk.Button(footer, text="Cancel", command=dlg.destroy).pack(side="right")

        def target():
            return schema_var.get().strip().upper()

        def update(*_a):
            ok = bool(target()) and confirm_var.get().strip().upper() == target()
            drop_btn.state(["!disabled"] if ok else ["disabled"])

        schema_var.trace_add("write", update)
        confirm_var.trace_add("write", update)
        update()

        def do_drop():
            name_to_drop = target()
            dlg.destroy()
            self._run_task(f"Dropping schema {name_to_drop}",
                           lambda: [(name_to_drop,) + tuple(self.oracle_mgr.drop_schema_cascade(prof, name_to_drop))],
                           self._on_drop_results)

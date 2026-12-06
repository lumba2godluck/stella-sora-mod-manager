"""Stella Sora Mod Manager - GUI CustomTkinter (Python 3.10+)."""
from __future__ import annotations

import queue
import sys
import time
import tkinter as tk
import traceback
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk

import system_utils as su
from config_manager import ConfigManager, app_dir
from mod_engine import EngineError, ModEngine

# ---- Palette: Midnight Navy / Slate + Teal/Cyan ----
BG = "#0B1120"
SIDEBAR = "#0F172A"
CARD = "#131C31"
CARD2 = "#1A2540"
BORDER = "#22304D"
TEXT = "#E2E8F0"
MUTED = "#8FA0BC"
TEAL = "#14B8A6"
TEAL_H = "#0D9488"
CYAN = "#22D3EE"
DANGER = "#DC2626"
DANGER_H = "#B91C1C"
LOG_COLORS = {"info": "#94A3B8", "ok": "#34D399", "warn": "#FBBF24", "error": "#F87171"}


class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        ctk.set_appearance_mode("dark")
        self.title(f"{su.APP_NAME}  v{su.APP_VERSION}")
        self.geometry("1120x740")
        self.minsize(960, 640)
        self.configure(fg_color=BG)
        ico = su.resource_path("icon.ico")
        if ico.exists():  # CustomTkinter resets the icon at ~200 ms, so set it afterwards
            self.after(300, lambda: self._set_icon(ico))

        self.log_q: queue.Queue = queue.Queue()
        self.ui_q: queue.Queue = queue.Queue()
        self.cfgm = ConfigManager(log=self.log)
        self.cfgm.load()
        self.engine = ModEngine(self.cfgm, self.log)
        self.executor = ThreadPoolExecutor(max_workers=1)  # file operations run sequentially; the UI never freezes
        self.tray: su.TrayController | None = None
        self.groups: dict = {}
        self.collapsed: set[str] = set()
        self.count_labels: dict = {}
        self.consoles: list[ctk.CTkTextbox] = []
        self._search_job = None
        self._unmap_job = None

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self._build_sidebar()
        self.content = ctk.CTkFrame(self, fg_color=BG, corner_radius=0)
        self.content.grid(row=0, column=1, sticky="nsew")
        self.content.grid_rowconfigure(0, weight=1)
        self.content.grid_columnconfigure(0, weight=1)
        self.pages: dict[str, ctk.CTkFrame] = {}
        self._build_mods_page()
        self._build_settings_page()
        self._build_console_page()
        self.show_page("mods")

        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.bind("<Unmap>", self._on_unmap)
        self.after(100, self._pump)
        self.log(f"{su.APP_NAME} v{su.APP_VERSION} ready. Mode: PERMANENT (Direct Apply & Manual Restore).", "info")
        self.refresh_mods()

    def _set_icon(self, ico: Path) -> None:
        try:
            self.iconbitmap(str(ico))
        except tk.TclError:
            pass

    # ------------------------------------------------------------ infra
    def log(self, msg: str, level: str = "info") -> None:
        """Thread-safe."""
        self.log_q.put((time.strftime("%H:%M:%S"), level, msg))

    def _pump(self) -> None:
        try:
            while True:
                ts, level, msg = self.log_q.get_nowait()
                self._append_log(ts, level, msg)
        except queue.Empty:
            pass
        try:
            while True:
                self.ui_q.get_nowait()()
        except queue.Empty:
            pass
        except Exception:
            self._append_log(time.strftime("%H:%M:%S"), "error", "UI callback error: " + traceback.format_exc(limit=1))
        self.after(100, self._pump)

    def _append_log(self, ts: str, level: str, msg: str) -> None:
        line = f"[{ts}] {level.upper():<5} {msg}\n"
        for tb in self.consoles:
            tb.configure(state="normal")
            tb.insert("end", line, level)
            if int(tb.index("end-1c").split(".")[0]) > 1500:
                tb.delete("1.0", "300.0")
            tb.configure(state="disabled")
            tb.see("end")

    def bg(self, fn, *args, done=None) -> None:
        def task():
            try:
                res = fn(*args)
            except EngineError as exc:
                self.log(str(exc), "error")
                res = None
            except Exception as exc:  # noqa: BLE001
                self.log(f"{getattr(fn, '__name__', 'task')} failed: {exc}", "error")
                self.log(traceback.format_exc(limit=3).strip().splitlines()[-1], "error")
                res = None
            if done:
                self.ui_q.put(lambda: done(res))

        self.executor.submit(task)

    # ------------------------------------------------------------ sidebar
    def _build_sidebar(self) -> None:
        sb = ctk.CTkFrame(self, width=220, fg_color=SIDEBAR, corner_radius=0)
        sb.grid(row=0, column=0, sticky="nsw")
        sb.grid_propagate(False)
        sb.grid_rowconfigure(5, weight=1)
        ctk.CTkLabel(sb, text="✦ STELLA SORA", font=ctk.CTkFont(size=20, weight="bold"), text_color=CYAN
                     ).grid(row=0, column=0, padx=20, pady=(26, 0), sticky="w")
        ctk.CTkLabel(sb, text="MOD MANAGER", font=ctk.CTkFont(size=12, weight="bold"), text_color=MUTED
                     ).grid(row=1, column=0, padx=22, pady=(0, 22), sticky="w")
        self.nav: dict[str, ctk.CTkButton] = {}
        for i, (key, label) in enumerate([("mods", "▦   Mods"), ("settings", "⚙   Settings"), ("console", "▤   Console Log")]):
            b = ctk.CTkButton(sb, text=label, anchor="w", height=40, corner_radius=8, fg_color="transparent",
                              hover_color=CARD2, text_color=TEXT, font=ctk.CTkFont(size=14),
                              command=lambda k=key: self.show_page(k))
            b.grid(row=2 + i, column=0, padx=14, pady=3, sticky="ew")
            self.nav[key] = b
        sb.grid_columnconfigure(0, weight=1)
        bottom = ctk.CTkFrame(sb, fg_color="transparent")
        bottom.grid(row=6, column=0, padx=14, pady=18, sticky="ew")
        bottom.grid_columnconfigure(0, weight=1)
        ctk.CTkButton(bottom, text="Apply Changes", height=42, fg_color=TEAL, hover_color=TEAL_H, text_color="#04201C",
                      font=ctk.CTkFont(size=14, weight="bold"), command=self.apply_changes
                      ).grid(row=0, column=0, sticky="ew", pady=(0, 8))
        ctk.CTkButton(bottom, text="▶  Launch Game", height=42, fg_color="transparent", border_width=2,
                      border_color=CYAN, text_color=CYAN, hover_color=CARD2, font=ctk.CTkFont(size=14, weight="bold"),
                      command=self.launch_game).grid(row=1, column=0, sticky="ew")
        ctk.CTkLabel(bottom, text=f"v{su.APP_VERSION}", text_color=MUTED, font=ctk.CTkFont(size=11)
                     ).grid(row=2, column=0, pady=(10, 0))

    def show_page(self, key: str) -> None:
        self.pages[key].tkraise()
        for k, b in self.nav.items():
            b.configure(fg_color=CARD2 if k == key else "transparent", text_color=CYAN if k == key else TEXT)

    # ------------------------------------------------------------ console widgets
    def _make_console(self, parent, height=None) -> ctk.CTkTextbox:
        kw = {"height": height} if height else {}
        tb = ctk.CTkTextbox(parent, fg_color="#080D1A", text_color=TEXT, border_width=1, border_color=BORDER,
                            font=ctk.CTkFont(family="Consolas", size=12), wrap="word", **kw)
        for lvl, col in LOG_COLORS.items():
            tb.tag_config(lvl, foreground=col)
        tb.configure(state="disabled")
        self.consoles.append(tb)
        return tb

    # ------------------------------------------------------------ Mods page
    def _build_mods_page(self) -> None:
        page = ctk.CTkFrame(self.content, fg_color=BG, corner_radius=0)
        page.grid(row=0, column=0, sticky="nsew")
        self.pages["mods"] = page
        page.grid_columnconfigure(0, weight=1)
        page.grid_rowconfigure(2, weight=3)
        page.grid_rowconfigure(4, weight=1)

        head = ctk.CTkFrame(page, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", padx=24, pady=(22, 8))
        head.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(head, text="Mods", font=ctk.CTkFont(size=26, weight="bold"), text_color=TEXT).grid(row=0, column=0, sticky="w")
        self.stat_label = ctk.CTkLabel(head, text="", text_color=MUTED)
        self.stat_label.grid(row=0, column=1, sticky="e")

        bar = ctk.CTkFrame(page, fg_color=CARD, corner_radius=10)
        bar.grid(row=1, column=0, sticky="ew", padx=24, pady=(0, 10))
        bar.grid_columnconfigure(0, weight=1)
        self.search_var = ctk.StringVar()
        self.search_var.trace_add("write", self._on_search)
        ctk.CTkEntry(bar, textvariable=self.search_var, placeholder_text="🔍  Search mods or folders...", height=36,
                     fg_color=SIDEBAR, border_color=BORDER).grid(row=0, column=0, padx=12, pady=12, sticky="ew")
        for i, (txt, cmd, col, hov) in enumerate([
            ("Open Mods Folder", self.open_mods_folder, CARD2, BORDER),
            ("Enable All", self.enable_all, TEAL, TEAL_H),
            ("Disable All", self.disable_all, CARD2, BORDER),
            ("Restore Original", self.restore_original, DANGER, DANGER_H),
        ]):
            ctk.CTkButton(bar, text=txt, command=cmd, height=36, fg_color=col, hover_color=hov,
                          text_color="#04201C" if col == TEAL else TEXT).grid(row=0, column=1 + i, padx=(0, 10 if i == 3 else 6), pady=12)

        self.list_frame = ctk.CTkScrollableFrame(page, fg_color=CARD, corner_radius=10, border_width=1, border_color=BORDER)
        self.list_frame.grid(row=2, column=0, sticky="nsew", padx=24, pady=(0, 10))
        self.list_frame.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(page, text="CONSOLE LOG", font=ctk.CTkFont(size=11, weight="bold"), text_color=MUTED
                     ).grid(row=3, column=0, sticky="w", padx=26)
        self._make_console(page, height=150).grid(row=4, column=0, sticky="nsew", padx=24, pady=(2, 20))

    def _on_search(self, *_):
        if self._search_job:
            self.after_cancel(self._search_job)
        self._search_job = self.after(250, lambda: self.render_mods(self.groups))

    def refresh_mods(self) -> None:
        self.bg(self.engine.scan_mods, done=lambda g: self.render_mods(g) if g is not None else None)

    def render_mods(self, groups) -> None:
        self.groups = groups or {}
        for w in self.list_frame.winfo_children():
            w.destroy()
        self.count_labels.clear()
        q = self.search_var.get().strip().lower()
        shown = 0
        for group, items in self.groups.items():
            vis = [m for m in items if not q or q in m.name.lower() or q in group.lower()]
            if not vis:
                continue
            shown += len(vis)
            self._group_block(group, items, vis, expanded=bool(q) or group not in self.collapsed)
        if shown == 0:
            msg = "No mods match your search." if q else (f"No '{self.engine.ext}' mods found in:\n{self.cfg.mods_dir}\n\n"
                                                         "Place your mod files/folders there, then reopen this page.")
            ctk.CTkLabel(self.list_frame, text=msg, text_color=MUTED, justify="center").grid(row=0, column=0, pady=50)
        self._update_counts()

    @property
    def cfg(self):
        return self.cfgm.cfg

    def _group_block(self, group, all_items, vis, expanded: bool) -> None:
        block = ctk.CTkFrame(self.list_frame, fg_color="transparent")
        block.grid(sticky="ew", padx=6, pady=(6, 2))
        block.grid_columnconfigure(1, weight=1)
        head = ctk.CTkFrame(block, fg_color=CARD2, corner_radius=8)
        head.grid(row=0, column=0, columnspan=3, sticky="ew")
        head.grid_columnconfigure(1, weight=1)
        arrow = "▾" if expanded else "▸"
        ctk.CTkButton(head, text=f"{arrow}  📁 {group}", anchor="w", fg_color="transparent", hover_color=BORDER,
                      text_color=CYAN, font=ctk.CTkFont(size=13, weight="bold"), height=34,
                      command=lambda g=group: self._toggle_collapse(g)).grid(row=0, column=0, padx=4, pady=3)
        cnt = ctk.CTkLabel(head, text="", text_color=MUTED, font=ctk.CTkFont(size=11))
        cnt.grid(row=0, column=1, sticky="w", padx=6)
        self.count_labels[group] = (cnt, all_items)
        rels = [m.rel for m in vis]
        ctk.CTkButton(head, text="Enable All", width=84, height=26, fg_color=TEAL, hover_color=TEAL_H, text_color="#04201C",
                      command=lambda r=rels: self.bg(self.engine.enable_many, r, done=lambda _: self.refresh_mods())
                      ).grid(row=0, column=2, padx=(0, 6))
        ctk.CTkButton(head, text="Disable All", width=84, height=26, fg_color=BORDER, hover_color="#2E3F63",
                      command=lambda r=rels: self.bg(self.engine.disable_many, r, done=lambda _: self.refresh_mods())
                      ).grid(row=0, column=3, padx=(0, 8))
        if not expanded:
            return
        for i, m in enumerate(vis, start=1):
            var = ctk.BooleanVar(value=m.enabled)
            sw = ctk.CTkSwitch(block, text=m.name, variable=var, progress_color=TEAL, button_color=TEXT,
                               button_hover_color=CYAN, text_color=TEXT,
                               command=lambda it=m, v=var: self._on_toggle(it, v))
            sw.grid(row=i, column=0, columnspan=3, sticky="w", padx=(22, 8), pady=4)

    def _toggle_collapse(self, group: str) -> None:
        self.collapsed.symmetric_difference_update({group})
        self.render_mods(self.groups)

    def _on_toggle(self, item, var) -> None:
        want = var.get()
        fn = self.engine.enable_mod if want else self.engine.disable_mod

        def done(ok):
            if not ok:
                var.set(not want)
            else:
                item.enabled = want
            self._update_counts()

        self.bg(fn, item.rel, done=done)

    def _update_counts(self) -> None:
        total = on = 0
        for group, items in self.groups.items():
            total += len(items)
            on += sum(1 for m in items if m.enabled)
        for group, (lbl, items) in self.count_labels.items():
            try:
                lbl.configure(text=f"{sum(1 for m in items if m.enabled)}/{len(items)} active")
            except tk.TclError:
                pass
        self.stat_label.configure(text=f"{on} active · {total} mods total · {len(self.groups)} groups")

    # ------------------------------------------------------------ toolbar actions
    def open_mods_folder(self) -> None:
        try:
            su.open_folder(self.cfg.mods_dir)
            self.log(f"Opening mods folder: {self.cfg.mods_dir}", "info")
        except Exception as exc:  # noqa: BLE001
            self.log(f"Failed to open folder: {exc}", "error")

    def enable_all(self) -> None:
        self.log("Running Enable All...", "info")
        self.bg(self.engine.enable_all, done=lambda _: self.refresh_mods())

    def disable_all(self) -> None:
        self.log("Running Disable All...", "info")
        self.bg(self.engine.disable_all, done=lambda _: self.refresh_mods())

    def restore_original(self) -> None:
        if not messagebox.askyesno("Restore Original",
                                   "Restore ALL original files from the backup folder to the game folder\n"
                                   "and disable all mods?", parent=self):
            return
        self.log("Running Restore Original...", "info")
        self.bg(self.engine.restore_all_original, done=lambda _: self.refresh_mods())

    def apply_changes(self) -> None:
        self.log("Apply Changes: syncing game files with the list of enabled mods...", "info")
        self.bg(self.engine.apply_enabled_mods, done=lambda _: self.refresh_mods())

    def launch_game(self) -> None:
        self.bg(self.engine.launch_game)

    # ------------------------------------------------------------ Settings page
    def _build_settings_page(self) -> None:
        page = ctk.CTkFrame(self.content, fg_color=BG, corner_radius=0)
        page.grid(row=0, column=0, sticky="nsew")
        self.pages["settings"] = page
        page.grid_columnconfigure(0, weight=1)
        page.grid_rowconfigure(1, weight=1)
        ctk.CTkLabel(page, text="Settings", font=ctk.CTkFont(size=26, weight="bold"), text_color=TEXT
                     ).grid(row=0, column=0, sticky="w", padx=24, pady=(22, 8))
        sc = ctk.CTkScrollableFrame(page, fg_color="transparent")
        sc.grid(row=1, column=0, sticky="nsew", padx=14)
        sc.grid_columnconfigure(0, weight=1)

        def card(title):
            f = ctk.CTkFrame(sc, fg_color=CARD, corner_radius=10, border_width=1, border_color=BORDER)
            f.grid(sticky="ew", padx=10, pady=8)
            f.grid_columnconfigure(1, weight=1)
            ctk.CTkLabel(f, text=title, font=ctk.CTkFont(size=14, weight="bold"), text_color=CYAN
                         ).grid(row=0, column=0, columnspan=3, sticky="w", padx=16, pady=(12, 6))
            return f

        c = self.cfg
        self.v_exe, self.v_mods, self.v_back = ctk.StringVar(value=c.game_exe), ctk.StringVar(value=c.mods_dir), ctk.StringVar(value=c.backups_dir)
        self.v_ext = ctk.StringVar(value=c.mod_ext)
        self.v_tray, self.v_beta = ctk.BooleanVar(value=c.minimize_to_tray), ctk.BooleanVar(value=c.include_beta)

        paths = card("Paths")
        for r, (lbl, var, kind) in enumerate([("Game Executable", self.v_exe, "file"), ("Mods Directory", self.v_mods, "dir"),
                                              ("Backups Directory", self.v_back, "dir")], start=1):
            ctk.CTkLabel(paths, text=lbl, text_color=TEXT).grid(row=r, column=0, sticky="w", padx=(16, 10), pady=6)
            ctk.CTkEntry(paths, textvariable=var, fg_color=SIDEBAR, border_color=BORDER).grid(row=r, column=1, sticky="ew", pady=6)
            ctk.CTkButton(paths, text="Browse", width=80, fg_color=CARD2, hover_color=BORDER,
                          command=lambda v=var, k=kind: self._browse(v, k)).grid(row=r, column=2, padx=12, pady=6)
        ctk.CTkLabel(paths, text="Mod Extension", text_color=TEXT).grid(row=4, column=0, sticky="w", padx=(16, 10), pady=(6, 14))
        ctk.CTkEntry(paths, textvariable=self.v_ext, width=140, fg_color=SIDEBAR, border_color=BORDER
                     ).grid(row=4, column=1, sticky="w", pady=(6, 14))

        beh = card("Behavior")
        ctk.CTkCheckBox(beh, text="Minimize to Tray when running", variable=self.v_tray, fg_color=TEAL, hover_color=TEAL_H
                        ).grid(row=1, column=0, columnspan=3, sticky="w", padx=16, pady=(4, 6))
        if not su.TRAY_AVAILABLE:
            ctk.CTkLabel(beh, text="pystray/Pillow are not installed - tray feature disabled.", text_color="#FBBF24"
                         ).grid(row=2, column=0, columnspan=3, sticky="w", padx=16)
        ctk.CTkLabel(beh, text="Install mode: PERMANENT (Direct Apply & Manual Restore).", text_color=MUTED
                     ).grid(row=3, column=0, columnspan=3, sticky="w", padx=16, pady=(2, 12))

        sh = card("Desktop Shortcuts")
        ctk.CTkButton(sh, text="Create Normal Shortcut", fg_color=CARD2, hover_color=BORDER,
                      command=lambda: self._shortcut(False)).grid(row=1, column=0, padx=16, pady=(4, 14), sticky="w")
        ctk.CTkButton(sh, text="Create Direct Launch Shortcut", fg_color=CARD2, hover_color=BORDER,
                      command=lambda: self._shortcut(True)).grid(row=1, column=1, padx=4, pady=(4, 14), sticky="w")

        up = card("Updates")
        ctk.CTkLabel(up, text=f"Current version: {su.APP_VERSION}", text_color=TEXT).grid(row=1, column=0, sticky="w", padx=16, pady=4)
        ctk.CTkCheckBox(up, text="Include Beta Releases", variable=self.v_beta, fg_color=TEAL, hover_color=TEAL_H
                        ).grid(row=1, column=1, sticky="w", padx=10)
        ctk.CTkButton(up, text="Check for Updates", fg_color=CARD2, hover_color=BORDER, command=self.check_updates
                      ).grid(row=1, column=2, padx=12)
        self.update_label = ctk.CTkLabel(up, text="", text_color=MUTED)
        self.update_label.grid(row=2, column=0, columnspan=3, sticky="w", padx=16, pady=(2, 12))

        ctk.CTkButton(page, text="Save", height=40, width=140, fg_color=TEAL, hover_color=TEAL_H, text_color="#04201C",
                      font=ctk.CTkFont(size=14, weight="bold"), command=self.save_settings
                      ).grid(row=2, column=0, sticky="e", padx=28, pady=14)

    def _browse(self, var, kind) -> None:
        if kind == "file":
            p = filedialog.askopenfilename(parent=self, title="Select StellaSora.exe",
                                           filetypes=[("Executable", "*.exe"), ("All files", "*.*")])
        else:
            p = filedialog.askdirectory(parent=self, title="Select folder")
        if p:
            var.set(str(Path(p)))

    def save_settings(self) -> None:
        try:
            ext = self.v_ext.get().strip().lower() or ".unity3d"
            c = self.cfg
            c.game_exe, c.mods_dir, c.backups_dir = self.v_exe.get().strip(), self.v_mods.get().strip(), self.v_back.get().strip()
            c.mod_ext = ext if ext.startswith(".") else "." + ext
            c.minimize_to_tray, c.include_beta = self.v_tray.get(), self.v_beta.get()
            for d in (c.mods_dir, c.backups_dir):
                if d:
                    Path(d).mkdir(parents=True, exist_ok=True)
            if self.cfgm.save():
                self.log("Settings saved to config.json.", "ok")
            self.engine.reload()
            self.refresh_mods()
        except OSError as exc:
            self.log(f"Failed to save settings: {exc}", "error")

    def _shortcut(self, direct: bool) -> None:
        name = f"{su.APP_NAME} (Direct Launch)" if direct else su.APP_NAME
        self.bg(su.create_shortcut, name, direct, done=lambda p: self.log(f"Shortcut created: {p}", "ok") if p else None)

    def check_updates(self) -> None:
        self.update_label.configure(text="Checking for updates...")
        self.log("Checking for updates...", "info")
        self.bg(su.check_for_updates, self.v_beta.get(), done=self._on_update_result)

    def _on_update_result(self, res) -> None:
        if res is None:
            self.update_label.configure(text="Update check failed (see Console Log).")
            return
        if res["latest"] is None:
            txt = "No releases found."
        elif res["available"]:
            txt = f"New version available: {res['latest']}"
            self.log(f"{txt} - {res['url']}", "ok")
            if messagebox.askyesno("Update available", f"{txt}\nOpen the release page?", parent=self):
                webbrowser.open(res["url"])
        else:
            txt = f"You are up to date ({su.APP_VERSION})."
        self.update_label.configure(text=txt)
        self.log(txt, "info")

    # ------------------------------------------------------------ Console page
    def _build_console_page(self) -> None:
        page = ctk.CTkFrame(self.content, fg_color=BG, corner_radius=0)
        page.grid(row=0, column=0, sticky="nsew")
        self.pages["console"] = page
        page.grid_columnconfigure(0, weight=1)
        page.grid_rowconfigure(1, weight=1)
        top = ctk.CTkFrame(page, fg_color="transparent")
        top.grid(row=0, column=0, sticky="ew", padx=24, pady=(22, 8))
        top.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(top, text="Console Log", font=ctk.CTkFont(size=26, weight="bold"), text_color=TEXT).grid(row=0, column=0, sticky="w")
        ctk.CTkButton(top, text="Clear", width=80, fg_color=CARD2, hover_color=BORDER, command=self._clear_logs).grid(row=0, column=1)
        self._make_console(page).grid(row=1, column=0, sticky="nsew", padx=24, pady=(0, 22))

    def _clear_logs(self) -> None:
        for tb in self.consoles:
            tb.configure(state="normal")
            tb.delete("1.0", "end")
            tb.configure(state="disabled")

    # ------------------------------------------------------------ tray / window
    def _on_unmap(self, event) -> None:
        if event.widget is self and self.cfg.minimize_to_tray and su.TRAY_AVAILABLE:
            if self._unmap_job:  # debounce: Unmap can fire several times in a row
                self.after_cancel(self._unmap_job)
            self._unmap_job = self.after(80, self._maybe_hide)

    def _maybe_hide(self) -> None:
        self._unmap_job = None
        if self.state() == "iconic":
            self.hide_to_tray()

    def on_close(self) -> None:
        if self.cfg.minimize_to_tray and su.TRAY_AVAILABLE:
            self.hide_to_tray()
        else:
            self.quit_app()

    def hide_to_tray(self) -> None:
        self.withdraw()
        if not self.tray:
            self.tray = su.TrayController(on_show=lambda: self.ui_q.put(self.show_window),
                                          on_launch=lambda: self.ui_q.put(self.launch_game),
                                          on_exit=lambda: self.ui_q.put(self.quit_app))
            self.tray.start()
            self.log("Application hidden to the system tray.", "info")

    def show_window(self) -> None:
        if self.tray:
            self.tray.stop()
            self.tray = None
        self.deiconify()
        self.state("normal")
        self.lift()
        self.focus_force()

    def quit_app(self) -> None:
        if self.tray:
            self.tray.stop()
        self.executor.shutdown(wait=False, cancel_futures=True)
        self.destroy()


def run_headless_launch() -> None:
    """--launch-game: apply enabled mods from config.json, then launch the game (no GUI)."""
    log_file = app_dir() / "manager.log"

    def log(msg, level="info"):
        try:
            with log_file.open("a", encoding="utf-8") as f:
                f.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {level.upper():<5} {msg}\n")
        except OSError:
            pass

    cfgm = ConfigManager(log=log)
    cfgm.load()
    engine = ModEngine(cfgm, log)
    try:
        engine.apply_enabled_mods()
        engine.launch_game()
    except Exception as exc:  # noqa: BLE001
        log(f"Direct launch failed: {exc}", "error")
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror(su.APP_NAME, f"Direct launch failed:\n{exc}\n\nDetails: {log_file}")
        root.destroy()


def acquire_single_instance():
    """Return None if another Mod Manager instance is already running (Windows named mutex)."""
    try:
        import ctypes
        handle = ctypes.windll.kernel32.CreateMutexW(None, False, "Local\\StellaSoraModManager_SingleInstance")
        if ctypes.windll.kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
            return None
        return handle
    except Exception:  # not on Windows / unavailable: do not block startup
        return True


if __name__ == "__main__":
    if "--launch-game" in sys.argv:
        run_headless_launch()
    else:
        _instance = acquire_single_instance()
        if _instance is None:
            _root = tk.Tk()
            _root.withdraw()
            messagebox.showinfo(su.APP_NAME, "Mod Manager is already running.\nCheck the system tray or the taskbar.")
            _root.destroy()
            sys.exit(0)
        App().mainloop()

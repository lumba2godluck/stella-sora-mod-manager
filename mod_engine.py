"""Mod engine: scan, enable/disable, apply, restore, launch (PERMANENT mode)."""
from __future__ import annotations

import os
import shutil
import subprocess
import threading
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional

from config_manager import ConfigManager

LogFn = Callable[..., None]
ROOT_GROUP = "(Root)"


class EngineError(Exception):
    pass


@dataclass
class ModItem:
    rel: str       # posix path relative to mods_dir
    name: str
    group: str
    enabled: bool
    path: Path


class ModEngine:
    def __init__(self, cfgm: ConfigManager, log: LogFn):
        self.cfgm = cfgm
        self.log = log
        self.lock = threading.RLock()
        self._index: Optional[Dict[str, List[Path]]] = None

    # ---------- helpers ----------
    @property
    def cfg(self):
        return self.cfgm.cfg

    def reload(self) -> None:
        with self.lock:
            self._index = None

    @property
    def mods_dir(self) -> Path:
        return Path(self.cfg.mods_dir)

    @property
    def backups_dir(self) -> Path:
        return Path(self.cfg.backups_dir)

    @property
    def ext(self) -> str:
        e = (self.cfg.mod_ext or ".unity3d").strip().lower()
        return e if e.startswith(".") else "." + e

    def game_root(self) -> Path:
        exe = self.cfg.game_exe.strip()
        if not exe or not Path(exe).is_file():
            raise EngineError("Game Executable is not set or the file was not found (see Settings).")
        return Path(exe).parent

    def _get_index(self, force: bool = False) -> Dict[str, List[Path]]:
        """Index of file name -> list of target paths in the game folder."""
        if self._index is not None and not force:
            return self._index
        root = self.game_root()
        skip = set()
        for d in (self.mods_dir, self.backups_dir):
            try:
                skip.add(d.resolve())
            except OSError:
                pass
        idx: Dict[str, List[Path]] = {}
        for dp, dn, fn in os.walk(root):
            base = Path(dp)
            keep = []
            for d in dn:
                try:
                    if (base / d).resolve() in skip:
                        continue
                except OSError:
                    pass
                keep.append(d)
            dn[:] = keep
            for f in fn:
                if f.lower().endswith(self.ext):
                    idx.setdefault(f.lower(), []).append(base / f)
        self._index = idx
        self.log(f"Game index built: {sum(len(v) for v in idx.values())} '{self.ext}' files in {root}", "info")
        return idx

    def _targets(self, rel: str) -> List[Path]:
        return self._get_index().get(Path(rel).name.lower(), [])

    def _backup_path(self, target: Path) -> Path:
        return self.backups_dir / target.relative_to(self.game_root())

    @staticmethod
    def _same(a: Path, b: Path) -> bool:
        try:
            sa, sb = a.stat(), b.stat()
            return sa.st_size == sb.st_size and sa.st_mtime_ns == sb.st_mtime_ns
        except OSError:
            return False

    def _backup(self, target: Path) -> None:
        b = self._backup_path(target)
        if b.exists():
            return  # original is already backed up and is never overwritten
        b.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(target, b)
        self.log(f"Backup: {target.name} -> {b}", "info")

    def _copy(self, src: Path, dst: Path) -> bool:
        if dst.exists() and self._same(src, dst):
            return False
        shutil.copy2(src, dst)
        return True

    def _restore(self, target: Path) -> bool:
        b = self._backup_path(target)
        if not b.exists():
            return False
        if target.exists() and self._same(b, target):
            return False
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(b, target)
        return True

    def _desired_map(self) -> Dict[Path, Path]:
        """target -> source of the active mod (the most recently enabled mod wins)."""
        desired: Dict[Path, Path] = {}
        for rel in self.cfg.enabled_mods:
            src = self.mods_dir / rel
            if not src.is_file():
                self.log(f"Enabled mod not found on disk: {rel}", "warn")
                continue
            for t in self._targets(rel):
                desired[t] = src
        return desired

    def _sync(self, targets: Iterable[Path]):
        desired = self._desired_map()
        applied = restored = errors = 0
        for t in sorted(set(targets)):
            try:
                if t in desired:
                    self._backup(t)
                    if self._copy(desired[t], t):
                        applied += 1
                        self.log(f"Apply: {desired[t].name} -> {t}", "ok")
                elif self._restore(t):
                    restored += 1
                    self.log(f"Restore: {t.name}", "ok")
            except PermissionError:
                errors += 1
                self.log(f"Access denied: {t}. Close the game or run as Administrator.", "error")
            except OSError as exc:
                errors += 1
                self.log(f"Failed to process {t.name}: {exc}", "error")
        return applied, restored, errors

    # ---------- scan ----------
    def scan_mods(self) -> "OrderedDict[str, List[ModItem]]":
        with self.lock:
            self.mods_dir.mkdir(parents=True, exist_ok=True)
            enabled = set(self.cfg.enabled_mods)
            groups: "OrderedDict[str, List[ModItem]]" = OrderedDict()
            try:
                files = sorted(p for p in self.mods_dir.rglob("*") if p.is_file() and p.suffix.lower() == self.ext)
            except OSError as exc:
                raise EngineError(f"Failed to scan mods directory: {exc}")
            for p in files:
                rel = p.relative_to(self.mods_dir)
                group = rel.parent.as_posix()
                group = ROOT_GROUP if group == "." else group
                relp = rel.as_posix()
                groups.setdefault(group, []).append(ModItem(relp, p.name, group, relp in enabled, p))
            self.log(f"Scan complete: {len(files)} mods in {len(groups)} groups.", "info")
            return groups

    def _all_rels(self) -> List[str]:
        return [m.rel for items in self.scan_mods().values() for m in items]

    # ---------- enable / disable ----------
    def enable_many(self, rels: Iterable[str]) -> List[str]:
        with self.lock:
            self._get_index(force=True)
            ok = []
            for rel in rels:
                if self._targets(rel):
                    ok.append(rel)
                else:
                    self.log(f"[SKIP] {rel}: no game file with the same name.", "warn")
            self.cfg.enabled_mods = [r for r in self.cfg.enabled_mods if r not in ok] + ok
            self.cfgm.save()
            a, r, e = self._sync(t for rel in ok for t in self._targets(rel))
            self.log(f"Enable complete: {len(ok)} mods, {a} files applied, {e} errors.", "ok" if not e else "warn")
            return ok

    def disable_many(self, rels: Iterable[str]) -> bool:
        with self.lock:
            rels = set(rels)
            self._get_index(force=True)
            self.cfg.enabled_mods = [r for r in self.cfg.enabled_mods if r not in rels]
            self.cfgm.save()
            a, r, e = self._sync(t for rel in rels for t in self._targets(rel))
            self.log(f"Disable complete: {len(rels)} mods, {r} files restored, {a} replaced by another mod, {e} errors.",
                     "ok" if not e else "warn")
            return True

    def enable_mod(self, rel: str) -> bool:
        return bool(self.enable_many([rel]))

    def disable_mod(self, rel: str) -> bool:
        return self.disable_many([rel])

    def enable_all(self) -> List[str]:
        with self.lock:
            return self.enable_many(self._all_rels())

    def disable_all(self) -> bool:
        with self.lock:
            return self.disable_many(set(self._all_rels()) | set(self.cfg.enabled_mods))

    # ---------- apply / restore ----------
    def apply_enabled_mods(self) -> int:
        """Sync all game files with the list of enabled mods in config.json."""
        with self.lock:
            idx = self._get_index(force=True)
            names = {Path(r).name.lower() for r in set(self._all_rels()) | set(self.cfg.enabled_mods)}
            targets = [t for n in names for t in idx.get(n, [])]
            a, r, e = self._sync(targets)
            self.log(f"Apply complete: {a} applied, {r} restored, {e} errors.", "ok" if not e else "warn")
            return a

    def restore_all_original(self) -> int:
        with self.lock:
            root = self.game_root()
            if not self.backups_dir.exists():
                self.log("Backup folder is empty, nothing to restore.", "warn")
                return 0
            n = errors = 0
            for f in self.backups_dir.rglob("*"):
                if not f.is_file():
                    continue
                t = root / f.relative_to(self.backups_dir)
                try:
                    if not (t.exists() and self._same(f, t)):
                        t.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(f, t)
                        n += 1
                        self.log(f"Restore: {t.name}", "ok")
                except OSError as exc:
                    errors += 1
                    self.log(f"Failed to restore {t.name}: {exc}", "error")
            self.cfg.enabled_mods = []
            self.cfgm.save()
            self.log(f"Restore Original complete: {n} files restored, {errors} errors. All mods disabled.",
                     "ok" if not errors else "warn")
            return n

    # ---------- launch ----------
    def launch_game(self) -> bool:
        exe = Path(self.cfg.game_exe.strip())
        if not exe.is_file():
            raise EngineError("StellaSora.exe not found. Set it in Settings.")
        subprocess.Popen([str(exe)], cwd=str(exe.parent))
        self.log(f"Game launched: {exe}", "ok")
        return True

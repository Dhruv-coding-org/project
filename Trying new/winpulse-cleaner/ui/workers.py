"""Background QThread workers so UI stays 100% responsive during scans and cleanup."""

from __future__ import annotations

from typing import List, Sequence

from PySide6.QtCore import QThread, Signal

from core.duplicates import DuplicateScanResult, scan_duplicates
from core.memory_cleaner import MemoryOptimizeResult, optimize_memory
from core.safety import DeleteResult, delete_permanently, move_to_recycle_bin
from core.shadow_cleaner import (
    ShadowCleanResult,
    clean_older_shadow_copies_keep_latest,
    list_shadow_copies,
)
from core.temp_cleaner import (
    CleanOutcome,
    JunkCategory,
    clean_junk_categories,
    scan_junk_categories,
)


class DuplicateScanWorker(QThread):
    progress = Signal(str, int)
    finished_scan = Signal(object)

    def __init__(
        self,
        roots: Sequence[str],
        keep_rule: str,
        include_folders: bool,
        include_empty: bool,
    ) -> None:
        super().__init__()
        self.roots = list(roots)
        self.keep_rule = keep_rule
        self.include_folders = include_folders
        self.include_empty = include_empty
        self._cancelled = False

    def cancel(self) -> None:
        self._cancelled = True

    def run(self) -> None:
        res: DuplicateScanResult = scan_duplicates(
            roots=self.roots,
            keep_rule=self.keep_rule,
            include_folders=self.include_folders,
            include_empty_folders=self.include_empty,
            progress_cb=lambda msg, pct: self.progress.emit(msg, pct),
            cancel_check=lambda: self._cancelled,
        )
        self.finished_scan.emit(res)


class DeletePathsWorker(QThread):
    progress = Signal(str, int)
    finished_delete = Signal(object)

    def __init__(self, paths: Sequence[str], permanent: bool = False) -> None:
        super().__init__()
        self.paths = list(paths)
        self.permanent = permanent

    def run(self) -> None:
        fn = delete_permanently if self.permanent else move_to_recycle_bin
        res: DeleteResult = fn(
            self.paths,
            progress_cb=lambda msg, pct: self.progress.emit(msg, pct),
        )
        self.finished_delete.emit(res)


class JunkScanWorker(QThread):
    progress = Signal(str, int)
    finished_scan = Signal(list)

    def run(self) -> None:
        cats: List[JunkCategory] = scan_junk_categories(
            progress_cb=lambda msg, pct: self.progress.emit(msg, pct)
        )
        self.finished_scan.emit(cats)


class JunkCleanWorker(QThread):
    progress = Signal(str, int)
    finished_clean = Signal(object)

    def __init__(self, categories: Sequence[JunkCategory], permanent: bool = True) -> None:
        super().__init__()
        self.categories = list(categories)
        self.permanent = permanent

    def run(self) -> None:
        out: CleanOutcome = clean_junk_categories(
            self.categories,
            progress_cb=lambda msg, pct: self.progress.emit(msg, pct),
            permanent=self.permanent,
        )
        self.finished_clean.emit(out)


class ShadowListWorker(QThread):
    finished_list = Signal(list, list, object)

    def run(self) -> None:
        shadows, storage, err = list_shadow_copies()
        self.finished_list.emit(shadows, storage, err)


class ShadowCleanWorker(QThread):
    finished_clean = Signal(object)

    def run(self) -> None:
        res: ShadowCleanResult = clean_older_shadow_copies_keep_latest()
        self.finished_clean.emit(res)


class MemoryOptimizeWorker(QThread):
    finished_opt = Signal(object)

    def run(self) -> None:
        res: MemoryOptimizeResult = optimize_memory()
        self.finished_opt.emit(res)

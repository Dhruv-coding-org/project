"""Exact duplicate file (Size + Partial Hash + SHA-256) and duplicate folder detector."""

from __future__ import annotations

import hashlib
import os
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Set, Tuple

from .safety import (
    is_protected_file,
    is_protected_path,
    load_exclusions,
)

PARTIAL_CHUNK_SIZE = 65536  # 64 KB head + 64 KB tail
FULL_CHUNK_SIZE = 1048576   # 1 MB streaming read


@dataclass
class FileEntry:
    """Represents a single scanned file."""

    path: str
    size: int
    mtime: float
    sha256: str = ""
    is_original: bool = False


@dataclass
class DuplicateGroup:
    """A group of identical files or folders, with one marked as the original to keep."""

    item_type: str  # "file" or "folder"
    content_hash: str
    unit_size: int
    entries: List[FileEntry] = field(default_factory=list)

    @property
    def reclaimable_bytes(self) -> int:
        """Total bytes that can be freed by deleting all non-original copies."""
        return sum(e.size for e in self.entries if not e.is_original)

    @property
    def duplicate_count(self) -> int:
        return sum(1 for e in self.entries if not e.is_original)


@dataclass
class DuplicateScanResult:
    """Complete result of a duplicate scan."""

    file_groups: List[DuplicateGroup]
    folder_groups: List[DuplicateGroup]
    empty_folders: List[str]
    scanned_files: int
    scanned_dirs: int
    skipped_errors: int

    @property
    def total_reclaimable_bytes(self) -> int:
        return sum(g.reclaimable_bytes for g in self.file_groups) + sum(
            g.reclaimable_bytes for g in self.folder_groups
        )


def _partial_hash(path: str, size: int) -> str:
    """Compute a fast partial SHA-256 over the first and last 64 KB of a file."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        h.update(f.read(PARTIAL_CHUNK_SIZE))
        if size > PARTIAL_CHUNK_SIZE * 2:
            f.seek(max(0, size - PARTIAL_CHUNK_SIZE))
            h.update(f.read(PARTIAL_CHUNK_SIZE))
        elif size > PARTIAL_CHUNK_SIZE:
            h.update(f.read())
    return h.hexdigest()


def _full_sha256(path: str) -> str:
    """Stream full file contents to compute exact SHA-256."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(FULL_CHUNK_SIZE)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _mark_original(entries: List[FileEntry], rule: str = "newest") -> List[FileEntry]:
    """Mark exactly one entry as original (`is_original=True`) according to the chosen rule."""
    if not entries:
        return entries

    for e in entries:
        e.is_original = False

    if rule == "oldest":
        chosen = min(entries, key=lambda e: (e.mtime, len(e.path), e.path.lower()))
    elif rule == "shortest":
        chosen = min(entries, key=lambda e: (len(e.path), -e.mtime, e.path.lower()))
    else:  # "newest" (default per user preference)
        chosen = max(entries, key=lambda e: (e.mtime, -len(e.path)))

    chosen.is_original = True
    # Put original first, then duplicates sorted by path
    ordered = [chosen] + sorted((e for e in entries if e is not chosen), key=lambda e: e.path.lower())
    return ordered


def scan_duplicates(
    roots: Sequence[str],
    keep_rule: str = "newest",
    min_file_size: int = 1,
    include_folders: bool = True,
    include_empty_folders: bool = True,
    progress_cb: Optional[Callable[[str, int], None]] = None,
    cancel_check: Optional[Callable[[], bool]] = None,
) -> DuplicateScanResult:
    """Scan selected drives/folders for exact duplicate files, duplicate folders, and empty folders."""
    exclusions = load_exclusions()
    excluded_paths = exclusions.get("paths", [])
    excluded_exts = set(exclusions.get("extensions", []))

    size_buckets: Dict[int, List[Tuple[str, float]]] = defaultdict(list)
    scanned_files = 0
    scanned_dirs = 0
    skipped_errors = 0

    # Track directory structure for duplicate folder & empty folder detection
    dir_files: Dict[str, List[Tuple[str, int, float]]] = defaultdict(list)
    dir_subdirs: Dict[str, List[str]] = defaultdict(list)
    all_scanned_dirs: List[str] = []

    def is_cancelled() -> bool:
        return bool(cancel_check and cancel_check())

    # Stage 1: Walk directories safely
    for root_raw in roots:
        if is_cancelled():
            break
        root_path = os.path.normpath(root_raw)
        if not os.path.exists(root_path):
            continue

        for dirpath, dirnames, filenames in os.walk(root_path, topdown=True, followlinks=False):
            if is_cancelled():
                break

            # Prune protected & excluded subdirectories in-place before descending
            safe_subdirs: List[str] = []
            for d in dirnames:
                full_d = os.path.join(dirpath, d)
                if not os.path.islink(full_d) and not is_protected_path(full_d, excluded_paths):
                    safe_subdirs.append(d)
            dirnames[:] = safe_subdirs

            # Skip root itself from being treated as a removable folder
            is_drive_root = len(Path(dirpath).parts) <= 1
            if not is_drive_root and not is_protected_path(dirpath, excluded_paths):
                scanned_dirs += 1
                all_scanned_dirs.append(dirpath)
                dir_subdirs[dirpath] = [os.path.join(dirpath, d) for d in safe_subdirs]

            for fname in filenames:
                if is_cancelled():
                    break
                fpath = os.path.join(dirpath, fname)
                try:
                    if os.path.islink(fpath):
                        continue
                    st = os.stat(fpath)
                    fsize = st.st_size
                    mtime = st.st_mtime
                    scanned_files += 1

                    if not is_drive_root and not is_protected_path(dirpath, excluded_paths):
                        dir_files[dirpath].append((fname, fsize, mtime))

                    if fsize < min_file_size:
                        continue
                    if is_protected_file(fpath, excluded_exts):
                        continue

                    size_buckets[fsize].append((fpath, mtime))
                except OSError:
                    skipped_errors += 1

            if progress_cb and scanned_files % 500 == 0:
                progress_cb(f"Scanning files ({scanned_files:,} checked)...", 15)

    # Stage 2: Partial hash on same-size candidates
    candidate_groups = [items for items in size_buckets.values() if len(items) > 1]
    partial_buckets: Dict[Tuple[int, str], List[Tuple[str, float]]] = defaultdict(list)

    total_candidates = sum(len(g) for g in candidate_groups) or 1
    processed = 0
    for items in candidate_groups:
        if is_cancelled():
            break
        size = os.path.getsize(items[0][0]) if os.path.exists(items[0][0]) else 0
        for fpath, mtime in items:
            if is_cancelled():
                break
            try:
                phash = _partial_hash(fpath, size)
                partial_buckets[(size, phash)].append((fpath, mtime))
            except OSError:
                skipped_errors += 1
            processed += 1
            if progress_cb and processed % 100 == 0:
                pct = 20 + int((processed / total_candidates) * 35)
                progress_cb(f"Quick-hashing candidates ({processed:,}/{total_candidates:,})...", pct)

    # Stage 3: Full SHA-256 hash on partial-hash collisions
    full_buckets: Dict[Tuple[int, str], List[FileEntry]] = defaultdict(list)
    file_hash_cache: Dict[str, str] = {}
    partial_collisions = [items for items in partial_buckets.values() if len(items) > 1]
    total_full = sum(len(g) for g in partial_collisions) or 1
    processed_full = 0

    for items in partial_collisions:
        if is_cancelled():
            break
        for fpath, mtime in items:
            if is_cancelled():
                break
            try:
                fsize = os.path.getsize(fpath)
                fhash = _full_sha256(fpath)
                file_hash_cache[fpath] = fhash
                full_buckets[(fsize, fhash)].append(
                    FileEntry(path=fpath, size=fsize, mtime=mtime, sha256=fhash)
                )
            except OSError:
                skipped_errors += 1
            processed_full += 1
            if progress_cb and processed_full % 50 == 0:
                pct = 55 + int((processed_full / total_full) * 35)
                progress_cb(f"Verifying SHA-256 ({processed_full:,}/{total_full:,})...", pct)

    file_groups: List[DuplicateGroup] = []
    for (fsize, fhash), entries in full_buckets.items():
        if len(entries) > 1:
            ordered = _mark_original(entries, keep_rule)
            file_groups.append(
                DuplicateGroup(
                    item_type="file",
                    content_hash=fhash,
                    unit_size=fsize,
                    entries=ordered,
                )
            )
    file_groups.sort(key=lambda g: g.reclaimable_bytes, reverse=True)

    # Stage 4: Duplicate folders & empty folders (bottom-up Merkle signature)
    folder_groups: List[DuplicateGroup] = []
    empty_folders: List[str] = []

    if (include_folders or include_empty_folders) and not is_cancelled():
        if progress_cb:
            progress_cb("Analyzing duplicate & empty folders...", 92)

        dir_sig: Dict[str, Tuple[str, int, float]] = {}  # dir -> (merkle_hash, total_size, max_mtime)
        # Process deepest directories first
        for dpath in sorted(all_scanned_dirs, key=lambda p: len(Path(p).parts), reverse=True):
            if is_cancelled():
                break
            files_here = dir_files.get(dpath, [])
            subdirs_here = dir_subdirs.get(dpath, [])

            if not files_here and not subdirs_here:
                if include_empty_folders:
                    empty_folders.append(dpath)
                dir_sig[dpath] = ("EMPTY", 0, 0.0)
                continue

            # If any direct subdir was empty-only and has no files, check recursively
            h = hashlib.sha256()
            total_size = 0
            max_mtime = 0.0
            has_content = False

            for fname, fsize, mtime in sorted(files_here, key=lambda x: x[0].lower()):
                has_content = True
                full_fp = os.path.join(dpath, fname)
                fhash = file_hash_cache.get(full_fp)
                if fhash is None:
                    try:
                        fhash = _full_sha256(full_fp) if fsize > 0 else "0"
                    except OSError:
                        fhash = "ERR"
                h.update(f"F:{fname.lower()}:{fsize}:{fhash}\n".encode("utf-8", errors="replace"))
                total_size += fsize
                if mtime > max_mtime:
                    max_mtime = mtime

            for sub in sorted(subdirs_here, key=lambda p: os.path.basename(p).lower()):
                sub_sig, sub_size, sub_mtime = dir_sig.get(sub, ("ERR", 0, 0.0))
                if sub_sig != "EMPTY":
                    has_content = True
                h.update(f"D:{os.path.basename(sub).lower()}:{sub_sig}\n".encode("utf-8", errors="replace"))
                total_size += sub_size
                if sub_mtime > max_mtime:
                    max_mtime = sub_mtime

            if not has_content:
                if include_empty_folders and not subdirs_here:
                    empty_folders.append(dpath)
                dir_sig[dpath] = ("EMPTY", 0, 0.0)
            else:
                dir_sig[dpath] = (h.hexdigest(), total_size, max_mtime)

        if include_folders:
            folder_buckets: Dict[Tuple[str, int], List[FileEntry]] = defaultdict(list)
            for dpath, (sig, tsize, max_mt) in dir_sig.items():
                if sig not in ("EMPTY", "ERR") and tsize > 0:
                    folder_buckets[(sig, tsize)].append(
                        FileEntry(path=dpath, size=tsize, mtime=max_mt, sha256=sig)
                    )

            # Avoid reporting child folders if their parent folders are already identical duplicates
            dup_folder_paths: Set[str] = {
                e.path for entries in folder_buckets.values() if len(entries) > 1 for e in entries
            }
            for (sig, tsize), entries in folder_buckets.items():
                if len(entries) > 1:
                    all_parents_also_dups = all(
                        os.path.dirname(e.path) in dup_folder_paths for e in entries
                    )
                    if all_parents_also_dups:
                        continue
                    ordered = _mark_original(entries, keep_rule)
                    folder_groups.append(
                        DuplicateGroup(
                            item_type="folder",
                            content_hash=sig,
                            unit_size=tsize,
                            entries=ordered,
                        )
                    )
            folder_groups.sort(key=lambda g: g.reclaimable_bytes, reverse=True)

    if progress_cb:
        progress_cb("Duplicate scan complete.", 100)

    return DuplicateScanResult(
        file_groups=file_groups,
        folder_groups=folder_groups,
        empty_folders=sorted(empty_folders),
        scanned_files=scanned_files,
        scanned_dirs=scanned_dirs,
        skipped_errors=skipped_errors,
    )

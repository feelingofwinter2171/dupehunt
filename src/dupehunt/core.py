"""Core duplicate-finding logic.

Strategy (fast to slow, so most files never get fully read):
  1. group by file size
  2. group by hash of the first 64 KiB
  3. group by full-content hash
"""
from __future__ import annotations

import fnmatch
import hashlib
import os
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Iterator

PARTIAL_BYTES = 64 * 1024
CHUNK = 1024 * 1024


@dataclass
class DuplicateGroup:
    size: int
    digest: str
    paths: list[Path] = field(default_factory=list)

    @property
    def wasted(self) -> int:
        """Bytes reclaimable by keeping only one copy."""
        return self.size * (len(self.paths) - 1)


def iter_files(
    roots: Iterable[Path],
    min_size: int = 1,
    exclude: Iterable[str] = (),
    follow_symlinks: bool = False,
) -> Iterator[Path]:
    exclude = list(exclude)
    seen_inodes: set[tuple[int, int]] = set()
    for root in roots:
        root = Path(root)
        if root.is_file():
            candidates = [(str(root.parent), [], [root.name])]
        else:
            candidates = os.walk(root, followlinks=follow_symlinks)
        for dirpath, dirnames, filenames in candidates:
            dirnames[:] = [
                d for d in dirnames
                if not any(fnmatch.fnmatch(d, pat) for pat in exclude)
            ]
            for name in filenames:
                if any(fnmatch.fnmatch(name, pat) for pat in exclude):
                    continue
                path = Path(dirpath) / name
                try:
                    if path.is_symlink() and not follow_symlinks:
                        continue
                    st = path.stat()
                except OSError:
                    continue
                if not path.is_file() or st.st_size < min_size:
                    continue
                # Skip hardlinks to a file we've already seen: they're the
                # same data on disk, not real duplicates.
                key = (st.st_dev, st.st_ino)
                if st.st_ino and key in seen_inodes:
                    continue
                seen_inodes.add(key)
                yield path


def _hash(path: Path, limit: int | None = None) -> str | None:
    h = hashlib.blake2b(digest_size=20)
    try:
        with open(path, "rb") as f:
            if limit is not None:
                h.update(f.read(limit))
            else:
                while chunk := f.read(CHUNK):
                    h.update(chunk)
    except OSError:
        return None
    return h.hexdigest()


def find_duplicates(
    roots: Iterable[Path | str],
    min_size: int = 1,
    exclude: Iterable[str] = (),
    follow_symlinks: bool = False,
) -> list[DuplicateGroup]:
    """Return groups of identical files, largest reclaimable space first."""
    by_size: dict[int, list[Path]] = defaultdict(list)
    for p in iter_files([Path(r) for r in roots], min_size, exclude, follow_symlinks):
        by_size[p.stat().st_size].append(p)

    groups: list[DuplicateGroup] = []
    for size, same_size in by_size.items():
        if len(same_size) < 2:
            continue
        by_partial: dict[str, list[Path]] = defaultdict(list)
        for p in same_size:
            if (d := _hash(p, PARTIAL_BYTES)) is not None:
                by_partial[d].append(p)
        for candidates in by_partial.values():
            if len(candidates) < 2:
                continue
            if size <= PARTIAL_BYTES:
                # Partial hash already covered the whole file.
                full = {_hash(candidates[0], PARTIAL_BYTES): candidates}
            else:
                full = defaultdict(list)
                for p in candidates:
                    if (d := _hash(p)) is not None:
                        full[d].append(p)
            for digest, paths in full.items():
                if len(paths) > 1:
                    groups.append(DuplicateGroup(size, digest, sorted(paths)))

    groups.sort(key=lambda g: g.wasted, reverse=True)
    return groups


def choose_keeper(paths: list[Path], strategy: str) -> Path:
    """Pick which copy to keep."""
    if strategy == "oldest":
        return min(paths, key=lambda p: p.stat().st_mtime)
    if strategy == "newest":
        return max(paths, key=lambda p: p.stat().st_mtime)
    if strategy == "shortest":
        return min(paths, key=lambda p: (len(str(p)), str(p)))
    return paths[0]  # "first": alphabetical


def human_size(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"

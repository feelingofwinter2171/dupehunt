# dupehunt

A fast, dependency-free command-line tool that finds duplicate files and (optionally) cleans them up, safely.

## Why

Disks fill up with copies: downloads, photo backups, node_modules snapshots, "final_v2_REAL.pdf". `dupehunt` finds files with identical *content* regardless of name, and tells you how much space you'd get back.

## How it works

To avoid reading every file in full, it narrows candidates in stages:

1. Group by file size
2. Group by hash of the first 64 KiB
3. Confirm with a full BLAKE2b hash

Hardlinks to the same inode are not counted as duplicates (they use no extra space).

## Install

```bash
pip install .          # from a clone of this repo
# or run without installing:
PYTHONPATH=src python -m dupehunt --help
```

Requires Python 3.9+. No third-party dependencies.

## Usage

```bash
# Report duplicates
dupehunt ~/Downloads ~/Pictures

# Ignore tiny files and skip some paths
dupehunt . --min-size 1024 -x .git -x node_modules -x '*.tmp'

# JSON for scripting
dupehunt . --json | jq '.total_wasted'

# Dry-run a delete, keeping the oldest copy in each group
dupehunt ~/Pictures --delete --keep oldest

# ...then do it for real
dupehunt ~/Pictures --delete --keep oldest --yes

# Replace duplicates with hardlinks instead of deleting
dupehunt ~/Backups --hardlink --yes
```

### Safety

- `--delete` and `--hardlink` are **dry runs** unless you pass `--yes`.
- Hardlinking creates the new link first and swaps it in atomically, so a failure never loses data.
- At least one copy in each group is always kept.

### Options

| Flag | Meaning |
|---|---|
| `--min-size BYTES` | Ignore smaller files (default 1, so empty files are skipped) |
| `-x, --exclude GLOB` | Skip matching files/directories (repeatable) |
| `--follow-symlinks` | Follow symlinks (off by default) |
| `--json` | Machine-readable output |
| `--delete` / `--hardlink` | Act on duplicates (mutually exclusive) |
| `--keep {first,oldest,newest,shortest}` | Which copy survives |
| `--yes` | Actually perform the action |

## Use as a library

```python
from dupehunt import find_duplicates

for group in find_duplicates(["~/Downloads"], min_size=1024):
    print(group.size, group.paths)
```

## Development

```bash
pip install pytest
pytest
```

## License

MIT

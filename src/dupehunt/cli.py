from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from . import __version__
from .core import choose_keeper, find_duplicates, human_size


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="dupehunt",
        description="Find duplicate files, and optionally delete or hardlink them.",
    )
    p.add_argument("paths", nargs="+", type=Path, help="directories or files to scan")
    p.add_argument("--min-size", type=int, default=1, metavar="BYTES",
                   help="ignore files smaller than this (default: 1)")
    p.add_argument("-x", "--exclude", action="append", default=[], metavar="GLOB",
                   help="skip files/dirs matching this glob (repeatable), e.g. -x .git -x '*.tmp'")
    p.add_argument("--follow-symlinks", action="store_true")
    p.add_argument("--json", action="store_true", help="machine-readable output")
    act = p.add_mutually_exclusive_group()
    act.add_argument("--delete", action="store_true", help="delete duplicates, keeping one copy per group")
    act.add_argument("--hardlink", action="store_true", help="replace duplicates with hardlinks to the kept copy")
    p.add_argument("--keep", choices=["first", "oldest", "newest", "shortest"], default="first",
                   help="which copy to keep when acting (default: first, alphabetically)")
    p.add_argument("--yes", action="store_true",
                   help="actually perform --delete/--hardlink (otherwise it's a dry run)")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    missing = [str(p) for p in args.paths if not p.exists()]
    if missing:
        print(f"error: not found: {', '.join(missing)}", file=sys.stderr)
        return 2

    groups = find_duplicates(args.paths, args.min_size, args.exclude, args.follow_symlinks)
    total_wasted = sum(g.wasted for g in groups)

    if args.json:
        print(json.dumps({
            "groups": [
                {"size": g.size, "digest": g.digest, "wasted": g.wasted,
                 "paths": [str(p) for p in g.paths]}
                for g in groups
            ],
            "total_wasted": total_wasted,
        }, indent=2))
    else:
        for g in groups:
            print(f"\n{human_size(g.size)} x {len(g.paths)}  (wastes {human_size(g.wasted)})")
            for p in g.paths:
                print(f"  {p}")
        print(f"\n{len(groups)} duplicate group(s); {human_size(total_wasted)} reclaimable.")

    if not (args.delete or args.hardlink) or not groups:
        return 0

    verb = "delete" if args.delete else "hardlink"
    if not args.yes:
        print(f"\nDry run: re-run with --yes to {verb} for real.", file=sys.stderr)
    errors = 0
    for g in groups:
        keeper = choose_keeper(g.paths, args.keep)
        for p in g.paths:
            if p == keeper:
                continue
            print(f"{'' if args.yes else '[dry run] '}{verb}: {p}  (keeping {keeper})",
                  file=sys.stderr if args.json else sys.stdout)
            if not args.yes:
                continue
            try:
                if args.delete:
                    p.unlink()
                else:
                    tmp = p.with_name(p.name + ".dupehunt-tmp")
                    os.link(keeper, tmp)   # create link first so we never lose data
                    os.replace(tmp, p)
            except OSError as e:
                errors += 1
                print(f"  failed: {e}", file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())

"""Prune regenerable runtime artifacts to free disk space.

Only removes files that are NOT tracked by git and are safe to regenerate:
  - type-checker / test caches (.mypy_cache, .pytest_cache, .ruff_cache, __pycache__)
  - duplicate raw OHLCV snapshots (keeps newest per symbol+timeframe)
  - duplicate feature CSVs (keeps newest per symbol)
  - stale model checkpoints (keeps the newest N .pth files)
  - stale output/analysis_*.json (keeps newest per symbol)

Dry-run by default; pass --apply to actually delete.
"""
import argparse
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _tracked_set() -> set[str]:
    import subprocess
    out = subprocess.run(['git', 'ls-files'], cwd=ROOT, capture_output=True, text=True)
    return {line.strip() for line in out.stdout.splitlines() if line.strip()}


def _is_tracked(tracked: set[str], path: Path) -> bool:
    rel = path.resolve().relative_to(ROOT.resolve()).as_posix()
    return rel in tracked


def _prune_caches(tracked: set[str], apply: bool, verbose: bool) -> int:
    removed = 0
    for name in ('.mypy_cache', '.pytest_cache', '.ruff_cache'):
        for root in ROOT.rglob(name):
            if root.is_dir() and not any(_is_tracked(tracked, p) for p in root.rglob('*')):
                if verbose:
                    print(f"  prune cache: {root.relative_to(ROOT)}")
                if apply:
                    shutil.rmtree(root, ignore_errors=True)
                removed += 1
    # __pycache__ dirs
    for root in ROOT.rglob('__pycache__'):
        if root.is_dir() and not any(_is_tracked(tracked, p) for p in root.rglob('*')):
            if verbose:
                print(f"  prune cache: {root.relative_to(ROOT)}")
            if apply:
                shutil.rmtree(root, ignore_errors=True)
            removed += 1
    return removed


def _group_latest(files: list[Path]) -> dict[str, Path]:
    latest: dict[str, Path] = {}
    for p in files:
        m = re.match(r'.*_([A-Z0-9]+)_([0-9a-z]+)_\d+.*', p.stem)
        key = f"{m.group(1)}_{m.group(2)}" if m else p.name
        existing = latest.get(key)
        if existing is None or p.stat().st_mtime > existing.stat().st_mtime:
            latest[key] = p
    return latest


def _prune_duplicates(tracked: set[str], apply: bool, verbose: bool) -> int:
    removed = 0
    for sub in ('data/raw', 'data/processed/features'):
        d = ROOT / sub
        if not d.is_dir():
            continue
        files = [p for p in d.glob('*.csv')]
        keep = set(_group_latest(files).values())
        for p in files:
            if p in keep or _is_tracked(tracked, p):
                continue
            if verbose:
                print(f"  prune dup: {p.relative_to(ROOT)}")
            if apply:
                p.unlink()
            removed += 1
    return removed


def _prune_checkpoints(tracked: set[str], apply: bool, verbose: bool, keep_n: int) -> int:
    d = ROOT / 'models' / 'checkpoints'
    if not d.is_dir():
        return 0
    files = sorted(d.glob('*.pth'), key=lambda p: p.stat().st_mtime, reverse=True)
    removed = 0
    for p in files[keep_n:]:
        if _is_tracked(tracked, p):
            continue
        if verbose:
            print(f"  prune ckpt: {p.relative_to(ROOT)}")
        if apply:
            p.unlink()
        removed += 1
    return removed


def _prune_output(tracked: set[str], apply: bool, verbose: bool) -> int:
    d = ROOT / 'output'
    if not d.is_dir():
        return 0
    files = [p for p in d.glob('analysis_*.json')]
    keep = set(_group_latest(files).values())
    removed = 0
    for p in files:
        if p in keep or _is_tracked(tracked, p):
            continue
        if verbose:
            print(f"  prune out:  {p.relative_to(ROOT)}")
        if apply:
            p.unlink()
        removed += 1
    return removed


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument('--apply', action='store_true', help='actually delete files (default: dry-run)')
    ap.add_argument('--keep-checkpoints', type=int, default=8)
    ap.add_argument('-v', '--verbose', action='store_true')
    args = ap.parse_args()

    tracked = _tracked_set()
    total = 0
    total += _prune_caches(tracked, args.apply, args.verbose)
    total += _prune_duplicates(tracked, args.apply, args.verbose)
    total += _prune_checkpoints(tracked, args.apply, args.verbose, args.keep_checkpoints)
    total += _prune_output(tracked, args.apply, args.verbose)
    print(f"[{'APPLIED' if args.apply else 'DRY-RUN'}] candidates removed: {total}")


if __name__ == '__main__':
    main()

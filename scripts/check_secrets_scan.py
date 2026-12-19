"""Fail if a detect-secrets JSON scan reports any potential secret.

Usage:
    python scripts/check_secrets_scan.py detect-secrets.json

The scan is produced by:
    detect-secrets scan --all-files ... > detect-secrets.json

Known false positives (documented test credentials and placeholder examples)
are excluded at scan time via ``--exclude-lines``; anything left is treated as
a release blocker.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path


def main(argv: list[str]) -> int:
    report_path = Path(argv[1] if len(argv) > 1 else "detect-secrets.json")
    if not report_path.exists():
        print(f"::error::secret scan report not found: {report_path}")
        return 1

    try:
        report = json.loads(report_path.read_text(encoding="utf-8-sig"))
    except Exception as exc:
        print(f"::error::cannot parse secret scan report: {exc}")
        return 1

    results = report.get("results") or {}
    findings = [
        (path, item)
        for path, items in results.items()
        for item in items
    ]
    if not findings:
        print(f"Secret scan clean ({len(results)} files with findings).")
        return 0

    print(f"::error::{len(findings)} potential secret(s) detected:")
    for path, item in findings:
        line = item.get("line_number", "?")
        kind = item.get("type", "unknown")
        print(f"  {path}:{line}: {kind}")
    print("Remove the secret, or add a narrowly-scoped exclusion only for a "
          "documented non-secret placeholder.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))

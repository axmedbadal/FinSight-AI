#!/usr/bin/env python3
"""Run deterministic B5 market-data fault-injection metrics.

Outputs JSON labelled as mocked evidence. Optional ``--loopback`` also runs a
local loopback WebSocket transport probe against a simulated exchange endpoint
on 127.0.0.1 (still not exchange/production evidence). No orders are placed.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from market_data_resilience import (  # noqa: E402
    run_all_scenarios,
    run_loopback_ws_recovery_probe,
    write_report,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Write JSON report to this path")
    parser.add_argument(
        "--loopback",
        action="store_true",
        help="Include local loopback WebSocket transport probe",
    )
    args = parser.parse_args()

    report = run_all_scenarios()
    if args.loopback:
        report["loopback_ws_probe"] = asyncio.run(run_loopback_ws_recovery_probe())
        report["summary"]["loopback_passed"] = report["loopback_ws_probe"]["passed"]

    text = json.dumps(report, indent=2)
    if args.output:
        write_report(args.output, report)
        print(f"Wrote {args.output}")
    else:
        print(text)
    return 0 if report["summary"]["all_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

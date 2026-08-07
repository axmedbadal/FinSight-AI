#!/usr/bin/env python3
"""
FinSight AI - Unified Admin CLI
================================
Single entry point for all FinSight AI operations.
Run `python admin.py --help` for full usage.
"""

import argparse
import os
import subprocess
import sys
from pathlib import Path


BASE_DIR = Path(__file__).parent

def main():
    parser = argparse.ArgumentParser(
        description="FinSight AI Unified Admin CLI",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python admin.py run                        # Start the live monitoring system
  python admin.py run collect                # Run data collection pipeline
  python admin.py run analyze                # Run signal analysis
  python admin.py run train                  # Train ML models
  python admin.py run backtest               # Run historical backtest
  python admin.py demo main                  # Test entry point (import checks)
  python admin.py test                       # Run the full test suite
  python admin.py migrate                    # Run database migrations
  python admin.py dashboard                  # Start the monitoring dashboard API
  python admin.py fix-db                     # Fix/repair database schema
        """
    )

    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # 1. RUN command
    run_parser = subparsers.add_parser("run", help="Run the FinSight AI system")
    run_parser.add_argument(
        "mode", nargs="?", default="monitor",
        choices=["collect", "analyze", "trade", "monitor", "backtest", "train"],
        help="Operation mode (default: monitor)"
    )
    run_parser.add_argument("--symbols", nargs="+", default=["BTCUSDT", "ETHUSDT"], help="Trading symbols")
    run_parser.add_argument("--config", default="config.json", help="Config file path")

    # 2. DEMO command
    demo_parser = subparsers.add_parser("demo", help="Run a demonstration / smoke test")
    demo_parser.add_argument("type", choices=["main", "quick"], help="Which demo to run")

    # 3. TEST command
    subparsers.add_parser("test", help="Run the pytest test suite")

    # 4. DB MIGRATE command
    subparsers.add_parser("migrate", help="Run database migrations to TimescaleDB")

    # 5. FIX-DB command
    subparsers.add_parser("fix-db", help="Apply live DB schema hotfixes")

    # 6. DASHBOARD command
    subparsers.add_parser("dashboard", help="Start the monitoring dashboard API server")

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        sys.exit(0)

    script_to_run = None
    cmd_args = []

    if args.command == "run":
        script_to_run = "main.py"
        cmd_args = ["--mode", args.mode, "--config", args.config, "--symbols"] + args.symbols

    elif args.command == "demo":
        if args.type == "main":
            script_to_run = "demo_main.py"
        elif args.type == "quick":
            script_to_run = "fix_db.py"  # quick smoke: just verify db schema

    elif args.command == "test":
        print("[*] Running full test suite via pytest...")
        sys.exit(subprocess.call([sys.executable, "-m", "pytest", "tests/", "-v", "--tb=short"]))

    elif args.command == "migrate":
        script_to_run = "migrate_to_timescaledb.py"

    elif args.command == "fix-db":
        script_to_run = "fix_db.py"

    elif args.command == "dashboard":
        script_to_run = str(BASE_DIR / "monitoring_system" / "monitoring_api.py")

    if script_to_run:
        full_script = str(BASE_DIR / script_to_run)
        print(f"[*] Executing: python {script_to_run} {' '.join(cmd_args)}")
        try:
            cmd = [sys.executable, full_script] + cmd_args
            subprocess.call(cmd, cwd=str(BASE_DIR))
        except KeyboardInterrupt:
            print("\n[*] Execution interrupted by user.")
            sys.exit(0)


if __name__ == "__main__":
    main()

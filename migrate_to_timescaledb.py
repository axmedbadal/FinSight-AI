"""Fail-closed SQLite -> TimescaleDB migration CLI.

Requires the genuine TimescaleDB extension on the destination server; if it is
unavailable the script exits non-zero instead of pretending plain PostgreSQL is
TimescaleDB.  See ``migration_core.py`` for the shared engine and exit codes.

Credentials are read from the ``DATABASE_URL`` environment variable only.

Usage:
    python migrate_to_timescaledb.py --help
    python migrate_to_timescaledb.py --dry-run
    python migrate_to_timescaledb.py --batch-size 1000 --verify
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from migration_core import cli_main  # noqa: E402


def main(argv=None) -> int:
    return cli_main("timescaledb", argv)


if __name__ == "__main__":
    sys.exit(main())

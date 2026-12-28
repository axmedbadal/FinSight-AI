"""Fail-closed SQLite -> PostgreSQL migration CLI.

Credentials are read from the ``DATABASE_URL`` environment variable only.
Every SQLite user table is migrated or the process exits non-zero; see
``migration_core.py`` for the shared engine and exit codes.

Usage:
    python migrate_to_postgres.py --help
    python migrate_to_postgres.py --dry-run
    python migrate_to_postgres.py --batch-size 1000 --verify
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from migration_core import cli_main  # noqa: E402


def main(argv=None) -> int:
    return cli_main("postgresql", argv)


if __name__ == "__main__":
    sys.exit(main())

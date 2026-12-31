"""Helpers for migration integration tests."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import psycopg2


def make_sqlite(path: Path, statements: list[str] | None = None) -> Path:
    conn = sqlite3.connect(path)
    try:
        for statement in statements or []:
            conn.execute(statement)
        conn.commit()
    finally:
        conn.close()
    return path


def make_metrics_source(path: Path, rows: int = 4, *, prefix: str = "m") -> Path:
    statements = [
        """
        CREATE TABLE metrics (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            value TEXT,
            timestamp DATETIME NOT NULL,
            metric_type TEXT,
            severity TEXT DEFAULT 'normal',
            metadata TEXT
        )
        """
    ]
    for i in range(rows):
        statements.append(
            "INSERT INTO metrics (name, value, timestamp, metric_type, severity, metadata) "
            f"VALUES ('{prefix}{i}', '{i}.5', '2026-01-01 00:00:{i % 60:02d}', 'test', 'normal', "
            f"'{{\"index\": {i}}}')"
        )
    return make_sqlite(path, statements)


def pg_query(url: str, sql: str, params=None) -> list[tuple]:
    conn = psycopg2.connect(url)
    try:
        conn.autocommit = True
        cur = conn.cursor()
        cur.execute("SET TIME ZONE 'UTC'")
        cur.execute(sql, params)
        if cur.description is None:
            return []
        return cur.fetchall()
    finally:
        conn.close()


def pg_execute(url: str, sql: str, params=None) -> None:
    pg_query(url, sql, params)


def table_exists(url: str, table_name: str, schema: str = "public") -> bool:
    rows = pg_query(
        url,
        "SELECT 1 FROM information_schema.tables WHERE table_schema = %s AND table_name = %s",
        (schema, table_name),
    )
    return bool(rows)


def all_tables(url: str, schema: str = "public") -> set[str]:
    rows = pg_query(
        url,
        "SELECT table_name FROM information_schema.tables WHERE table_schema = %s",
        (schema,),
    )
    return {r[0] for r in rows}


def cli_success(report_text: str) -> dict:
    return json.loads(report_text)

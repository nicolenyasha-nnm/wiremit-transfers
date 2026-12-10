import os
import sqlite3
from contextlib import contextmanager
from typing import Any, Generator, Iterable, Optional

import psycopg
from psycopg.rows import dict_row
from dotenv import load_dotenv

load_dotenv()

VALID_STATUSES = ("PENDING", "PAID", "FAILED", "CANCELLED")


def get_database_url() -> str:
    """Build database URL from DATABASE_URL or individual DB_* environment variables."""
    url = os.getenv("DATABASE_URL")
    if url:
        return url

    host = os.getenv("DB_HOST")
    if host:
        port = os.getenv("DB_PORT", "5432")
        name = os.getenv("DB_NAME", "wiremit")
        user = os.getenv("DB_USER", "wiremit")
        password = os.getenv("DB_PASSWORD", "wiremit")
        return f"postgresql://{user}:{password}@{host}:{port}/{name}"

    return "sqlite:///./wiremit.db"


class DatabaseClient:
    """Lightweight database wrapper supporting PostgreSQL (psycopg) and SQLite."""

    def __init__(self, database_url: Optional[str] = None) -> None:
        self.database_url = database_url or get_database_url()
        self.is_sqlite = self.database_url.startswith("sqlite:///")

    @contextmanager
    def connection(self) -> Generator[Any, None, None]:
        if self.is_sqlite:
            path = self.database_url.removeprefix("sqlite:///")
            conn = sqlite3.connect(path, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON;")
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()
        else:
            conn = psycopg.connect(self.database_url, row_factory=dict_row)
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()

    def _prepare(self, sql: str) -> str:
        return sql.replace("%s", "?") if self.is_sqlite else sql

    def fetch_one(self, conn: Any, sql: str, params: Iterable[Any] = ()) -> Optional[dict[str, Any]]:
        cur = conn.execute(self._prepare(sql), tuple(params))
        row = cur.fetchone()
        return dict(row) if row is not None else None

    def fetch_all(self, conn: Any, sql: str, params: Iterable[Any] = ()) -> list[dict[str, Any]]:
        cur = conn.execute(self._prepare(sql), tuple(params))
        return [dict(row) for row in cur.fetchall()]

    def execute(self, conn: Any, sql: str, params: Iterable[Any] = ()) -> int:
        cur = conn.execute(self._prepare(sql), tuple(params))
        return cur.rowcount

    def insert_returning_id(self, conn: Any, sql: str, params: Iterable[Any] = ()) -> dict[str, Any]:
        if self.is_sqlite:
            clean_sql = sql.replace(" RETURNING *", "")
            cur = conn.execute(self._prepare(clean_sql), tuple(params))
            last_id = cur.lastrowid
            row = conn.execute("SELECT * FROM transfers WHERE id = ?", (last_id,)).fetchone()
            return dict(row)
        cur = conn.execute(sql, tuple(params))
        return dict(cur.fetchone())

    def ping(self) -> None:
        with self.connection() as conn:
            conn.execute("SELECT 1").fetchone()


def init_sqlite_schema(database_url: str) -> None:
    """Create tables in SQLite for local runs or automated tests."""
    client = DatabaseClient(database_url)
    if not client.is_sqlite:
        return
    with client.connection() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS customers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                phone TEXT,
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            );

            CREATE TABLE IF NOT EXISTS recipients (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer_id INTEGER NOT NULL REFERENCES customers(id) ON DELETE CASCADE,
                full_name TEXT NOT NULL,
                phone TEXT,
                account_number TEXT,
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            );

            CREATE TABLE IF NOT EXISTS transfers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer_id INTEGER NOT NULL REFERENCES customers(id) ON DELETE RESTRICT,
                recipient_id INTEGER NOT NULL REFERENCES recipients(id) ON DELETE RESTRICT,
                amount REAL NOT NULL CHECK (amount >= 10.00 AND amount <= 1000.00),
                fee REAL NOT NULL CHECK (fee >= 2.00),
                total REAL NOT NULL,
                status TEXT NOT NULL DEFAULT 'PENDING'
                    CHECK (status IN ('PENDING', 'PAID', 'FAILED', 'CANCELLED')),
                idempotency_key TEXT UNIQUE,
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            );
            """
        )


def seed_sqlite_sample_data(database_url: str) -> None:
    """Populate SQLite with sample data if customers table is empty."""
    client = DatabaseClient(database_url)
    if not client.is_sqlite:
        return
    with client.connection() as conn:
        row = conn.execute("SELECT COUNT(*) AS cnt FROM customers").fetchone()
        if row["cnt"] > 0:
            return
        conn.executescript(
            """
            INSERT INTO customers (full_name, email, phone) VALUES
                ('Tendai Moyo', 'tendai.moyo@example.com', '+263771000001'),
                ('Rumbi Chikwanda', 'rumbi.chikwanda@example.com', '+263771000002'),
                ('Farai Ncube', 'farai.ncube@example.com', '+263771000003'),
                ('Chipo Mutasa', 'chipo.mutasa@example.com', '+263771000004');

            INSERT INTO recipients (customer_id, full_name, phone, account_number) VALUES
                (1, 'Nyasha Moyo', '+263772000001', 'ACC-1001'),
                (1, 'Kudzai Dube', '+263772000002', 'ACC-1002'),
                (2, 'Tinashe Chikwanda', '+263772000003', 'ACC-2001'),
                (2, 'Blessing Sibanda', '+263772000004', 'ACC-2002'),
                (3, 'Tatenda Ncube', '+263772000005', 'ACC-3001');

            INSERT INTO transfers (customer_id, recipient_id, amount, fee, total, status, created_at) VALUES
                (1, 1, 100.00, 3.00, 103.00, 'PAID', datetime('now', '-5 days')),
                (1, 2, 50.00, 2.00, 52.00, 'PENDING', datetime('now', '-3 hours')),
                (1, 1, 250.00, 7.50, 257.50, 'PAID', datetime('now', '-2 days')),
                (1, 2, 10.00, 2.00, 12.00, 'CANCELLED', datetime('now', '-1 day')),
                (1, 1, 400.00, 12.00, 412.00, 'PAID', datetime('now', '-35 days')),
                (2, 3, 1000.00, 30.00, 1030.00, 'PAID', datetime('now', '-4 days')),
                (2, 4, 66.67, 2.00, 68.67, 'PENDING', datetime('now', '-2 hours')),
                (2, 3, 200.00, 6.00, 206.00, 'FAILED', datetime('now', '-3 days')),
                (2, 4, 75.00, 2.25, 77.25, 'PENDING', datetime('now', '-15 minutes')),
                (3, 5, 500.00, 15.00, 515.00, 'PAID', datetime('now', '-2 days')),
                (3, 5, 150.00, 4.50, 154.50, 'PENDING', datetime('now', '-2 days')),
                (3, 5, 80.00, 2.40, 82.40, 'PAID', datetime('now', '-40 days'));
            """
        )

"""SQLite връзка и схема на базата данни."""
import os
import shutil
import sqlite3
from datetime import datetime

SCHEMA = """
CREATE TABLE IF NOT EXISTS clients (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    country TEXT
);

CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY,
    client_id INTEGER NOT NULL REFERENCES clients(id),
    order_date TEXT,
    deadline_date TEXT,
    invoice_number TEXT,
    invoice_amount TEXT,
    payment_status TEXT,
    notes TEXT,
    created_at TEXT
);

CREATE TABLE IF NOT EXISTS mirrors (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id INTEGER NOT NULL REFERENCES orders(id),
    blank_number INTEGER,
    diameter_mm REAL,
    spec_text TEXT,
    coating_type TEXT,
    status TEXT NOT NULL DEFAULT 'no_blank',
    status_changed_at TEXT,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS stock (
    diameter_mm REAL PRIMARY KEY,
    spare_count INTEGER NOT NULL DEFAULT 0,
    ordered_count INTEGER NOT NULL DEFAULT 0
);
"""


def data_dir() -> str:
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    path = os.path.join(base, "AstroReflectOrders")
    os.makedirs(path, exist_ok=True)
    return path


def db_path() -> str:
    return os.path.join(data_dir(), "orders.db")


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(db_path())
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db() -> None:
    conn = connect()
    try:
        conn.executescript(SCHEMA)
        conn.commit()
    finally:
        conn.close()


def is_empty() -> bool:
    conn = connect()
    try:
        cur = conn.execute("SELECT COUNT(*) AS n FROM orders")
        return cur.fetchone()["n"] == 0
    finally:
        conn.close()


def backup_to(target_dir: str) -> str:
    os.makedirs(target_dir, exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    dest = os.path.join(target_dir, f"orders_backup_{stamp}.db")
    shutil.copy2(db_path(), dest)
    return dest

"""SQLite връзка и схема на базата данни."""
import os
import shutil
import sqlite3
from datetime import datetime

SCHEMA = """
CREATE TABLE IF NOT EXISTS clients (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    country TEXT,
    contact TEXT
);

CREATE TABLE IF NOT EXISTS suppliers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    contact TEXT,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY,
    order_number TEXT NOT NULL,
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
    order_id INTEGER REFERENCES orders(id),
    blank_number TEXT,
    diameter_mm REAL,
    thickness_mm REAL,
    spec_text TEXT,
    coating_type TEXT,
    status TEXT NOT NULL DEFAULT 'no_blank',
    status_changed_at TEXT,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS stock (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    diameter_mm REAL NOT NULL,
    thickness_mm REAL NOT NULL DEFAULT 0,
    spare_count INTEGER NOT NULL DEFAULT 0,
    ordered_count INTEGER NOT NULL DEFAULT 0,
    supplier_id INTEGER REFERENCES suppliers(id),
    notes TEXT,
    UNIQUE(diameter_mm, thickness_mm)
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


def _column_names(conn, table) -> set:
    return {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}


def _migrate(conn) -> None:
    tables = {row["name"] for row in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'"
    )}
    if "clients" in tables and "contact" not in _column_names(conn, "clients"):
        conn.execute("ALTER TABLE clients ADD COLUMN contact TEXT")

    if "orders" in tables and "order_number" not in _column_names(conn, "orders"):
        conn.execute("ALTER TABLE orders ADD COLUMN order_number TEXT")
        conn.execute("UPDATE orders SET order_number = CAST(id AS TEXT) WHERE order_number IS NULL")

    if "mirrors" in tables:
        cols = _column_names(conn, "mirrors")
        if "thickness_mm" not in cols:
            conn.execute("ALTER TABLE mirrors ADD COLUMN thickness_mm REAL")

        order_id_notnull = any(
            row["name"] == "order_id" and row["notnull"]
            for row in conn.execute("PRAGMA table_info(mirrors)")
        )
        blank_number_is_int = any(
            row["name"] == "blank_number" and row["type"].upper() == "INTEGER"
            for row in conn.execute("PRAGMA table_info(mirrors)")
        )
        if order_id_notnull or blank_number_is_int:
            conn.execute("PRAGMA foreign_keys = OFF")
            conn.executescript("""
                CREATE TABLE mirrors_new (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    order_id INTEGER REFERENCES orders(id),
                    blank_number TEXT,
                    diameter_mm REAL,
                    thickness_mm REAL,
                    spec_text TEXT,
                    coating_type TEXT,
                    status TEXT NOT NULL DEFAULT 'no_blank',
                    status_changed_at TEXT,
                    notes TEXT
                );
                INSERT INTO mirrors_new
                    (id, order_id, blank_number, diameter_mm, thickness_mm,
                     spec_text, coating_type, status, status_changed_at, notes)
                SELECT id, order_id, blank_number, diameter_mm, thickness_mm,
                       spec_text, coating_type, status, status_changed_at, notes
                FROM mirrors;
                DROP TABLE mirrors;
                ALTER TABLE mirrors_new RENAME TO mirrors;
            """)
            conn.execute("PRAGMA foreign_keys = ON")

    if "stock" in tables:
        cols = _column_names(conn, "stock")
        if "id" not in cols:
            conn.execute("PRAGMA foreign_keys = OFF")
            conn.executescript("""
                CREATE TABLE stock_new (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    diameter_mm REAL NOT NULL,
                    thickness_mm REAL NOT NULL DEFAULT 0,
                    spare_count INTEGER NOT NULL DEFAULT 0,
                    ordered_count INTEGER NOT NULL DEFAULT 0,
                    supplier_id INTEGER REFERENCES suppliers(id),
                    notes TEXT,
                    UNIQUE(diameter_mm, thickness_mm)
                );
                INSERT INTO stock_new (diameter_mm, thickness_mm, spare_count, ordered_count)
                SELECT diameter_mm, 0, spare_count, ordered_count FROM stock;
                DROP TABLE stock;
                ALTER TABLE stock_new RENAME TO stock;
            """)
            conn.execute("PRAGMA foreign_keys = ON")


def init_db() -> None:
    conn = connect()
    try:
        conn.executescript(SCHEMA)
        conn.commit()
        _migrate(conn)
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


def restore_from(source_path: str, safety_backup_dir: str) -> str:
    """Замества текущата (реалната) база с избран архивен .db файл, за да
    може потребителят да продължи да работи с него като обичайна база
    (не само преглед). Преди презаписването прави автоматично защитно копие
    на текущата база, за да може да се върне назад при грешно избран файл."""
    if not os.path.isfile(source_path):
        raise FileNotFoundError(source_path)
    safety_copy = backup_to(safety_backup_dir)
    shutil.copy2(source_path, db_path())
    init_db()
    return safety_copy

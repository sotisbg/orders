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
    contact TEXT,
    address TEXT,
    city TEXT,
    postcode TEXT,
    vat_number TEXT,
    eik TEXT,
    mol TEXT,
    email TEXT,
    phone TEXT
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
    created_at TEXT,
    order_type TEXT,
    prices_json TEXT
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
    notes TEXT,
    material TEXT,
    blank_from TEXT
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

CREATE TABLE IF NOT EXISTS app_settings (
    key TEXT PRIMARY KEY,
    value TEXT
);

-- Фактури, проформи, кредитни известия и самостоятелни Commercial Invoice.
-- Данните на купувача се копират в документа при издаването му, за да не се
-- промени вече издадена фактура, ако клиентът бъде редактиран по-късно.
CREATE TABLE IF NOT EXISTS invoices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    doc_type TEXT NOT NULL,
    number TEXT NOT NULL,
    order_id INTEGER REFERENCES orders(id),
    client_id INTEGER REFERENCES clients(id),
    related_id INTEGER REFERENCES invoices(id),
    issue_date TEXT,
    tax_date TEXT,
    due_date TEXT,
    language TEXT,
    currency TEXT,
    exchange_rate REAL,
    vat_regime TEXT,
    vat_rate REAL,
    vat_reason TEXT,
    payment_method TEXT,
    buyer_name TEXT,
    buyer_address TEXT,
    buyer_city TEXT,
    buyer_country TEXT,
    buyer_vat TEXT,
    buyer_eik TEXT,
    buyer_mol TEXT,
    buyer_contact TEXT,
    ship_to TEXT,
    incoterms TEXT,
    incoterms_place TEXT,
    transport TEXT,
    tracking TEXT,
    packages INTEGER,
    gross_kg REAL,
    net_kg REAL,
    dimensions TEXT,
    export_reason TEXT,
    origin_declaration TEXT,
    origin_agreement TEXT,
    origin_criteria TEXT,
    notes TEXT,
    status TEXT NOT NULL DEFAULT 'issued',
    created_at TEXT
);

CREATE TABLE IF NOT EXISTS invoice_lines (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_id INTEGER NOT NULL REFERENCES invoices(id),
    pos INTEGER,
    description TEXT,
    description_en TEXT,
    hs_code TEXT,
    origin TEXT,
    qty REAL,
    unit TEXT,
    unit_price REAL,
    mirror_id INTEGER
);

CREATE TABLE IF NOT EXISTS payments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_id INTEGER NOT NULL REFERENCES invoices(id),
    pay_date TEXT,
    amount REAL,
    method TEXT,
    notes TEXT
);
"""


def data_dir() -> str:
    """Папката на приложението на тази машина (settings.json, error.log).
    Самата база може да е другаде - виж db_path()."""
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    path = os.path.join(base, "AstroReflectOrders")
    os.makedirs(path, exist_ok=True)
    return path


def default_db_path() -> str:
    return os.path.join(data_dir(), "orders.db")


def db_path() -> str:
    from app import settings
    custom = settings.get("db_path")
    return custom if custom else default_db_path()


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
    if "clients" in tables:
        cols = _column_names(conn, "clients")
        for col in ("contact", "address", "city", "postcode", "vat_number",
                    "eik", "mol", "email", "phone"):
            if col not in cols:
                conn.execute(f"ALTER TABLE clients ADD COLUMN {col} TEXT")

    if "invoices" in tables and "advance_percent" not in _column_names(conn, "invoices"):
        # процент авансово плащане по проформа (0/NULL = без аванс)
        conn.execute("ALTER TABLE invoices ADD COLUMN advance_percent REAL")
    if "invoices" in tables and "data_json" not in _column_names(conn, "invoices"):
        # пълните данни на потвърждение на поръчка (за повторно отваряне/редакция)
        conn.execute("ALTER TABLE invoices ADD COLUMN data_json TEXT")
    if "invoices" in tables and "invoice_kind" not in _column_names(conn, "invoices"):
        # '' = обикновена фактура, 'advance' = авансова фактура
        conn.execute("ALTER TABLE invoices ADD COLUMN invoice_kind TEXT")
    if "invoices" in tables:
        # споразумение за декларацията за произход (app/origin.py) и критерий (Япония)
        cols = _column_names(conn, "invoices")
        for col in ("origin_agreement", "origin_criteria"):
            if col not in cols:
                conn.execute(f"ALTER TABLE invoices ADD COLUMN {col} TEXT")
        # проформа: колони HS код / произход в PDF (1 = да; NULL/0 = не)
        for col in ("show_hs_code", "show_origin"):
            if col not in cols:
                conn.execute(f"ALTER TABLE invoices ADD COLUMN {col} INTEGER")

    if "orders" in tables and "order_number" not in _column_names(conn, "orders"):
        conn.execute("ALTER TABLE orders ADD COLUMN order_number TEXT")
        conn.execute("UPDATE orders SET order_number = CAST(id AS TEXT) WHERE order_number IS NULL")
    if "orders" in tables and "order_type" not in _column_names(conn, "orders"):
        # 'sale' = изработка на ново огледало, 'refigure' = рефигуриране на огледало на клиента
        conn.execute("ALTER TABLE orders ADD COLUMN order_type TEXT")

    if "orders" in tables and "client_po" not in _column_names(conn, "orders"):
        # № на поръчката (PO) при клиента - референция в документите
        conn.execute("ALTER TABLE orders ADD COLUMN client_po TEXT")
    if "orders" in tables and "prices_json" not in _column_names(conn, "orders"):
        # цените на поръчката (JSON) - общи за потвърждението, проформата и фактурата
        conn.execute("ALTER TABLE orders ADD COLUMN prices_json TEXT")

    if "mirrors" in tables:
        cols = _column_names(conn, "mirrors")
        if "thickness_mm" not in cols:
            conn.execute("ALTER TABLE mirrors ADD COLUMN thickness_mm REAL")
        if "material" not in cols:
            conn.execute("ALTER TABLE mirrors ADD COLUMN material TEXT")
        if "blank_from" not in cols:
            # откъде е взета заготовката: 'spare' / 'ordered' / 'none' (нямаше);
            # NULL - огледало отпреди автоматиката (връща се в резервните)
            conn.execute("ALTER TABLE mirrors ADD COLUMN blank_from TEXT")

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


def prune_backups(target_dir: str, keep: int) -> None:
    """Пази само последните `keep` автоматични архива в папката."""
    if keep <= 0 or not os.path.isdir(target_dir):
        return
    files = sorted(
        f for f in os.listdir(target_dir)
        if f.startswith("orders_backup_") and f.endswith(".db")
    )
    for name in files[:-keep]:
        try:
            os.remove(os.path.join(target_dir, name))
        except OSError:
            pass


def move_db_to(target_dir: str) -> str:
    """Копира текущата база в избрана папка и я прави работна. Старият файл
    остава на мястото си като резервно копие (не се трие)."""
    from app import settings
    os.makedirs(target_dir, exist_ok=True)
    dest = os.path.join(target_dir, "orders.db")
    if os.path.abspath(dest) != os.path.abspath(db_path()):
        if os.path.exists(dest):
            raise FileExistsError(dest)
        shutil.copy2(db_path(), dest)
    settings.set_value("db_path", "" if os.path.abspath(dest) == os.path.abspath(default_db_path()) else dest)
    init_db()
    return dest


def use_existing_db(path: str) -> None:
    """Превключва към вече съществуващ .db файл (без копиране)."""
    from app import settings
    if not os.path.isfile(path):
        raise FileNotFoundError(path)
    settings.set_value("db_path", "" if os.path.abspath(path) == os.path.abspath(default_db_path()) else path)
    init_db()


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

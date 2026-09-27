"""CRUD достъп до данните. Всяка функция отваря и затваря собствена връзка,
което е достатъчно бързо за еднопотребителско локално приложение."""
import re
from datetime import datetime
from typing import Optional

from app import db
from app.statuses import STATUS_ORDER


# ---------- clients ----------

def find_or_create_client(name: str, country: str = "") -> int:
    name = name.strip()
    conn = db.connect()
    try:
        row = conn.execute(
            "SELECT id FROM clients WHERE name = ?", (name,)
        ).fetchone()
        if row:
            return row["id"]
        cur = conn.execute(
            "INSERT INTO clients (name, country) VALUES (?, ?)", (name, country)
        )
        conn.commit()
        return cur.lastrowid
    finally:
        conn.close()


def list_clients():
    conn = db.connect()
    try:
        rows = conn.execute("SELECT * FROM clients ORDER BY name").fetchall()
        result = []
        for c in rows:
            n = conn.execute(
                "SELECT COUNT(*) AS n FROM orders WHERE client_id=?", (c["id"],)
            ).fetchone()["n"]
            result.append({"client": c, "order_count": n})
        return result
    finally:
        conn.close()


def update_client(client_id: int, name: str, country: str, contact: str) -> None:
    conn = db.connect()
    try:
        conn.execute(
            "UPDATE clients SET name=?, country=?, contact=? WHERE id=?",
            (name, country, contact, client_id),
        )
        conn.commit()
    finally:
        conn.close()


def delete_client(client_id: int) -> None:
    conn = db.connect()
    try:
        conn.execute("DELETE FROM clients WHERE id=?", (client_id,))
        conn.commit()
    finally:
        conn.close()


# ---------- suppliers ----------

def list_suppliers():
    conn = db.connect()
    try:
        return conn.execute("SELECT * FROM suppliers ORDER BY name").fetchall()
    finally:
        conn.close()


def create_supplier(name: str, contact: str = "", notes: str = "") -> int:
    conn = db.connect()
    try:
        cur = conn.execute(
            "INSERT INTO suppliers (name, contact, notes) VALUES (?, ?, ?)",
            (name, contact, notes),
        )
        conn.commit()
        return cur.lastrowid
    finally:
        conn.close()


def update_supplier(supplier_id: int, name: str, contact: str, notes: str) -> None:
    conn = db.connect()
    try:
        conn.execute(
            "UPDATE suppliers SET name=?, contact=?, notes=? WHERE id=?",
            (name, contact, notes, supplier_id),
        )
        conn.commit()
    finally:
        conn.close()


def delete_supplier(supplier_id: int) -> None:
    conn = db.connect()
    try:
        conn.execute("DELETE FROM suppliers WHERE id=?", (supplier_id,))
        conn.commit()
    finally:
        conn.close()


# ---------- orders ----------

def next_order_id() -> int:
    conn = db.connect()
    try:
        row = conn.execute("SELECT MAX(id) AS m FROM orders").fetchone()
        return (row["m"] or 100) + 1
    finally:
        conn.close()


def create_order(order_id: Optional[int], client_id: int, order_date: str,
                  deadline_date: str, invoice_number: str, invoice_amount: str,
                  payment_status: str, notes: str) -> int:
    conn = db.connect()
    try:
        if order_id is None:
            row = conn.execute("SELECT MAX(id) AS m FROM orders").fetchone()
            order_id = (row["m"] or 100) + 1
        conn.execute(
            """INSERT INTO orders
               (id, client_id, order_date, deadline_date, invoice_number,
                invoice_amount, payment_status, notes, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (order_id, client_id, order_date, deadline_date, invoice_number,
             invoice_amount, payment_status, notes, datetime.now().isoformat()),
        )
        conn.commit()
        return order_id
    finally:
        conn.close()


def update_order(order_id: int, client_id: int, order_date: str,
                  deadline_date: str, invoice_number: str, invoice_amount: str,
                  payment_status: str, notes: str) -> None:
    conn = db.connect()
    try:
        conn.execute(
            """UPDATE orders SET client_id=?, order_date=?, deadline_date=?,
               invoice_number=?, invoice_amount=?, payment_status=?, notes=?
               WHERE id=?""",
            (client_id, order_date, deadline_date, invoice_number,
             invoice_amount, payment_status, notes, order_id),
        )
        conn.commit()
    finally:
        conn.close()


def order_id_exists(order_id: int) -> bool:
    conn = db.connect()
    try:
        return conn.execute(
            "SELECT 1 FROM orders WHERE id=?", (order_id,)
        ).fetchone() is not None
    finally:
        conn.close()


def change_order_id(old_id: int, new_id: int) -> None:
    """Пренаписва номера на поръчка (и всички огледала, сочещи към нея).
    Foreign key checks се изключват само за тази връзка/транзакция, докато
    двете таблици се обновят заедно, после се проверява, че няма счупени
    връзки, преди да се потвърди."""
    conn = db.connect()
    try:
        conn.execute("PRAGMA foreign_keys = OFF")
        conn.execute("UPDATE orders SET id=? WHERE id=?", (new_id, old_id))
        conn.execute("UPDATE mirrors SET order_id=? WHERE order_id=?", (new_id, old_id))
        broken = conn.execute("PRAGMA foreign_key_check").fetchall()
        if broken:
            conn.rollback()
            raise RuntimeError(f"Преномерирането би нарушило връзки: {broken}")
        conn.commit()
    finally:
        conn.close()


def delete_order(order_id: int) -> None:
    conn = db.connect()
    try:
        conn.execute("DELETE FROM mirrors WHERE order_id=?", (order_id,))
        conn.execute("DELETE FROM orders WHERE id=?", (order_id,))
        conn.commit()
    finally:
        conn.close()


def list_orders():
    """Всички поръчки заедно с име на клиент и обобщение на огледалата."""
    conn = db.connect()
    try:
        rows = conn.execute(
            """SELECT o.*, c.name AS client_name, c.country AS client_country
               FROM orders o JOIN clients c ON c.id = o.client_id
               ORDER BY o.id DESC"""
        ).fetchall()
        result = []
        for o in rows:
            mirrors = conn.execute(
                "SELECT * FROM mirrors WHERE order_id=? ORDER BY id", (o["id"],)
            ).fetchall()
            result.append({"order": o, "mirrors": mirrors})
        return result
    finally:
        conn.close()


def get_order(order_id: int):
    conn = db.connect()
    try:
        o = conn.execute(
            """SELECT o.*, c.name AS client_name, c.country AS client_country
               FROM orders o JOIN clients c ON c.id = o.client_id WHERE o.id=?""",
            (order_id,),
        ).fetchone()
        mirrors = conn.execute(
            "SELECT * FROM mirrors WHERE order_id=? ORDER BY id", (order_id,)
        ).fetchall()
        return o, mirrors
    finally:
        conn.close()


# ---------- mirrors ----------

def next_blank_number() -> str:
    """Предложение за следващ номер на заготовка - последният ЧИСЛОВ номер
    + 1, като нечислови/текстови стойности в базата се пренебрегват."""
    conn = db.connect()
    try:
        rows = conn.execute(
            "SELECT blank_number FROM mirrors WHERE blank_number IS NOT NULL"
        ).fetchall()
        numeric = [int(r["blank_number"]) for r in rows
                   if str(r["blank_number"]).strip().isdigit()]
        return str(max(numeric) + 1) if numeric else ""
    finally:
        conn.close()


def add_mirror(order_id: Optional[int], blank_number: Optional[str], diameter_mm: float,
                spec_text: str, coating_type: str, status: str = "no_blank",
                notes: str = "", thickness_mm: Optional[float] = None) -> int:
    conn = db.connect()
    try:
        cur = conn.execute(
            """INSERT INTO mirrors
               (order_id, blank_number, diameter_mm, thickness_mm, spec_text,
                coating_type, status, status_changed_at, notes)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (order_id, blank_number, diameter_mm, thickness_mm, spec_text,
             coating_type, status, datetime.now().isoformat(), notes),
        )
        conn.commit()
        return cur.lastrowid
    finally:
        conn.close()


def update_mirror(mirror_id: int, blank_number: Optional[str], diameter_mm: float,
                   spec_text: str, coating_type: str, notes: str,
                   thickness_mm: Optional[float] = None) -> None:
    conn = db.connect()
    try:
        conn.execute(
            """UPDATE mirrors SET blank_number=?, diameter_mm=?, thickness_mm=?,
               spec_text=?, coating_type=?, notes=? WHERE id=?""",
            (blank_number, diameter_mm, thickness_mm, spec_text, coating_type,
             notes, mirror_id),
        )
        conn.commit()
    finally:
        conn.close()


def delete_mirror(mirror_id: int) -> None:
    conn = db.connect()
    try:
        conn.execute("DELETE FROM mirrors WHERE id=?", (mirror_id,))
        conn.commit()
    finally:
        conn.close()


def set_mirror_status(mirror_id: int, status: str) -> None:
    conn = db.connect()
    try:
        conn.execute(
            "UPDATE mirrors SET status=?, status_changed_at=? WHERE id=?",
            (status, datetime.now().isoformat(), mirror_id),
        )
        conn.commit()
    finally:
        conn.close()


def assign_mirror_to_order(mirror_id: int, order_id: int) -> None:
    conn = db.connect()
    try:
        conn.execute("UPDATE mirrors SET order_id=? WHERE id=?", (order_id, mirror_id))
        conn.commit()
    finally:
        conn.close()


def list_mirrors_by_status():
    conn = db.connect()
    try:
        rows = conn.execute(
            """SELECT m.*, o.id AS order_ref, c.name AS client_name
               FROM mirrors m
               LEFT JOIN orders o ON o.id = m.order_id
               LEFT JOIN clients c ON c.id = o.client_id
               ORDER BY m.status_changed_at"""
        ).fetchall()
        buckets = {s: [] for s in STATUS_ORDER}
        for r in rows:
            buckets.setdefault(r["status"], []).append(r)
        return buckets
    finally:
        conn.close()


# ---------- stock ----------

def list_stock():
    conn = db.connect()
    try:
        return conn.execute(
            "SELECT * FROM stock ORDER BY diameter_mm"
        ).fetchall()
    finally:
        conn.close()


def upsert_stock(diameter_mm: float, spare_count: int, ordered_count: int) -> None:
    conn = db.connect()
    try:
        conn.execute(
            """INSERT INTO stock (diameter_mm, spare_count, ordered_count)
               VALUES (?, ?, ?)
               ON CONFLICT(diameter_mm) DO UPDATE SET
                 spare_count=excluded.spare_count,
                 ordered_count=excluded.ordered_count""",
            (diameter_mm, spare_count, ordered_count),
        )
        conn.commit()
    finally:
        conn.close()


def delete_stock(diameter_mm: float) -> None:
    conn = db.connect()
    try:
        conn.execute("DELETE FROM stock WHERE diameter_mm=?", (diameter_mm,))
        conn.commit()
    finally:
        conn.close()


def pending_demand_by_diameter():
    """Диаметри на огледала, чакащи заготовка (статус no_blank), групирани."""
    conn = db.connect()
    try:
        rows = conn.execute(
            """SELECT diameter_mm, COUNT(*) AS n FROM mirrors
               WHERE status='no_blank' GROUP BY diameter_mm"""
        ).fetchall()
        return {r["diameter_mm"]: r["n"] for r in rows}
    finally:
        conn.close()

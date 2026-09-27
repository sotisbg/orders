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
#
# order.id е вътрешен, никога не се показва/редактира и никога не се сменя -
# това е ключът, към който сочат огледалата. order.order_number е свободен
# текст, изцяло по избор на потребителя (може да се преномерира свободно,
# може да съдържа и не-числов текст като "110-2").

def next_order_number() -> str:
    conn = db.connect()
    try:
        rows = conn.execute("SELECT order_number FROM orders").fetchall()
        numeric = [int(r["order_number"]) for r in rows
                   if str(r["order_number"]).strip().isdigit()]
        return str(max(numeric) + 1) if numeric else "101"
    finally:
        conn.close()


def find_order_by_number(order_number: str) -> Optional[int]:
    conn = db.connect()
    try:
        row = conn.execute(
            "SELECT id FROM orders WHERE order_number=?", (order_number.strip(),)
        ).fetchone()
        return row["id"] if row else None
    finally:
        conn.close()


def create_order(order_number: Optional[str], client_id: int, order_date: str,
                  deadline_date: str, invoice_number: str, invoice_amount: str,
                  payment_status: str, notes: str) -> int:
    conn = db.connect()
    try:
        row = conn.execute("SELECT MAX(id) AS m FROM orders").fetchone()
        order_id = (row["m"] or 100) + 1
        if not order_number:
            order_number = str(order_id)
        conn.execute(
            """INSERT INTO orders
               (id, order_number, client_id, order_date, deadline_date, invoice_number,
                invoice_amount, payment_status, notes, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (order_id, order_number, client_id, order_date, deadline_date, invoice_number,
             invoice_amount, payment_status, notes, datetime.now().isoformat()),
        )
        conn.commit()
        return order_id
    finally:
        conn.close()


def update_order(order_id: int, order_number: str, client_id: int, order_date: str,
                  deadline_date: str, invoice_number: str, invoice_amount: str,
                  payment_status: str, notes: str) -> None:
    conn = db.connect()
    try:
        conn.execute(
            """UPDATE orders SET order_number=?, client_id=?, order_date=?, deadline_date=?,
               invoice_number=?, invoice_amount=?, payment_status=?, notes=?
               WHERE id=?""",
            (order_number, client_id, order_date, deadline_date, invoice_number,
             invoice_amount, payment_status, notes, order_id),
        )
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
            """SELECT m.*, o.order_number AS order_number, c.name AS client_name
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
            """SELECT s.*, sup.name AS supplier_name
               FROM stock s LEFT JOIN suppliers sup ON sup.id = s.supplier_id
               ORDER BY s.diameter_mm, s.thickness_mm"""
        ).fetchall()
    finally:
        conn.close()


def create_stock(diameter_mm: float, thickness_mm: float, spare_count: int,
                  ordered_count: int, supplier_id: Optional[int] = None,
                  notes: str = "") -> int:
    conn = db.connect()
    try:
        cur = conn.execute(
            """INSERT INTO stock
               (diameter_mm, thickness_mm, spare_count, ordered_count, supplier_id, notes)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (diameter_mm, thickness_mm, spare_count, ordered_count, supplier_id, notes),
        )
        conn.commit()
        return cur.lastrowid
    finally:
        conn.close()


def update_stock(stock_id: int, diameter_mm: float, thickness_mm: float,
                  spare_count: int, ordered_count: int,
                  supplier_id: Optional[int], notes: str) -> None:
    conn = db.connect()
    try:
        conn.execute(
            """UPDATE stock SET diameter_mm=?, thickness_mm=?, spare_count=?,
               ordered_count=?, supplier_id=?, notes=? WHERE id=?""",
            (diameter_mm, thickness_mm, spare_count, ordered_count,
             supplier_id, notes, stock_id),
        )
        conn.commit()
    finally:
        conn.close()


def delete_stock(stock_id: int) -> None:
    conn = db.connect()
    try:
        conn.execute("DELETE FROM stock WHERE id=?", (stock_id,))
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

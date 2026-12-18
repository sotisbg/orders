"""CRUD достъп до данните. Всяка функция отваря и затваря собствена връзка,
което е достатъчно бързо за еднопотребителско локално приложение."""
import json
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


CLIENT_FIELDS = ("name", "country", "contact", "address", "city", "postcode",
                 "vat_number", "eik", "mol", "email", "phone")


def get_client(client_id: int):
    conn = db.connect()
    try:
        return conn.execute("SELECT * FROM clients WHERE id=?", (client_id,)).fetchone()
    finally:
        conn.close()


def update_client(client_id: int, name: str, country: str, contact: str, **extra) -> None:
    values = {"name": name, "country": country, "contact": contact}
    values.update({k: v for k, v in extra.items() if k in CLIENT_FIELDS})
    conn = db.connect()
    try:
        conn.execute(
            f"UPDATE clients SET {', '.join(f'{k}=?' for k in values)} WHERE id=?",
            (*values.values(), client_id),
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
                  payment_status: str, notes: str, order_type: str = "sale",
                  client_po: str = "") -> int:
    conn = db.connect()
    try:
        row = conn.execute("SELECT MAX(id) AS m FROM orders").fetchone()
        order_id = (row["m"] or 100) + 1
        if not order_number:
            order_number = str(order_id)
        conn.execute(
            """INSERT INTO orders
               (id, order_number, client_id, order_date, deadline_date, invoice_number,
                invoice_amount, payment_status, notes, created_at, order_type, client_po)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (order_id, order_number, client_id, order_date, deadline_date, invoice_number,
             invoice_amount, payment_status, notes, datetime.now().isoformat(), order_type,
             client_po or ""),
        )
        conn.commit()
        return order_id
    finally:
        conn.close()


def update_order(order_id: int, order_number: str, client_id: int, order_date: str,
                  deadline_date: str, invoice_number: str, invoice_amount: str,
                  payment_status: str, notes: str, order_type: str = "sale",
                  client_po: Optional[str] = None) -> None:
    conn = db.connect()
    try:
        conn.execute(
            """UPDATE orders SET order_number=?, client_id=?, order_date=?, deadline_date=?,
               invoice_number=?, invoice_amount=?, payment_status=?, notes=?, order_type=?
               WHERE id=?""",
            (order_number, client_id, order_date, deadline_date, invoice_number,
             invoice_amount, payment_status, notes, order_type, order_id),
        )
        if client_po is not None:
            conn.execute("UPDATE orders SET client_po=? WHERE id=?", (client_po, order_id))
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


def blank_key(blank_number: Optional[str]) -> str:
    """Ключ за сравнение на номера на заготовки: без интервали, главни букви,
    без префикса AR („AR2624“ = „2624“ = „ ar 2624 “)."""
    key = "".join(str(blank_number or "").split()).upper()
    if key.startswith("AR") and key[2:]:
        key = key[2:]
    return key


def find_blank_owner(blank_number: Optional[str], exclude_ids=()) -> Optional[str]:
    """Ако номерът на заготовка вече е зает от друго огледало (извън
    exclude_ids), връща текст къде е: „поръчка 110-2“ или „склада“."""
    key = blank_key(blank_number)
    if not key:
        return None
    exclude = {i for i in exclude_ids if i is not None}
    conn = db.connect()
    try:
        rows = conn.execute(
            """SELECT m.id, m.blank_number, o.order_number
               FROM mirrors m LEFT JOIN orders o ON o.id = m.order_id
               WHERE m.blank_number IS NOT NULL AND TRIM(m.blank_number) <> ''"""
        ).fetchall()
    finally:
        conn.close()
    for r in rows:
        if r["id"] in exclude or blank_key(r["blank_number"]) != key:
            continue
        if r["order_number"]:
            return f"поръчка {r['order_number']}"
        return "склада (Производство)"
    return None


def add_mirror(order_id: Optional[int], blank_number: Optional[str], diameter_mm: float,
                spec_text: str, coating_type: str, status: str = "no_blank",
                notes: str = "", thickness_mm: Optional[float] = None,
                material: str = "") -> int:
    conn = db.connect()
    try:
        cur = conn.execute(
            """INSERT INTO mirrors
               (order_id, blank_number, diameter_mm, thickness_mm, spec_text,
                coating_type, status, status_changed_at, notes, material)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (order_id, blank_number, diameter_mm, thickness_mm, spec_text,
             coating_type, status, datetime.now().isoformat(), notes, material),
        )
        # ново огледало направо със заготовка (не рефигуриране) - взема я от склада
        if _holds_blank(status):
            o = (conn.execute("SELECT order_type FROM orders WHERE id=?", (order_id,)).fetchone()
                 if order_id is not None else None)
            if o is None or (o["order_type"] or "") != "refigure":
                _take_blank(conn, cur.lastrowid, diameter_mm, thickness_mm)
        conn.commit()
        return cur.lastrowid
    finally:
        conn.close()


def update_mirror(mirror_id: int, blank_number: Optional[str], diameter_mm: float,
                   spec_text: str, coating_type: str, notes: str,
                   thickness_mm: Optional[float] = None, material: str = "") -> None:
    conn = db.connect()
    try:
        conn.execute(
            """UPDATE mirrors SET blank_number=?, diameter_mm=?, thickness_mm=?,
               spec_text=?, coating_type=?, notes=?, material=? WHERE id=?""",
            (blank_number, diameter_mm, thickness_mm, spec_text, coating_type,
             notes, material, mirror_id),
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


def _holds_blank(status) -> bool:
    """Огледало в този статус вече е взело заготовка."""
    return status not in ("no_blank", "cancelled")


def _stock_row(conn, diameter_mm, thickness_mm):
    key = stock_key(diameter_mm, thickness_mm)
    for s in conn.execute("SELECT id, diameter_mm, thickness_mm, spare_count, ordered_count "
                          "FROM stock"):
        if stock_key(s["diameter_mm"], s["thickness_mm"]) == key:
            return s
    return None


def _take_blank(conn, mirror_id, diameter_mm, thickness_mm) -> None:
    """Огледалото взема заготовка: от резервните, а ако са 0 - от поръчаните
    (значи поръчаната е пристигнала). Записва откъде в mirrors.blank_from."""
    s = _stock_row(conn, diameter_mm, thickness_mm)
    source = "none"
    if s is not None and (s["spare_count"] or 0) > 0:
        conn.execute("UPDATE stock SET spare_count=spare_count-1 WHERE id=?", (s["id"],))
        source = "spare"
    elif s is not None and (s["ordered_count"] or 0) > 0:
        conn.execute("UPDATE stock SET ordered_count=ordered_count-1 WHERE id=?", (s["id"],))
        source = "ordered"
    conn.execute("UPDATE mirrors SET blank_from=? WHERE id=?", (source, mirror_id))


def _return_blank(conn, mirror_id, diameter_mm, thickness_mm, source) -> None:
    """Огледалото се връща в „Няма бланка“ - заготовката отива там, откъдето е взета
    (огледало отпреди автоматиката, source=None - в резервните)."""
    s = _stock_row(conn, diameter_mm, thickness_mm)
    if s is not None and source == "ordered":
        conn.execute("UPDATE stock SET ordered_count=ordered_count+1 WHERE id=?", (s["id"],))
    elif s is not None and source in (None, "spare"):
        conn.execute("UPDATE stock SET spare_count=spare_count+1 WHERE id=?", (s["id"],))
    conn.execute("UPDATE mirrors SET blank_from=NULL WHERE id=?", (mirror_id,))


def _blank_taken_delta(old_status, new_status) -> int:
    """-1: огледалото взема заготовка от склада (от „Няма бланка“ напред);
    +1: връща се в „Няма бланка“ (поправка на грешна смяна); иначе 0."""
    if old_status == "no_blank" and _holds_blank(new_status):
        return -1
    if _holds_blank(old_status) and new_status == "no_blank":
        return 1
    return 0


def set_mirror_status(mirror_id: int, status: str) -> None:
    conn = db.connect()
    try:
        m = conn.execute(
            """SELECT m.status, m.diameter_mm, m.thickness_mm, m.blank_from, o.order_type
               FROM mirrors m LEFT JOIN orders o ON o.id = m.order_id WHERE m.id=?""",
            (mirror_id,),
        ).fetchone()
        if m is not None and m["status"] == status:
            return
        conn.execute(
            "UPDATE mirrors SET status=?, status_changed_at=? WHERE id=?",
            (status, datetime.now().isoformat(), mirror_id),
        )
        # рефигурирането е огледало на клиента - не взема заготовка
        if m is not None and (m["order_type"] or "") != "refigure":
            delta = _blank_taken_delta(m["status"], status)
            if delta < 0:
                _take_blank(conn, mirror_id, m["diameter_mm"], m["thickness_mm"])
            elif delta > 0:
                _return_blank(conn, mirror_id, m["diameter_mm"], m["thickness_mm"],
                              m["blank_from"])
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
            """SELECT m.*, o.order_number AS order_number, o.order_type AS order_type,
                      c.name AS client_name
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


def stock_key(diameter_mm, thickness_mm) -> tuple:
    """Ключ Ø×дебелина за сравняване на склад и огледала (без дебелина = 0)."""
    return (round(float(diameter_mm or 0), 1), round(float(thickness_mm or 0), 1))


def pending_demand():
    """Огледала, чакащи заготовка (статус no_blank), по Ø×дебелина:
    {stock_key: [№ поръчка или „склад“, ...]}. Чете се при всяко опресняване,
    затова следва всяка промяна на огледалата (диаметър, дебелина, статус)."""
    conn = db.connect()
    try:
        rows = conn.execute(
            """SELECT m.diameter_mm, m.thickness_mm, o.order_number
               FROM mirrors m LEFT JOIN orders o ON o.id = m.order_id
               WHERE m.status='no_blank'
               ORDER BY m.diameter_mm, m.thickness_mm, o.order_number"""
        ).fetchall()
        result = {}
        for r in rows:
            key = stock_key(r["diameter_mm"], r["thickness_mm"])
            result.setdefault(key, []).append(r["order_number"] or "склад")
        return result
    finally:
        conn.close()


# ---------- настройки в базата (фирма, номерация) ----------

def get_settings() -> dict:
    from app.company import COMPANY_DEFAULTS
    result = dict(COMPANY_DEFAULTS)
    conn = db.connect()
    try:
        for row in conn.execute("SELECT key, value FROM app_settings"):
            result[row["key"]] = row["value"]
        return result
    finally:
        conn.close()


def get_setting(key: str) -> str:
    return get_settings().get(key, "")


def save_settings(values: dict) -> None:
    conn = db.connect()
    try:
        conn.executemany(
            "INSERT INTO app_settings (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            [(k, "" if v is None else str(v)) for k, v in values.items()],
        )
        conn.commit()
    finally:
        conn.close()


# ---------- фактури, проформи, кредитни известия, Commercial Invoice ----------

INVOICE_FIELDS = (
    "doc_type", "number", "order_id", "client_id", "related_id", "issue_date",
    "tax_date", "due_date", "language", "currency", "exchange_rate",
    "vat_regime", "vat_rate", "vat_reason", "payment_method",
    "buyer_name", "buyer_address", "buyer_city", "buyer_country", "buyer_vat",
    "buyer_eik", "buyer_mol", "buyer_contact", "ship_to",
    "incoterms", "incoterms_place", "transport", "tracking", "packages",
    "gross_kg", "net_kg", "dimensions", "export_reason", "origin_declaration",
    "origin_agreement", "origin_criteria", "notes", "status", "advance_percent", "invoice_kind", "data_json",
    "show_hs_code", "show_origin",
)
LINE_FIELDS = ("description", "description_en", "hs_code", "origin", "qty",
               "unit", "unit_price", "mirror_id")

# Фактурите и известията (кредитни/дебитни) споделят една 10-цифрена поредица;
# проформите и самостоятелните CI имат свои.
NUMBER_SEQUENCES = {
    "invoice": ("invoice", "next_invoice_number"),
    "credit_note": ("invoice", "next_invoice_number"),
    "debit_note": ("invoice", "next_invoice_number"),
    "proforma": ("proforma", "next_proforma_number"),
    "commercial": ("commercial", "next_commercial_number"),
}


def _sequence_types(doc_type: str):
    seq = NUMBER_SEQUENCES[doc_type][0]
    return [t for t, (s, _k) in NUMBER_SEQUENCES.items() if s == seq]


def _sequence_numbers(doc_type: str):
    types = _sequence_types(doc_type)
    conn = db.connect()
    try:
        return conn.execute(
            f"SELECT id, number FROM invoices WHERE doc_type IN ({','.join('?' * len(types))})",
            types,
        ).fetchall()
    finally:
        conn.close()


def next_invoice_number(doc_type: str) -> str:
    """Следващият свободен номер: по-големият от настроения 'следващ номер'
    (напр. продължение на ръчния кочан) и последния издаден + 1."""
    seq, key = NUMBER_SEQUENCES[doc_type]
    try:
        start = int(get_setting(key) or 1)
    except ValueError:
        start = 1
    numeric = [int(r["number"]) for r in _sequence_numbers(doc_type)
               if str(r["number"]).strip().isdigit()]
    n = max([start] + [x + 1 for x in numeric])
    return str(n).zfill(10) if seq == "invoice" else str(n)


def invoice_number_taken(doc_type: str, number: str, exclude_id=None) -> bool:
    key = number.strip().lstrip("0")
    return any(r["number"].strip().lstrip("0") == key and r["id"] != exclude_id
               for r in _sequence_numbers(doc_type))


def save_invoice(invoice_id, fields: dict, lines: list) -> int:
    values = {k: fields.get(k) for k in INVOICE_FIELDS if k in fields}
    conn = db.connect()
    try:
        if invoice_id is None:
            values.setdefault("status", "issued")
            values["created_at"] = datetime.now().isoformat()
            cur = conn.execute(
                f"INSERT INTO invoices ({', '.join(values)}) "
                f"VALUES ({', '.join('?' * len(values))})",
                tuple(values.values()),
            )
            invoice_id = cur.lastrowid
        else:
            conn.execute(
                f"UPDATE invoices SET {', '.join(f'{k}=?' for k in values)} WHERE id=?",
                (*values.values(), invoice_id),
            )
            conn.execute("DELETE FROM invoice_lines WHERE invoice_id=?", (invoice_id,))
        for pos, line in enumerate(lines, start=1):
            conn.execute(
                f"INSERT INTO invoice_lines (invoice_id, pos, {', '.join(LINE_FIELDS)}) "
                f"VALUES (?, ?, {', '.join('?' * len(LINE_FIELDS))})",
                (invoice_id, pos, *(line.get(k) for k in LINE_FIELDS)),
            )
        conn.commit()
        return invoice_id
    finally:
        conn.close()


def get_invoice(invoice_id: int):
    conn = db.connect()
    try:
        inv = conn.execute(
            """SELECT i.*, o.order_number AS order_number, o.client_po AS client_po,
                      r.number AS related_number, r.issue_date AS related_date,
                      r.doc_type AS related_type
               FROM invoices i
               LEFT JOIN orders o ON o.id = i.order_id
               LEFT JOIN invoices r ON r.id = i.related_id
               WHERE i.id=?""",
            (invoice_id,),
        ).fetchone()
        lines = conn.execute(
            "SELECT * FROM invoice_lines WHERE invoice_id=? ORDER BY pos", (invoice_id,)
        ).fetchall()
        return inv, lines
    finally:
        conn.close()


def set_invoice_origin(invoice_id: int, agreement: str, text: str, criteria: str) -> None:
    """Записва само декларацията за произход на документа (без редовете)."""
    conn = db.connect()
    try:
        conn.execute("UPDATE invoices SET origin_agreement=?, origin_declaration=?, "
                     "origin_criteria=? WHERE id=?", (agreement, text, criteria, invoice_id))
        conn.commit()
    finally:
        conn.close()


def order_origin_invoice(order_id: int):
    """Документът, към който се прави декларация за произход на поръчката:
    най-новата неанулирана фактура, иначе проформа (без авансовите). None - няма."""
    found = {}
    for entry in list_invoices(doc_types=["invoice", "proforma"]):
        inv = entry["invoice"]
        if inv["order_id"] != order_id or inv["status"] == "cancelled" or is_advance_kind(inv):
            continue
        best = found.get(inv["doc_type"])
        if best is None or inv["id"] > best:
            found[inv["doc_type"]] = inv["id"]
    return found.get("invoice") or found.get("proforma")


def invoice_totals(inv, lines) -> dict:
    base = round(sum((l["qty"] or 0) * (l["unit_price"] or 0) for l in lines), 2)
    rate = inv["vat_rate"] or 0
    vat = round(base * rate / 100, 2)
    return {"base": base, "vat": vat, "total": round(base + vat, 2)}


def list_invoices(date_from: str = "", date_to: str = "", doc_types=None):
    """Документи с изчислени суми и платено, най-новите първо."""
    conn = db.connect()
    try:
        sql = """SELECT i.*, o.order_number AS order_number,
                        r.number AS related_number
                 FROM invoices i
                 LEFT JOIN orders o ON o.id = i.order_id
                 LEFT JOIN invoices r ON r.id = i.related_id WHERE 1=1"""
        params = []
        if date_from:
            sql += " AND i.issue_date >= ?"
            params.append(date_from)
        if date_to:
            sql += " AND i.issue_date <= ?"
            params.append(date_to)
        if doc_types:
            sql += f" AND i.doc_type IN ({','.join('?' * len(doc_types))})"
            params.extend(doc_types)
        sql += " ORDER BY i.issue_date DESC, i.id DESC"
        result = []
        for inv in conn.execute(sql, params).fetchall():
            lines = conn.execute(
                "SELECT qty, unit_price FROM invoice_lines WHERE invoice_id=?", (inv["id"],)
            ).fetchall()
            paid = conn.execute(
                "SELECT COALESCE(SUM(amount), 0) AS s FROM payments WHERE invoice_id=?",
                (inv["id"],),
            ).fetchone()["s"]
            totals = invoice_totals(inv, lines)
            result.append({"invoice": inv, **totals, "paid": round(float(paid), 2)})
        return result
    finally:
        conn.close()


def set_invoice_status(invoice_id: int, status: str) -> None:
    conn = db.connect()
    try:
        conn.execute("UPDATE invoices SET status=? WHERE id=?", (status, invoice_id))
        conn.commit()
    finally:
        conn.close()


def delete_invoice(invoice_id: int) -> None:
    conn = db.connect()
    try:
        conn.execute("DELETE FROM payments WHERE invoice_id=?", (invoice_id,))
        conn.execute("DELETE FROM invoice_lines WHERE invoice_id=?", (invoice_id,))
        conn.execute("UPDATE invoices SET related_id=NULL WHERE related_id=?", (invoice_id,))
        conn.execute("DELETE FROM invoices WHERE id=?", (invoice_id,))
        conn.commit()
    finally:
        conn.close()


def list_payments(invoice_id: int):
    conn = db.connect()
    try:
        return conn.execute(
            "SELECT * FROM payments WHERE invoice_id=? ORDER BY pay_date, id", (invoice_id,)
        ).fetchall()
    finally:
        conn.close()


def add_payment(invoice_id: int, pay_date: str, amount: float, method: str,
                notes: str = "") -> None:
    conn = db.connect()
    try:
        conn.execute(
            "INSERT INTO payments (invoice_id, pay_date, amount, method, notes) "
            "VALUES (?, ?, ?, ?, ?)",
            (invoice_id, pay_date, amount, method, notes),
        )
        conn.commit()
    finally:
        conn.close()


def move_payments(from_invoice_id: int, to_invoice_id: int) -> None:
    """Прехвърля плащанията (напр. от проформа към издадената по нея фактура)."""
    conn = db.connect()
    try:
        conn.execute("UPDATE payments SET invoice_id=? WHERE invoice_id=?",
                     (to_invoice_id, from_invoice_id))
        conn.commit()
    finally:
        conn.close()


def invoiced_proformas(kind: str = "") -> dict:
    """{id на проформа: № на фактурата, издадена по нея} (без анулираните).
    kind='' - окончателни фактури, 'advance' - авансови."""
    conn = db.connect()
    try:
        rows = conn.execute(
            """SELECT i.related_id, i.number FROM invoices i
               JOIN invoices p ON p.id = i.related_id
               WHERE i.doc_type='invoice' AND p.doc_type='proforma'
                 AND i.status != 'cancelled' AND COALESCE(i.invoice_kind, '') = ?""",
            (kind,),
        ).fetchall()
        return {r["related_id"]: r["number"] for r in rows}
    finally:
        conn.close()


def advance_invoices(proforma_id=None, order_id=None, exclude_id=None):
    """Авансовите фактури (неанулирани) по проформа или по поръчка, с
    данъчната им основа - за приспадане в окончателната фактура."""
    if proforma_id is None and order_id is None:
        return []
    conn = db.connect()
    try:
        rows = conn.execute(
            """SELECT * FROM invoices
               WHERE doc_type='invoice' AND invoice_kind='advance' AND status != 'cancelled'
                 AND (related_id IS ? OR order_id IS ?) AND id IS NOT ?
               ORDER BY issue_date, id""",
            (proforma_id if proforma_id is not None else -1,
             order_id if order_id is not None else -1, exclude_id),
        ).fetchall()
        result = []
        for inv in rows:
            lines = conn.execute(
                "SELECT qty, unit_price FROM invoice_lines WHERE invoice_id=?", (inv["id"],)
            ).fetchall()
            result.append({"invoice": inv, **invoice_totals(inv, lines)})
        return result
    finally:
        conn.close()


def delete_payment(payment_id: int) -> None:
    conn = db.connect()
    try:
        conn.execute("DELETE FROM payments WHERE id=?", (payment_id,))
        conn.commit()
    finally:
        conn.close()


def set_order_payment_status(order_id: int, payment_status: str) -> None:
    conn = db.connect()
    try:
        conn.execute("UPDATE orders SET payment_status=? WHERE id=?",
                     (payment_status, order_id))
        conn.commit()
    finally:
        conn.close()


def set_order_invoice(order_id: int, invoice_number: str, invoice_amount: str) -> None:
    conn = db.connect()
    try:
        conn.execute(
            "UPDATE orders SET invoice_number=?, invoice_amount=? WHERE id=?",
            (invoice_number, invoice_amount, order_id),
        )
        conn.commit()
    finally:
        conn.close()


def list_orders_in_period(date_from: str, date_to: str, by: str = "order_date"):
    """Поръчки, чиято дата (на заявка или краен срок) е в интервала."""
    column = "deadline_date" if by == "deadline_date" else "order_date"
    return [
        o for o in list_orders()
        if o["order"][column] and date_from <= o["order"][column][:10] <= date_to
    ]


# ---------- цени на поръчката (общи за потвърждение, проформа, фактура) ----------

def prices_from_lines(fields, lines) -> dict:
    """Ценови редове (без приспаднат аванс) + валута и ДДС от данните на документ."""
    from app.invoice_lines import strip_customs_part
    keep = []
    for l in lines:
        if (l["unit_price"] or 0) < 0 or not (l["description"] or l["description_en"]):
            continue
        keep.append({"description": strip_customs_part(l["description"] or ""),
                     "description_en": strip_customs_part(l["description_en"] or ""),
                     "qty": l["qty"] or 0, "unit_price": l["unit_price"] or 0})
    return {"currency": fields["currency"] or "EUR", "vat_regime": fields["vat_regime"] or "",
            "vat_rate": fields["vat_rate"] or 0,
            "advance_percent": fields["advance_percent"] or 0, "lines": keep}


def save_order_prices(order_id: int, prices: dict) -> None:
    conn = db.connect()
    try:
        conn.execute("UPDATE orders SET prices_json=? WHERE id=?",
                     (json.dumps(prices, ensure_ascii=False), order_id))
        conn.commit()
    finally:
        conn.close()


def order_prices(order_id: int):
    """Цените на поръчката: последно записаните (от потвърждение, проформа или
    фактура), а за стари поръчки - от най-новата неанулирана проформа/фактура.
    None, ако никъде няма цени."""
    conn = db.connect()
    try:
        row = conn.execute("SELECT prices_json FROM orders WHERE id=?", (order_id,)).fetchone()
    finally:
        conn.close()
    if row and row["prices_json"]:
        try:
            data = json.loads(row["prices_json"])
            if data.get("lines"):
                return data
        except ValueError:
            pass
    for entry in list_invoices(doc_types=["proforma", "invoice"]):
        inv = entry["invoice"]
        if inv["order_id"] != order_id or inv["status"] == "cancelled" or is_advance_kind(inv):
            continue
        _inv, lines = get_invoice(inv["id"])
        data = prices_from_lines(
            {"currency": inv["currency"], "vat_regime": inv["vat_regime"],
             "vat_rate": inv["vat_rate"],
             "advance_percent": inv["advance_percent"] if inv["doc_type"] == "proforma" else 0},
            lines)
        if data["lines"]:
            return data
    return None


def is_advance_kind(inv) -> bool:
    return "invoice_kind" in inv.keys() and (inv["invoice_kind"] or "") == "advance"


# ---------- потвърждение на поръчка като документ ----------

CONFIRMATION_TYPE = "order_confirmation"
CONFIRMATION_LABEL = "Потвърждение на поръчка"


def get_order_confirmation(order_id: int):
    """(id на документа, данни) на записаното потвърждение за поръчката или None."""
    conn = db.connect()
    try:
        row = conn.execute(
            "SELECT id, data_json FROM invoices WHERE doc_type=? AND order_id=? "
            "ORDER BY id DESC LIMIT 1", (CONFIRMATION_TYPE, order_id)).fetchone()
    finally:
        conn.close()
    if not row or not row["data_json"]:
        return None
    try:
        return row["id"], json.loads(row["data_json"])
    except ValueError:
        return None


def save_order_confirmation(order_id: int, data: dict) -> int:
    """Записва потвърждението като документ във "Фактури" (по едно на поръчка -
    повторният запис го обновява)."""
    order, _mirrors = get_order(order_id)
    client = get_client(order["client_id"])
    try:
        d, m, y = data["confirm_date"].split(".")
        issue = f"{int(y):04d}-{int(m):02d}-{int(d):02d}"
    except (ValueError, KeyError):
        issue = datetime.now().date().isoformat()
    existing = get_order_confirmation(order_id)
    fields = {
        "doc_type": CONFIRMATION_TYPE, "number": data["order_number"], "order_id": order_id,
        "client_id": order["client_id"], "issue_date": issue, "language": data["lang"],
        "currency": data["currency"], "exchange_rate": 1, "vat_regime": data["vat_regime"],
        "vat_rate": data["vat_rate"], "buyer_name": data["buyer_name"],
        "buyer_address": data["buyer_address"], "buyer_country": client["country"] or "",
        "buyer_vat": data["buyer_vat"], "buyer_eik": data["buyer_eik"],
        "buyer_mol": data["buyer_mol"], "buyer_contact": data["buyer_contact"],
        "notes": data["notes"], "advance_percent": data["advance_percent"] or None,
        "data_json": json.dumps(data, ensure_ascii=False),
    }
    lines = [{**l, "unit": "бр."} for l in data["lines"]]
    return save_invoice(existing[0] if existing else None, fields, lines)

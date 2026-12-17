"""Тристранно сливане на базата по записи.

base   - копието от последната успешна синхронизация (общо за двата компютъра);
local  - базата на този компютър;
out    - започва като копие на общата база и в него се нанасят промените,
         направени тук след base.

По таблици и по записи (по първичния ключ):
- нов запис тук → добавя се; ако номерът (id) вече е зает в общата, получава
  нов, а препратките към него в другите нови/променени записи се поправят;
- променен запис → поле по поле: каквото е променено само от едната страна,
  се взема; поле, променено различно и от двете → конфликт (пита се);
- изтрит тук → изтрива се и в общата, ако там не е пипан (иначе конфликт).
Промените от общата вече са в out. Броячите `next_*` в app_settings се сливат
с по-голямата стойност. Накрая се търсят дублирани номера (поръчка, документ,
огледало) и висящи препратки - те се връщат като предупреждения.
"""
import json
import sqlite3
from dataclasses import dataclass, field

# по реда на зависимостите (родителите преди децата)
TABLE_ORDER = ["clients", "suppliers", "stock", "orders", "mirrors",
               "invoices", "invoice_lines", "payments", "app_settings"]
# препратки, които не са обявени като FOREIGN KEY в схемата
EXTRA_FK = {("invoice_lines", "mirror_id"): "mirrors"}
SKIP_TABLES = {"sqlite_sequence"}

TABLE_LABELS = {
    "clients": "Клиент", "suppliers": "Доставчик", "stock": "Склад",
    "orders": "Поръчка", "mirrors": "Огледало", "invoices": "Документ",
    "invoice_lines": "Ред на документ", "payments": "Плащане",
    "app_settings": "Настройка",
}

COLUMN_LABELS = {
    "name": "Име", "country": "Държава", "contact": "Контакт", "address": "Адрес",
    "city": "Град", "postcode": "Пощ. код", "vat_number": "ДДС №", "eik": "ЕИК",
    "mol": "МОЛ", "email": "Имейл", "phone": "Телефон", "notes": "Бележки",
    "order_number": "№ поръчка", "client_id": "Клиент", "order_date": "Дата",
    "deadline_date": "Срок", "invoice_number": "№ фактура", "invoice_amount": "Сума",
    "payment_status": "Плащане", "order_type": "Вид", "prices_json": "Цени",
    "client_po": "PO № на клиента", "order_id": "Поръчка", "blank_number": "№ огледало",
    "diameter_mm": "Диаметър", "thickness_mm": "Дебелина", "spec_text": "Спецификация",
    "coating_type": "Покритие", "status": "Статус", "status_changed_at": "Статус сменен",
    "material": "Материал", "spare_count": "Резервни", "ordered_count": "Поръчани",
    "number": "Номер", "issue_date": "Дата на издаване", "due_date": "Падеж",
    "description": "Описание", "qty": "Количество", "unit_price": "Ед. цена",
    "amount": "Сума", "pay_date": "Дата на плащане", "value": "Стойност",
}


@dataclass
class Conflict:
    table: str
    pk: object
    column: str            # "*" = целият запис (изтрит от едната страна)
    kind: str              # field / local_deleted / shared_deleted
    label: str
    local: object = None
    shared: object = None
    default: str = "shared"

    @property
    def column_label(self) -> str:
        if self.column == "*":
            return "целият запис"
        return COLUMN_LABELS.get(self.column, self.column)

    @property
    def key(self) -> str:
        return f"{self.table}|{self.pk}|{self.column}"


@dataclass
class Report:
    conflicts: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    added: int = 0
    updated: int = 0
    deleted: int = 0


def _rows(conn, table, cols, pk):
    if table not in _tables(conn):
        return {}
    have = _cols(conn, table)
    sel = ", ".join(f'"{c}"' if c in have else "NULL" for c in cols)
    return {r[cols.index(pk)]: dict(zip(cols, r))
            for r in conn.execute(f'SELECT {sel} FROM "{table}"')}


def _tables(conn) -> set:
    return {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def _cols(conn, table) -> list:
    return [r[1] for r in conn.execute(f'PRAGMA table_info("{table}")')]


def _pk(conn, table) -> str:
    pks = [r[1] for r in conn.execute(f'PRAGMA table_info("{table}")') if r[5]]
    return pks[0] if len(pks) == 1 else ""


def _fks(conn, table) -> dict:
    fks = {r[3]: r[2] for r in conn.execute(f'PRAGMA foreign_key_list("{table}")')}
    for (t, col), ref in EXTRA_FK.items():
        if t == table:
            fks[col] = ref
    return fks


def _unique_sets(conn, table) -> list:
    sets = []
    for idx in conn.execute(f'PRAGMA index_list("{table}")'):
        if idx[2] and idx[3] != "pk":
            sets.append([r[2] for r in conn.execute(f'PRAGMA index_info("{idx[1]}")')])
    return sets


def _seq(conn, table) -> int:
    try:
        r = conn.execute("SELECT seq FROM sqlite_sequence WHERE name=?", (table,)).fetchone()
        return r[0] if r else 0
    except sqlite3.Error:
        return 0


def describe(conn, table, row) -> str:
    """Кратко име на запис за човек."""
    lab = TABLE_LABELS.get(table, table)
    if not row:
        return lab

    def g(k):
        return row.get(k) if isinstance(row, dict) else None
    if table == "clients" or table == "suppliers":
        return f"{lab} „{g('name')}“"
    if table == "orders":
        return f"{lab} {g('order_number')}"
    if table == "mirrors":
        return f"{lab} {g('blank_number') or ''} Ø{g('diameter_mm') or ''}".strip()
    if table == "invoices":
        return f"{lab} {g('doc_type')} {g('number')}"
    if table == "invoice_lines":
        num = conn.execute("SELECT doc_type || ' ' || number FROM invoices WHERE id=?",
                           (g("invoice_id"),)).fetchone()
        return f"{lab} {g('pos')} ({num[0] if num else '?'})"
    if table == "payments":
        return f"{lab} {g('pay_date')} {g('amount')}"
    if table == "stock":
        return f"{lab} Ø{g('diameter_mm')}×{g('thickness_mm')}"
    if table == "app_settings":
        return f"{lab} {g('key')}"
    return f"{lab} #{g('id')}"


def _num(v):
    try:
        return int(str(v).strip())
    except (TypeError, ValueError):
        return None


def _dups(conn) -> set:
    out = set()
    q = [
        ("№ поръчка", "SELECT order_number FROM orders WHERE TRIM(COALESCE(order_number,''))<>'' "
                      "GROUP BY order_number HAVING COUNT(*)>1"),
        ("№ документ", "SELECT doc_type || ' ' || number FROM invoices "
                       "WHERE doc_type<>'order_confirmation' "
                       "GROUP BY doc_type, number HAVING COUNT(*)>1"),
        ("№ огледало", "SELECT blank_number FROM mirrors WHERE TRIM(COALESCE(blank_number,''))<>'' "
                       "GROUP BY blank_number HAVING COUNT(*)>1"),
    ]
    for lab, sql in q:
        try:
            out |= {f"{lab} {r[0]}" for r in conn.execute(sql)}
        except sqlite3.Error:
            pass
    return out


def merge(base_path: str, local_path: str, out_path: str, choices: dict | None = None) -> Report:
    """Нанася промените base→local върху out (копие на общата). `choices`:
    {Conflict.key: 'local'|'shared'}; без избор се взема Conflict.default.
    Всички три бази трябва да са с текущата схема (мигрирани)."""
    choices = choices or {}
    rep = Report()
    cb, cl, co = (sqlite3.connect(p) for p in (base_path, local_path, out_path))
    try:
        co.execute("PRAGMA foreign_keys = OFF")
        dups_before = _dups(co)
        tables = _tables(co) - SKIP_TABLES
        order = [t for t in TABLE_ORDER if t in tables] + sorted(tables - set(TABLE_ORDER))
        idmap: dict = {t: {} for t in order}
        fks = {t: _fks(co, t) for t in order}
        pending_deletes = []

        def remap(table, row):
            row = dict(row)
            for col, ref in fks[table].items():
                if col in row and row[col] in idmap.get(ref, {}):
                    row[col] = idmap[ref][row[col]]
            if table == "invoices" and row.get("data_json"):
                try:
                    d = json.loads(row["data_json"])
                    if d.get("order_id") in idmap.get("orders", {}):
                        d["order_id"] = idmap["orders"][d["order_id"]]
                        row["data_json"] = json.dumps(d, ensure_ascii=False)
                except (ValueError, AttributeError):
                    pass
            return row

        def insert(table, row):
            cols = list(row)
            co.execute(f'INSERT INTO "{table}" ({", ".join(chr(34) + c + chr(34) for c in cols)}) '
                       f'VALUES ({", ".join("?" * len(cols))})', [row[c] for c in cols])

        def update(table, pk, pkval, col, val):
            co.execute(f'UPDATE "{table}" SET "{col}"=? WHERE "{pk}"=?', (val, pkval))

        def merge_fields(table, pk, pkval, b, l, s):
            """b може да е None (записът е нов и от двете страни)."""
            changed = False
            for col in l:
                if col == pk:
                    continue
                bv = b.get(col) if b else object()
                lv, sv = l[col], s.get(col)
                if lv == sv or (b is not None and lv == bv):
                    continue
                if b is not None and sv == bv:
                    update(table, pk, pkval, col, lv)
                    changed = True
                    continue
                if table == "app_settings" and str(pkval).startswith("next_") and col == "value":
                    nl, ns = _num(lv), _num(sv)
                    if nl is not None and ns is not None:
                        if nl > ns:
                            update(table, pk, pkval, col, lv)
                            changed = True
                        continue
                c = Conflict(table, pkval, col, "field", describe(co, table, s), lv, sv)
                rep.conflicts.append(c)
                if choices.get(c.key, c.default) == "local":
                    update(table, pk, pkval, col, lv)
                    changed = True
            return changed

        for table in order:
            cols = _cols(co, table)
            pk = _pk(co, table)
            if not pk:
                continue
            B = _rows(cb, table, cols, pk)
            L = _rows(cl, table, cols, pk)
            S = _rows(co, table, cols, pk)
            uniques = _unique_sets(co, table)
            int_pk = all(isinstance(k, int) for k in list(S) + list(L) + list(B))

            # 1) номера за новите тук записи
            new_local = sorted(k for k in L if k not in B)
            if int_pk:
                top = max([0, _seq(co, table), _seq(cl, table), *S, *L, *B])
                for k in new_local:
                    if k in S or k <= _seq(co, table):
                        top += 1
                        idmap[table][k] = top
            # 2) нови тук
            for k in new_local:
                row = remap(table, L[k])
                nk = idmap[table].get(k, k)
                row[pk] = nk
                same = None
                if nk in S:
                    same = nk
                else:
                    for u in uniques:
                        for sk, srow in S.items():
                            if all(srow.get(c) == row.get(c) for c in u):
                                same = sk
                                break
                        if same is not None:
                            break
                if same is not None:        # същият запис е добавен и в общата
                    if int_pk:
                        idmap[table][k] = same
                    if merge_fields(table, pk, same, None, row, S[same]):
                        rep.updated += 1
                    continue
                insert(table, row)
                S[nk] = row
                rep.added += 1
            # 3) променени тук
            for k in L:
                if k not in B or L[k] == B[k]:
                    continue
                row = remap(table, L[k])
                if k not in S:              # тук е променен, в общата - изтрит
                    c = Conflict(table, k, "*", "shared_deleted", describe(cl, table, L[k]),
                                 "променен", "изтрит", default="local")
                    rep.conflicts.append(c)
                    if choices.get(c.key, c.default) == "local":
                        insert(table, row)
                        S[k] = row
                        rep.added += 1
                    continue
                if merge_fields(table, pk, k, B[k], row, S[k]):
                    rep.updated += 1
            # 4) изтрити тук - след всички таблици, от децата към родителите
            for k in B:
                if k not in L and k in S:
                    pending_deletes.append((table, pk, k, B[k], S[k]))

        refs = {}   # таблица -> [(дете, колона)]
        for t in order:
            for col, ref in fks[t].items():
                refs.setdefault(ref, []).append((t, col))
        for table, pk, k, b, s in reversed(pending_deletes):
            if s != b:
                c = Conflict(table, k, "*", "local_deleted", describe(co, table, s),
                             "изтрит", "променен", default="shared")
                rep.conflicts.append(c)
                if choices.get(c.key, c.default) != "local":
                    continue
            users = [t for t, col in refs.get(table, [])
                     if co.execute(f'SELECT 1 FROM "{t}" WHERE "{col}"=? LIMIT 1', (k,)).fetchone()]
            if users:
                rep.warnings.append(f"{describe(co, table, s)}: изтрит тук, но в общата има "
                                    f"свързани записи ({', '.join(TABLE_LABELS.get(u, u) for u in users)})"
                                    " - оставен е.")
                continue
            co.execute(f'DELETE FROM "{table}" WHERE "{pk}"=?', (k,))
            rep.deleted += 1

        for d in sorted(_dups(co) - dups_before):
            rep.warnings.append(f"Дублиран {d} (издаден и на двата компютъра) - проверете.")
        for t, rowid, parent, _fk in co.execute("PRAGMA foreign_key_check"):
            rep.warnings.append(f"{TABLE_LABELS.get(t, t)} #{rowid}: сочи към изтрит запис "
                                f"({TABLE_LABELS.get(parent, parent)}).")
        co.commit()
    finally:
        for c in (cb, cl, co):
            c.close()
    return rep

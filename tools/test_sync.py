"""Тест на синхронизацията (app/sync.py) върху КОПИЕ на базата във временна папка.
python tools/test_sync.py [път до база за копиране]"""
import os
import shutil
import sqlite3
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
SRC = sys.argv[1] if len(sys.argv) > 1 else r"D:\Astroreflect\Orders\orders.db"

work = tempfile.mkdtemp(prefix="orders_sync_test_")
os.environ["APPDATA"] = os.path.join(work, "remote_appdata")   # „другият компютър“
host = os.path.join(work, "host_share")                         # общата папка
os.makedirs(host)
shutil.copy2(SRC, os.path.join(host, "orders.db"))

from app import db, settings, sync  # noqa: E402

settings.set_value("shared_dir", host)
settings.set_value("pdf_dir", os.path.join(work, "remote_pdf"))
local = db.db_path()
shared = sync.shared_db_path()
fails = []


def check(name, cond):
    print(("OK   " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)


def add_client(path, name):
    c = sqlite3.connect(path)
    c.execute("INSERT INTO clients(name) VALUES (?)", (name,))
    c.commit()
    c.close()


def has_client(path, name):
    c = sqlite3.connect(path)
    n = c.execute("SELECT COUNT(*) FROM clients WHERE name=?", (name,)).fetchone()[0]
    c.close()
    return n > 0


r = sync.sync_db()
check("1. първа синхронизация без локална база -> pulled", r.status == "pulled")
check("   локалната = общата", sync.content_hash(local) == sync.content_hash(shared))
db.init_db()
r = sync.sync_db()
check("2. без промени -> same (init_db не променя съдържанието)", r.status == "same")

add_client(local, "ТЕСТ-локален")
r = sync.sync_db()
check("3. промяна тук -> pushed", r.status == "pushed" and has_client(shared, "ТЕСТ-локален"))

add_client(shared, "ТЕСТ-общ")
r = sync.sync_db()
check("4. промяна в общата -> pulled", r.status == "pulled" and has_client(local, "ТЕСТ-общ"))

def q(path, sql, args=()):
    c = sqlite3.connect(path)
    r = c.execute(sql, args).fetchall()
    c.close()
    return r


def ex(path, sql, args=()):
    c = sqlite3.connect(path)
    cur = c.execute(sql, args)
    c.commit()
    c.close()
    return cur.lastrowid


def same_db():
    return sync.content_hash(local) == sync.content_hash(shared)


check("   има снимък на базата", os.path.isfile(sync.base_path()))

# 5) нов клиент и от двете страни -> слети и двата, без конфликт
add_client(local, "К1-локален")
add_client(shared, "К1-общ")
r = sync.sync_db()
check("5. и двете добавят -> merged", r.status == "merged")
check("   и двата клиента са и в двете бази", all(has_client(p, n) for p in (local, shared)
                                                for n in ("К1-локален", "К1-общ")))
check("   еднакви бази и после -> same", same_db() and sync.sync_db().status == "same")
check("   копия преди сливането в _sync_сливания",
      len(os.listdir(os.path.join(host, sync.MERGE_DIR))) == 2)

# 6) нова поръчка с огледало тук, нова поръчка в общата със същото id
cid = q(local, "SELECT MIN(id) FROM clients")[0][0]
oid_new = q(local, "SELECT MAX(id) FROM orders")[0][0] + 1
ex(local, "INSERT INTO orders(id, order_number, client_id) VALUES (?, 'П-ЛОК', ?)", (oid_new, cid))
ex(local, "INSERT INTO mirrors(order_id, blank_number, status) VALUES (?, 'ОГЛ-ЛОК', 'no_blank')", (oid_new,))
ex(local, "INSERT INTO invoices(doc_type, number, order_id, data_json) VALUES "
          "('order_confirmation', 'П-ЛОК', ?, ?)", (oid_new, '{"order_id": %d}' % oid_new))
ex(shared, "INSERT INTO orders(id, order_number, client_id) VALUES (?, 'П-ОБЩ', ?)", (oid_new, cid))
r = sync.sync_db()
check("6. id-сблъсък на поръчки -> merged", r.status == "merged")
lok = q(local, "SELECT id FROM orders WHERE order_number='П-ЛОК'")
obs = q(local, "SELECT id FROM orders WHERE order_number='П-ОБЩ'")
check("   двете поръчки са с различни id", lok and obs and lok[0][0] != obs[0][0])
check("   огледалото сочи към преномерираната поръчка",
      q(local, "SELECT order_id FROM mirrors WHERE blank_number='ОГЛ-ЛОК'")[0][0] == lok[0][0])
check("   data_json.order_id е преномериран",
      '"order_id": %d' % lok[0][0] in q(local, "SELECT data_json FROM invoices WHERE number='П-ЛОК'")[0][0])
check("   общата е същата", same_db())

# 7) различни полета на един запис -> автоматично
oid = obs[0][0]
ex(local, "UPDATE orders SET notes='бележка-тук' WHERE id=?", (oid,))
ex(shared, "UPDATE orders SET payment_status='paid' WHERE id=?", (oid,))
r = sync.sync_db()
check("7. различни полета -> merged и двете промени",
      r.status == "merged" and q(shared, "SELECT notes, payment_status FROM orders WHERE id=?", (oid,))
      == [("бележка-тук", "paid")])

# 8) едно и също поле -> конфликт, избор
ex(local, "UPDATE orders SET notes='Н-тук', deadline_date='2027-01-01' WHERE id=?", (oid,))
ex(shared, "UPDATE orders SET notes='Н-общ' WHERE id=?", (oid,))
r = sync.sync_db()
check("8. едно поле -> conflict с 1 разлика",
      r.status == "conflict" and r.merge and len(r.merge.report.conflicts) == 1
      and r.merge.report.conflicts[0].column == "notes")
k = r.merge.report.conflicts[0].key
r = sync.finish_merge(r, {k: "local"})
check("   избор „тук“: notes=Н-тук, срокът също е слят",
      q(shared, "SELECT notes, deadline_date FROM orders WHERE id=?", (oid,)) == [("Н-тук", "2027-01-01")]
      and same_db())
ex(local, "UPDATE orders SET notes='А' WHERE id=?", (oid,))
ex(shared, "UPDATE orders SET notes='Б' WHERE id=?", (oid,))
r = sync.sync_db()
work = r.merge.work
sync.discard(r)
check("   отказ: нищо не е пипнато, временната папка е изтрита",
      q(local, "SELECT notes FROM orders WHERE id=?", (oid,)) == [("А",)]
      and q(shared, "SELECT notes FROM orders WHERE id=?", (oid,)) == [("Б",)]
      and not os.path.exists(work))
r = sync.sync_db()
r = sync.finish_merge(r, {})
check("   без избор -> остава общата", q(local, "SELECT notes FROM orders WHERE id=?", (oid,)) == [("Б",)])

# 9) изтриване
ex(local, "DELETE FROM mirrors WHERE blank_number='ОГЛ-ЛОК'")
ex(local, "DELETE FROM clients WHERE name='К1-общ'")
add_client(shared, "К9")
r = sync.sync_db()
check("9. изтрито тук (непипнато там) -> изтрито и в общата",
      r.status == "merged" and not q(shared, "SELECT 1 FROM mirrors WHERE blank_number='ОГЛ-ЛОК'")
      and not has_client(shared, "К1-общ") and has_client(local, "К9"))
ex(local, "DELETE FROM clients WHERE name='К9'")
ex(shared, "UPDATE clients SET phone='123' WHERE name='К9'")
r = sync.sync_db()
check("   изтрито тук, променено там -> конфликт „целият запис“",
      r.status == "conflict" and r.merge.report.conflicts[0].column == "*")
sync.finish_merge(r, {})
check("   по подразбиране записът остава", has_client(local, "К9") and same_db())

# 10) броячи и дублирани номера
ex(local, "UPDATE app_settings SET value='77' WHERE key='next_invoice_number'")
ex(shared, "UPDATE app_settings SET value='75' WHERE key='next_invoice_number'")
ex(local, "INSERT INTO invoices(doc_type, number) VALUES ('invoice', '9999999901')")
ex(shared, "INSERT INTO invoices(doc_type, number) VALUES ('invoice', '9999999901')")
r = sync.sync_db()
check("10. next_invoice_number -> по-големият, без конфликт",
      r.status == "merged" and q(shared, "SELECT value FROM app_settings WHERE key='next_invoice_number'") == [("77",)])
check("   предупреждение за дублиран № документ",
      any("9999999901" in w for w in r.warnings))

# 11) без снимък -> старият избор на цяло копие
os.remove(sync.base_path())
add_client(local, "К2-локален")
add_client(shared, "К2-общ")
r = sync.sync_db()
check("11. без снимък -> conflict за цялото копие", r.status == "conflict" and not r.merge
      and os.path.isfile(r.shared_copy))
saved = sync.resolve(r, "local")
check("   пази тази: общата има К2-локален, няма К2-общ",
      has_client(shared, "К2-локален") and not has_client(shared, "К2-общ"))
check("   загубилата обща е в _sync_конфликти", has_client(saved, "К2-общ"))
check("   снимъкът е възстановен и после -> same",
      os.path.isfile(sync.base_path()) and sync.sync_db().status == "same")

# PDF
os.makedirs(os.path.join(host, "PDF"), exist_ok=True)
with open(os.path.join(settings.pdf_dir(), "тук.pdf"), "wb") as f:
    f.write(b"%PDF-1 local")
with open(os.path.join(host, "PDF", "там.pdf"), "wb") as f:
    f.write(b"%PDF-1 shared")
r = sync.sync_db()
sync.sync_pdfs(r)
check("12. PDF в двете посоки", r.pdf_in == 1 and r.pdf_out == 1
      and os.path.isfile(os.path.join(host, "PDF", "тук.pdf"))
      and os.path.isfile(os.path.join(settings.pdf_dir(), "там.pdf")))
r = sync.sync_db()
sync.sync_pdfs(r)
check("   втори път - нищо за копиране", r.pdf_in == 0 and r.pdf_out == 0)
time.sleep(2.5)
with open(os.path.join(host, "PDF", "тук.pdf"), "wb") as f:
    f.write(b"%PDF-1 newer")
r = sync.sync_db()
sync.sync_pdfs(r)
check("   по-новият в общата се взема", r.pdf_in == 1
      and open(os.path.join(settings.pdf_dir(), "тук.pdf"), "rb").read() == b"%PDF-1 newer")

settings.set_value("shared_dir", os.path.join(work, "няма такава"))
check("13. недостъпна папка -> unreachable", sync.sync_db().status == "unreachable")
settings.set_value("shared_dir", "")
check("14. без обща папка -> off", sync.sync_db().status == "off")
settings.set_value("shared_dir", host)
settings.set_value("db_path", shared)
check("15. работи направо с общата -> off", sync.sync_db().status == "off")
settings.set_value("db_path", "")

c = sqlite3.connect(SRC)
check("16. реалната база не е пипната",
      c.execute("SELECT COUNT(*) FROM clients WHERE name LIKE 'ТЕСТ%' OR name LIKE 'К_-%' OR name='К9'").fetchone()[0] == 0)
c.close()

shutil.rmtree(work, ignore_errors=True)
print("\nВСИЧКО МИНА" if not fails else f"\nПРОВАЛЕНИ: {len(fails)}")
sys.exit(1 if fails else 0)

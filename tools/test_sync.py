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

add_client(local, "К1-локален")
add_client(shared, "К1-общ")
r = sync.sync_db()
check("5. и двете -> conflict", r.status == "conflict" and os.path.isfile(r.shared_copy))
s_local, s_shared = sync.summary(local), sync.summary(r.shared_copy)
check("   summary чете поръчките", len(s_local["orders"]) > 0 and s_local["orders"] == s_shared["orders"])
saved = sync.resolve(r, "shared")
check("   пази общата: локалната има К1-общ, няма К1-локален",
      has_client(local, "К1-общ") and not has_client(local, "К1-локален"))
check("   загубилото копие е в _sync_конфликти", os.path.isfile(saved) and has_client(saved, "К1-локален"))
check("   временното копие е изтрито", not os.path.exists(r.shared_copy))
check("   след това -> same", sync.sync_db().status == "same")

add_client(local, "К2-локален")
add_client(shared, "К2-общ")
r = sync.sync_db()
saved = sync.resolve(r, "local")
check("6. пази тази: общата има К2-локален, няма К2-общ",
      has_client(shared, "К2-локален") and not has_client(shared, "К2-общ"))
check("   загубилата обща е в _sync_конфликти", has_client(saved, "К2-общ"))
check("   след това -> same", sync.sync_db().status == "same")

add_client(local, "К3")
add_client(shared, "К3x")
r = sync.sync_db()
sync.discard(r)
check("7. отказ: нищо не е променено и конфликтът остава",
      has_client(local, "К3") and not has_client(shared, "К3") and sync.sync_db().status == "conflict")
sync.resolve(sync.sync_db(), "shared")

# PDF
os.makedirs(os.path.join(host, "PDF"), exist_ok=True)
with open(os.path.join(settings.pdf_dir(), "тук.pdf"), "wb") as f:
    f.write(b"%PDF-1 local")
with open(os.path.join(host, "PDF", "там.pdf"), "wb") as f:
    f.write(b"%PDF-1 shared")
r = sync.sync_db()
sync.sync_pdfs(r)
check("8. PDF в двете посоки", r.pdf_in == 1 and r.pdf_out == 1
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
check("9. недостъпна папка -> unreachable", sync.sync_db().status == "unreachable")
settings.set_value("shared_dir", "")
check("10. без обща папка -> off", sync.sync_db().status == "off")
settings.set_value("shared_dir", host)
settings.set_value("db_path", shared)
check("11. работи направо с общата -> off", sync.sync_db().status == "off")
settings.set_value("db_path", "")

c = sqlite3.connect(SRC)
check("12. реалната база не е пипната (няма ТЕСТ клиенти)",
      c.execute("SELECT COUNT(*) FROM clients WHERE name LIKE 'ТЕСТ%' OR name LIKE 'К_-%'").fetchone()[0] == 0)
c.close()

shutil.rmtree(work, ignore_errors=True)
print("\nВСИЧКО МИНА" if not fails else f"\nПРОВАЛЕНИ: {len(fails)}")
sys.exit(1 if fails else 0)

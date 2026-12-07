"""Синхронизация с обща (мрежова) папка, както в AR Figuring.

На компютъра, на който е базата, полето „Обща папка (мрежа)“ е празно и
програмата работи направо с нея (напр. D:\\Astroreflect\\Orders\\orders.db).
На другия компютър в полето е споделената папка (напр.
\\\\DESKTOP-J3MK7AL\\Astroreflect\\Orders): програмата работи с локално копие и
при старт, при изход и от „Файл → Синхронизирай“ го сверява с общото:

- променено е само едното → копира се към другото;
- променени са и двете от последната синхронизация → конфликт: потребителят
  избира кое копие да остане, другото се пази в `_sync_конфликти`.

Сравнява се съдържанието (SHA1 на SQL dump-а), не датата на файла. Копира се
със SQLite backup, затова копието е цяло, дори ако другият компютър пише в
момента. PDF файловете се копират в двете посоки (липсващ или по-нов файл;
нищо не се трие)."""
import hashlib
import os
import shutil
import sqlite3
import tempfile
from dataclasses import dataclass, field
from datetime import datetime

from app import db, settings

SHARED_DB = "orders.db"
SHARED_PDF = "PDF"
CONFLICT_DIR = "_sync_конфликти"


def shared_dir() -> str:
    return (settings.get("shared_dir") or "").strip().strip('"')


def shared_db_path(folder: str | None = None) -> str:
    return os.path.join(folder if folder is not None else shared_dir(), SHARED_DB)


def content_hash(path: str) -> str:
    conn = sqlite3.connect(path)
    try:
        h = hashlib.sha1()
        for line in conn.iterdump():
            h.update(line.encode("utf-8"))
            h.update(b"\n")
        return h.hexdigest()
    finally:
        conn.close()


def copy_db(src: str, dst: str) -> None:
    """Цяло копие на SQLite база (backup API - безопасно и докато се пише)."""
    s = sqlite3.connect(src)
    try:
        d = sqlite3.connect(dst)
        try:
            s.backup(d)
        finally:
            d.close()
    finally:
        s.close()


def summary(path: str) -> dict:
    """Кратко описание на копие на базата за прозореца при конфликт."""
    conn = sqlite3.connect(path)
    try:
        def q(sql):
            try:
                return conn.execute(sql).fetchall()
            except sqlite3.Error:
                return []
        orders = {r[0] for r in q("SELECT order_number FROM orders")}
        docs = {f"{r[0]} {r[1]}" for r in q(
            "SELECT doc_type, number FROM invoices WHERE doc_type <> 'order_confirmation'")}
    finally:
        conn.close()
    return {"orders": orders, "docs": docs,
            "mtime": datetime.fromtimestamp(os.path.getmtime(path))}


@dataclass
class Result:
    status: str              # off / unreachable / same / pulled / pushed / created / conflict
    message: str = ""
    shared_copy: str = ""    # при конфликт: временно копие на общата база
    pdf_in: int = 0
    pdf_out: int = 0
    errors: list = field(default_factory=list)


def _snapshot_shared(path: str) -> str:
    fd, tmp = tempfile.mkstemp(prefix="orders_shared_", suffix=".db")
    os.close(fd)
    copy_db(path, tmp)
    return tmp


def sync_db() -> Result:
    folder = shared_dir()
    if not folder:
        return Result("off", "Не е зададена обща папка.")
    if not os.path.isdir(folder):
        return Result("unreachable", f"Общата папка не е достъпна:\n{folder}")
    local = db.db_path()
    shared = shared_db_path(folder)
    if os.path.abspath(local).lower() == os.path.abspath(shared).lower():
        return Result("off", "Програмата работи направо с общата база - няма какво да се синхронизира.")
    base = settings.get("sync_base_hash") or ""

    if not os.path.isfile(shared):
        copy_db(local, shared)
        settings.set_value("sync_base_hash", content_hash(local))
        return Result("created", f"Общата база е създадена от тази:\n{shared}")

    snap = _snapshot_shared(shared)
    try:
        h_shared = content_hash(snap)
        h_local = content_hash(local) if os.path.isfile(local) else ""
        if h_local == h_shared:
            settings.set_value("sync_base_hash", h_local)
            return Result("same", "Базата е една и съща.")
        if not h_local:
            copy_db(snap, local)
            settings.set_value("sync_base_hash", h_shared)
            return Result("pulled", "Базата е взета от общата папка.")
        if h_local == base:
            copy_db(snap, local)
            settings.set_value("sync_base_hash", h_shared)
            return Result("pulled", "Взети са промените от другия компютър.")
        if h_shared == base:
            copy_db(local, shared)
            settings.set_value("sync_base_hash", h_local)
            return Result("pushed", "Промените от този компютър са записани в общата папка.")
        keep = snap
        snap = ""
        return Result("conflict", "И двете копия са променени от последната синхронизация.",
                      shared_copy=keep)
    finally:
        if snap:
            try:
                os.remove(snap)
            except OSError:
                pass


def resolve(result: Result, keep: str) -> str:
    """keep = 'local' или 'shared'. Другото копие се пази в
    <обща папка>/_sync_конфликти. Връща пътя до запазеното копие."""
    folder = shared_dir()
    local = db.db_path()
    conflicts = os.path.join(folder, CONFLICT_DIR)
    os.makedirs(conflicts, exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    pc = os.environ.get("COMPUTERNAME", "pc")
    try:
        if keep == "local":
            saved = os.path.join(conflicts, f"orders_обща_{stamp}.db")
            shutil.copy2(result.shared_copy, saved)
            copy_db(local, shared_db_path(folder))
            settings.set_value("sync_base_hash", content_hash(local))
        else:
            saved = os.path.join(conflicts, f"orders_{pc}_{stamp}.db")
            copy_db(local, saved)
            copy_db(result.shared_copy, local)
            settings.set_value("sync_base_hash", content_hash(local))
    finally:
        try:
            os.remove(result.shared_copy)
        except OSError:
            pass
    return saved


def discard(result: Result) -> None:
    if result.shared_copy:
        try:
            os.remove(result.shared_copy)
        except OSError:
            pass


def sync_pdfs(result: Result) -> None:
    """Липсващите или по-новите PDF файлове - в двете посоки. Нищо не се трие."""
    folder = shared_dir()
    if not folder or result.status in ("off", "unreachable"):
        return
    local_dir = os.path.normcase(os.path.abspath(settings.pdf_dir()))
    shared_pdf = os.path.join(folder, SHARED_PDF)
    if os.path.normcase(os.path.abspath(shared_pdf)) == local_dir:
        return
    try:
        os.makedirs(shared_pdf, exist_ok=True)
    except OSError as e:
        result.errors.append(str(e))
        return
    result.pdf_out += _copy_newer(local_dir, shared_pdf, result.errors)
    result.pdf_in += _copy_newer(shared_pdf, local_dir, result.errors)


def _copy_newer(src: str, dst: str, errors: list) -> int:
    n = 0
    for root, _dirs, files in os.walk(src):
        rel = os.path.relpath(root, src)
        target_root = dst if rel == "." else os.path.join(dst, rel)
        for name in files:
            s = os.path.join(root, name)
            d = os.path.join(target_root, name)
            try:
                if os.path.exists(d) and os.path.getmtime(d) >= os.path.getmtime(s) - 2:
                    continue
                os.makedirs(target_root, exist_ok=True)
                shutil.copy2(s, d)
                n += 1
            except OSError as e:
                errors.append(f"{name}: {e}")
    return n

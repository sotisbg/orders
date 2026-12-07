"""Синхронизация от интерфейса: при старт, при изход и от менюто."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QMessageBox

from app import db, settings, sync


def _list(items, limit=12) -> str:
    items = sorted(items)
    if not items:
        return "—"
    text = ", ".join(items[:limit])
    return text + (f" … (+{len(items) - limit})" if len(items) > limit else "")


def _ask_conflict(parent, result: sync.Result) -> str:
    """Връща 'local', 'shared' или '' (отказ)."""
    mine = sync.summary(db.db_path())
    other = sync.summary(result.shared_copy)
    text = (
        "И тази база, и общата са променени от последната синхронизация.\n"
        "Едното копие ще остане, другото ще се запази в папката "
        f"„{sync.CONFLICT_DIR}“ в общата папка (нищо не се губи, но промените в него "
        "трябва да се въведат отново).\n\n"
        f"ТОЗИ КОМПЮТЪР: {len(mine['orders'])} поръчки, {len(mine['docs'])} документа, "
        f"променена {mine['mtime']:%d.%m.%Y %H:%M}\n"
        f"   само тук - поръчки: {_list(mine['orders'] - other['orders'])}\n"
        f"   само тук - документи: {_list(mine['docs'] - other['docs'])}\n\n"
        f"ОБЩАТА ПАПКА: {len(other['orders'])} поръчки, {len(other['docs'])} документа, "
        f"променена {other['mtime']:%d.%m.%Y %H:%M}\n"
        f"   само там - поръчки: {_list(other['orders'] - mine['orders'])}\n"
        f"   само там - документи: {_list(other['docs'] - mine['docs'])}\n\n"
        "(Промени в съществуващи записи - статус, плащания, цени - не се виждат "
        "в списъка.)\n\nКое копие да остане?")
    box = QMessageBox(QMessageBox.Warning, "Конфликт при синхронизация", text, parent=parent)
    shared_btn = box.addButton("Пази общата", QMessageBox.AcceptRole)
    local_btn = box.addButton("Пази тази", QMessageBox.ActionRole)
    box.addButton("Отказ", QMessageBox.RejectRole)
    box.setDefaultButton(shared_btn)
    box.exec()
    clicked = box.clickedButton()
    if clicked is shared_btn:
        return "shared"
    if clicked is local_btn:
        return "local"
    return ""


def run(parent=None, when: str = "manual") -> bool:
    """when = 'start' / 'exit' / 'manual'. Връща True, ако локалната база е
    сменена (таблиците трябва да се опреснят)."""
    if not sync.shared_dir():
        if when == "manual":
            QMessageBox.information(
                parent, "Синхронизация",
                "Не е зададена обща папка (Настройки → Общи → „Обща папка (мрежа)“).\n"
                "На компютъра, на който е базата, това е нормално.")
        return False
    QApplication.setOverrideCursor(Qt.WaitCursor)
    try:
        result = sync.sync_db()
    except Exception as e:  # мрежа, заключен файл, повредена база
        QApplication.restoreOverrideCursor()
        QMessageBox.warning(parent, "Синхронизация",
                            f"Синхронизацията не успя:\n{e}\n\nРаботи се с базата на този компютър.")
        return False
    QApplication.restoreOverrideCursor()

    changed = result.status == "pulled"
    if result.status == "conflict":
        keep = _ask_conflict(parent, result)
        if keep:
            try:
                saved = sync.resolve(result, keep)
            except Exception as e:
                QMessageBox.warning(parent, "Синхронизация", f"Не успях да реша конфликта:\n{e}")
                return False
            changed = keep == "shared"
            QMessageBox.information(parent, "Синхронизация",
                                    f"Другото копие е запазено в:\n{saved}")
        else:
            sync.discard(result)
            QMessageBox.information(
                parent, "Синхронизация",
                "Нищо не е променено. Работи се с базата на този компютър; "
                "конфликтът ще се появи пак при следващата синхронизация.")
            return False

    if result.status not in ("off", "unreachable"):
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            sync.sync_pdfs(result)
        finally:
            QApplication.restoreOverrideCursor()

    if changed:
        db.init_db()   # миграции, ако общата е от по-стара версия
    if when == "manual" or result.status == "unreachable" or result.errors:
        extra = ""
        if result.pdf_in or result.pdf_out:
            extra = f"\n\nPDF: взети {result.pdf_in}, записани в общата папка {result.pdf_out}."
        if result.errors:
            extra += "\n\nНеуспели файлове:\n" + "\n".join(result.errors[:10])
        if result.status == "unreachable":
            extra += ("\n\nРаботи се с базата на този компютър; промените ще се "
                      "синхронизират, когато общата папка е достъпна.")
        QMessageBox.information(parent, "Синхронизация", (result.message or "Готово.") + extra)
    return changed

"""Синхронизация от интерфейса: при старт, при изход и от менюто."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QApplication, QComboBox, QDialog, QDialogButtonBox,
                               QHeaderView, QLabel, QMessageBox, QTableWidget,
                               QTableWidgetItem, QVBoxLayout)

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


def _short(v) -> str:
    if v is None or v == "":
        return "(празно)"
    if isinstance(v, bytes) or (isinstance(v, str) and len(v) > 300):
        return f"(данни, {len(v)} знака)"
    t = str(v).replace("\n", " ⏎ ")
    return t if len(t) <= 80 else t[:77] + "..."


def _ask_merge(parent, result: sync.Result) -> dict | None:
    """Таблица с разликите; връща {ключ: 'local'|'shared'} или None (отказ)."""
    conflicts = result.merge.report.conflicts
    dlg = QDialog(parent)
    dlg.setWindowTitle("Синхронизация - разлики")
    lay = QVBoxLayout(dlg)
    lay.addWidget(QLabel(
        "Всички добавени записи от двата компютъра се събират, а промените в различни\n"
        "полета се сливат. Тези полета обаче са променени различно и на двата компютъра -\n"
        "изберете коя стойност да остане за всяко:"))
    tbl = QTableWidget(len(conflicts), 5)
    tbl.setHorizontalHeaderLabels(["Запис", "Поле", "На този компютър", "В общата папка", "Остава"])
    combos = []
    for i, c in enumerate(conflicts):
        field_name = c.column_label
        for j, v in enumerate([c.label, field_name, _short(c.local), _short(c.shared)]):
            it = QTableWidgetItem(v)
            it.setFlags(it.flags() & ~Qt.ItemIsEditable)
            if j >= 2:
                it.setToolTip(str(c.local if j == 2 else c.shared))
            tbl.setItem(i, j, it)
        cb = QComboBox()
        cb.addItem("от този компютър", "local")
        cb.addItem("от общата папка", "shared")
        cb.setCurrentIndex(0 if c.default == "local" else 1)
        tbl.setCellWidget(i, 4, cb)
        combos.append((c.key, cb))
    tbl.resizeColumnsToContents()
    tbl.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
    lay.addWidget(tbl)
    lay.addWidget(QLabel(f"Преди сливането двете копия се пазят в „{sync.MERGE_DIR}“ в общата папка."))
    bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    bb.button(QDialogButtonBox.Ok).setText("Слей")
    bb.button(QDialogButtonBox.Cancel).setText("Отказ")
    bb.accepted.connect(dlg.accept)
    bb.rejected.connect(dlg.reject)
    lay.addWidget(bb)
    from app.ui.widgets import size_to_screen
    size_to_screen(dlg, 0.7, 0.6)
    if dlg.exec() != QDialog.Accepted:
        return None
    return {k: cb.currentData() for k, cb in combos}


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

    if result.status == "conflict" and result.merge:
        choices = _ask_merge(parent, result)
        if choices is None:
            sync.discard(result)
            QMessageBox.information(
                parent, "Синхронизация",
                "Нищо не е променено. Работи се с базата на този компютър; "
                "разликите ще се появят пак при следващата синхронизация.")
            return False
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            result = sync.finish_merge(result, choices)
        except Exception as e:
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(parent, "Синхронизация", f"Сливането не успя:\n{e}\n\n"
                                "Нищо не е променено.")
            return False
        QApplication.restoreOverrideCursor()

    changed = result.status in ("pulled", "merged")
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
    if (when == "manual" or result.status in ("unreachable", "merged")
            or result.errors or result.warnings):
        extra = ""
        if result.pdf_in or result.pdf_out:
            extra = f"\n\nPDF: взети {result.pdf_in}, записани в общата папка {result.pdf_out}."
        if result.errors:
            extra += "\n\nНеуспели файлове:\n" + "\n".join(result.errors[:10])
        if result.status == "unreachable":
            extra += ("\n\nРаботи се с базата на този компютър; промените ще се "
                      "синхронизират, когато общата папка е достъпна.")
        if result.warnings:
            extra += "\n\nВНИМАНИЕ - проверете:\n" + "\n".join(result.warnings[:20])
            QMessageBox.warning(parent, "Синхронизация", (result.message or "Готово.") + extra)
        else:
            QMessageBox.information(parent, "Синхронизация", (result.message or "Готово.") + extra)
    return changed

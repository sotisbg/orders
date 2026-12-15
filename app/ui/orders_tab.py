import re
from collections import Counter
from datetime import date

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QMenu, QMessageBox, QPushButton,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget, QWidgetAction,
)

from app import models
from app.ui.widgets import set_cell_tooltips
from app.statuses import STATUS_COLORS, STATUS_LABELS, STATUS_ORDER
from app.ui.order_dialog import OrderDialog

COLS = ["№", "Клиент", "Държава", "Диаметри", "Статуси на огледалата",
        "Дата на\nзаявка", "Краен\nсрок", "Плащане", "Бележки", "Състояние"]
STATE_COL = 9

# Състояние на цялата поръчка според огледалата в нея (отказаните не се броят).
READY_STATUSES = {"ready_waiting_ship", "shipped_done"}
STATE_HINTS = {
    "Изпълнена": "Всички огледала са изпратени до клиента.",
    "Готова за изпращане": "Всички огледала са алуминизирани и чакат изпращане "
                           "(или част от тях вече са изпратени).",
    "В процес": "Поне едно огледало е в изработка.",
    "Чака заготовка": "Нито едно огледало не е започнато - няма налична заготовка.",
    "Отказана": "Всички огледала в поръчката са отказани.",
    "Без огледала": "В поръчката няма въведени огледала.",
    "Просрочена": "Крайният срок е минал, а поръчката не е изпълнена.",
    "Наближава срок": "До крайния срок остават 14 дни или по-малко.",
}


def _order_state(mirrors):
    active = [m["status"] for m in mirrors if m["status"] != "cancelled"]
    if not mirrors:
        return "Без огледала"
    if not active:
        return "Отказана"
    if all(s == "shipped_done" for s in active):
        return "Изпълнена"
    if all(s in READY_STATUSES for s in active):
        return "Готова за изпращане"
    if all(s == "no_blank" for s in active):
        return "Чака заготовка"
    return "В процес"


MAIN_STATUSES = [s for s in STATUS_ORDER if s != "cancelled"]


def _make_chip(status, n, numbers=()):
    chip = QLabel(str(n))
    tip = STATUS_LABELS[status]
    if numbers:
        tip += "<br>" + "<br>".join(f"<b>№{num}</b>" for num in numbers)
    chip.setToolTip(tip)
    chip.setAlignment(Qt.AlignCenter)
    chip.setStyleSheet(
        f"background: {STATUS_COLORS[status]}; color: #000; padding: 1px 6px;"
        "border-radius: 8px; font-size: 11px; font-weight: bold;"
    )
    return chip


def _status_chips_widget(mirrors, background=None):
    """Осем фиксирани 'колонки' - по една за всеки статус от основния поток
    (без 'Отказана'), всяка на постоянна позиция, за да се подредят чиповете
    еднакво във всички редове - вместо да се сбутват в началото. Показва се
    чип с бройката само ако има поне едно огледало в този статус."""
    counts = Counter(m["status"] for m in mirrors)
    numbers = {}
    for m in mirrors:
        if m["blank_number"]:
            numbers.setdefault(m["status"], []).append(m["blank_number"])
    container = QWidget()
    if background is not None:
        container.setStyleSheet(f"background: {background.name()};")
    row = QHBoxLayout(container)
    row.setContentsMargins(4, 2, 4, 2)
    row.setSpacing(3)
    for status in MAIN_STATUSES:
        slot = QWidget()
        slot.setFixedWidth(26)
        slot_layout = QHBoxLayout(slot)
        slot_layout.setContentsMargins(0, 0, 0, 0)
        n = counts.get(status, 0)
        if n:
            slot_layout.addWidget(_make_chip(status, n, numbers.get(status, ())))
        row.addWidget(slot)
    cancelled_n = counts.get("cancelled", 0)
    if cancelled_n:
        row.addWidget(_make_chip("cancelled", cancelled_n, numbers.get("cancelled", ())))
    row.addStretch()
    return container

def _order_matches(query: str, od, mirrors) -> bool:
    """Търсене в поръчката и огледалата ѝ. № на огледалото се сравнява и без
    префикса AR и интервалите („ar 2624“ намира 2624)."""
    blank_query = models.blank_key(query)
    if blank_query and any(blank_query in models.blank_key(m["blank_number"])
                           for m in mirrors if m["blank_number"]):
        return True
    fields = [od["order_number"], od["client_name"], od["client_country"],
              od["invoice_number"], od["notes"]]
    for m in mirrors:
        fields += [m["spec_text"], m["notes"], m["material"], m["coating_type"]]
        if m["diameter_mm"]:
            fields.append(f"{m['diameter_mm']:g}")
    return any(query in str(f).lower() for f in fields if f)


def _order_number_key(order_number: str):
    """Естествено подреждане: '110-2' застава до '110', не след цифрата 1."""
    m = re.match(r"^-?\d+", order_number or "")
    if m:
        return (1, int(m.group()), order_number)
    return (0, 0, order_number)


OVERDUE_COLOR = QColor("#ffe1e4")
DUE_SOON_COLOR = QColor("#fff8e1")
DONE_COLOR = QColor("#def0df")

STATE_COLORS = {
    "Изпълнена": DONE_COLOR,
    "Готова за изпращане": QColor(STATUS_COLORS["ready_waiting_ship"]),
    "В процес": QColor(STATUS_COLORS["ground"]),
    "Чака заготовка": QColor(STATUS_COLORS["no_blank"]),
    "Отказана": QColor(STATUS_COLORS["cancelled"]),
    "Просрочена": OVERDUE_COLOR,
    "Наближава срок": DUE_SOON_COLOR,
}


class OrdersTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)

        toolbar = QHBoxLayout()
        new_btn = QPushButton("+ Нова поръчка")
        new_btn.clicked.connect(self.new_order)
        edit_btn = QPushButton("Редактирай")
        edit_btn.clicked.connect(self.edit_selected)
        del_btn = QPushButton("Изтрий")
        del_btn.clicked.connect(self.delete_selected)
        proforma_btn = QPushButton("Проформа…")
        proforma_btn.setToolTip("Проформа фактура за избраната поръчка")
        proforma_btn.clicked.connect(lambda: self.issue_document("proforma"))
        invoice_btn = QPushButton("Фактура…")
        invoice_btn.setToolTip("Фактура за избраната поръчка")
        invoice_btn.clicked.connect(lambda: self.issue_document("invoice"))
        confirm_btn = QPushButton("Потвърждение…")
        confirm_btn.setToolTip("Потвърждение на поръчката (Order confirmation) в PDF за избраната поръчка")
        confirm_btn.clicked.connect(self.order_confirmation)
        origin_btn = QPushButton("Декларация за произход…")
        origin_btn.setToolTip("Декларация за преференциален произход за избраната поръчка - към "
                              "фактурата/проформата ѝ, а ако няма - от огледалата и цените")
        origin_btn.clicked.connect(self.origin_declaration)
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Търсене: № огледало, № поръчка, клиент…")
        self.search_edit.setToolTip(
            "Търси в: № на огледалото (2624 или AR2624), № на поръчката, клиент, държава,\n"
            "диаметър, спецификация и бележки на огледалата, № на фактура и бележки на поръчката.")
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.setMinimumWidth(260)
        self.search_edit.textChanged.connect(self.refresh)
        toolbar.addWidget(new_btn)
        toolbar.addWidget(edit_btn)
        toolbar.addWidget(del_btn)
        toolbar.addWidget(proforma_btn)
        toolbar.addWidget(invoice_btn)
        toolbar.addWidget(confirm_btn)
        toolbar.addWidget(origin_btn)
        toolbar.addStretch()
        toolbar.addWidget(self.search_edit)
        layout.addLayout(toolbar)

        self.table = QTableWidget(0, len(COLS))
        self.table.setHorizontalHeaderLabels(COLS)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.horizontalHeader().setDefaultAlignment(Qt.AlignCenter)
        self.table.horizontalHeader().setMinimumHeight(42)
        self.table.horizontalHeader().setSectionResizeMode(8, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionsClickable(True)
        self.table.horizontalHeader().sectionClicked.connect(self._show_header_filter)
        self.table.doubleClicked.connect(self.edit_selected)
        layout.addWidget(self.table)

        self.column_filters = {}
        self.refresh()

    def _build_rows(self):
        query = self.search_edit.text().strip().lower()
        orders = models.list_orders()
        today = date.today()

        rows = []
        for o in orders:
            od = o["order"]
            mirrors = o["mirrors"]
            if query and not _order_matches(query, od, mirrors):
                continue
            diam_counts = Counter(m["diameter_mm"] for m in mirrors if m["diameter_mm"])
            diameters = ", ".join(
                f"{n}×{d:g}мм" if n > 1 else f"{d:g}мм"
                for d, n in sorted(diam_counts.items())
            )
            if od["order_type"] == "refigure":
                diameters = f"{diameters} рефиг." if diameters else "рефиг."
            done = sum(1 for m in mirrors if m["status"] == "shipped_done")
            cancelled = sum(1 for m in mirrors if m["status"] == "cancelled")
            active = len(mirrors) - cancelled
            completed = active > 0 and done == active

            # Крайният срок е само дата; просрочието се показва в "Състояние",
            # което е и единствената оцветена клетка в реда.
            deadline_text = od["deadline_date"] or ""
            state = _order_state(mirrors)
            deadline = od["deadline_date"]
            if not completed and deadline and state not in ("Отказана", "Без огледала"):
                try:
                    y, m_, d_ = (int(p) for p in deadline.split("-"))
                    dl = date(y, m_, d_)
                    if dl < today:
                        state = "Просрочена"
                    elif (dl - today).days <= 14:
                        state = "Наближава срок"
                except ValueError:
                    pass
            payment_text = od["payment_status"] or ""
            if "неплатено" in payment_text.lower():
                payment_text = f"⚠ {payment_text}"

            rows.append({
                "order": od, "mirrors": mirrors, "diameters": diameters,
                "deadline_text": deadline_text, "payment_text": payment_text,
                "state": state,
            })
        rows.sort(key=lambda r: _order_number_key(r["order"]["order_number"]), reverse=True)
        return rows

    def _column_value(self, col, row):
        od = row["order"]
        if col == 0:
            return od["order_number"]
        if col == 1:
            return od["client_name"]
        if col == 2:
            return od["client_country"] or ""
        if col == 3:
            return row["diameters"]
        if col == 5:
            return od["order_date"] or ""
        if col == 6:
            return row["deadline_text"]
        if col == 7:
            return row["payment_text"]
        if col == 8:
            return (od["notes"] or "").replace("\n", " | ")
        if col == STATE_COL:
            return row["state"]
        return None

    def _passes_filters(self, row, except_col=None):
        for col, allowed in self.column_filters.items():
            if col == except_col:
                continue
            if col == 4:
                statuses = {m["status"] for m in row["mirrors"]}
                if not statuses & allowed:
                    return False
            else:
                if self._column_value(col, row) not in allowed:
                    return False
        return True

    def _update_header_labels(self):
        for i, label in enumerate(COLS):
            text = f"{label} 🔽" if i in self.column_filters else label
            item = self.table.horizontalHeaderItem(i)
            if item:
                item.setText(text)

    def _show_header_filter(self, col):
        current = self.column_filters.get(col)
        if col == 4:
            options = [(s, STATUS_LABELS[s]) for s in STATUS_ORDER]
        else:
            rows = [r for r in self._build_rows() if self._passes_filters(r, except_col=col)]
            values = sorted({self._column_value(col, r) for r in rows})
            options = [(v, v if v else "(празно)") for v in values]
        if not options:
            return
        all_keys = {key for key, _ in options}
        checked = current if current is not None else all_keys

        menu = QMenu(self)
        list_widget = QListWidget()
        list_widget.setMinimumWidth(220)
        for key, label in options:
            item = QListWidgetItem(label)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked if key in checked else Qt.Unchecked)
            item.setData(Qt.UserRole, key)
            list_widget.addItem(item)

        container = QWidget()
        vbox = QVBoxLayout(container)
        vbox.addWidget(list_widget)
        btn_row = QHBoxLayout()
        select_all_btn = QPushButton("Избери всички")
        clear_btn = QPushButton("Изчисти")
        apply_btn = QPushButton("Приложи")
        btn_row.addWidget(select_all_btn)
        btn_row.addWidget(clear_btn)
        btn_row.addStretch()
        btn_row.addWidget(apply_btn)
        vbox.addLayout(btn_row)
        action = QWidgetAction(menu)
        action.setDefaultWidget(container)
        menu.addAction(action)

        def select_all():
            for i in range(list_widget.count()):
                list_widget.item(i).setCheckState(Qt.Checked)

        def clear_all():
            for i in range(list_widget.count()):
                list_widget.item(i).setCheckState(Qt.Unchecked)

        def apply():
            chosen = {
                list_widget.item(i).data(Qt.UserRole)
                for i in range(list_widget.count())
                if list_widget.item(i).checkState() == Qt.Checked
            }
            if chosen == all_keys:
                self.column_filters.pop(col, None)
            else:
                self.column_filters[col] = chosen
            menu.close()
            self._update_header_labels()
            self.refresh()

        select_all_btn.clicked.connect(select_all)
        clear_btn.clicked.connect(clear_all)
        apply_btn.clicked.connect(apply)

        header = self.table.horizontalHeader()
        x = header.sectionViewportPosition(col)
        pos = header.viewport().mapToGlobal(QPoint(x, header.height()))
        menu.exec(pos)

    def refresh(self):
        rows = [r for r in self._build_rows() if self._passes_filters(r)]

        # setRowCount(0) изтрива и старите чипове (cell widgets) - иначе след
        # филтриране остават "призрачни" чипове от предишните редове.
        self.table.setRowCount(0)
        self.table.setRowCount(len(rows))
        for r, row in enumerate(rows):
            od = row["order"]
            mirrors = row["mirrors"]

            values = [
                od["order_number"], od["client_name"], od["client_country"] or "",
                row["diameters"], "", od["order_date"] or "", row["deadline_text"],
                row["payment_text"], (od["notes"] or "").replace("\n", " | "),
                row["state"],
            ]
            for c, val in enumerate(values):
                item = QTableWidgetItem(val)
                item.setData(Qt.UserRole, od["id"])
                self.table.setItem(r, c, item)

            state_item = self.table.item(r, STATE_COL)
            state_item.setTextAlignment(Qt.AlignCenter)
            state_item.setToolTip(STATE_HINTS.get(row["state"], ""))
            if row["state"] in STATE_COLORS:
                state_item.setBackground(STATE_COLORS[row["state"]])
            self.table.setCellWidget(r, 4, _status_chips_widget(mirrors))
        set_cell_tooltips(self.table)
        self.table.resizeColumnsToContents()

    def _selected_order_id(self):
        row = self.table.currentRow()
        if row < 0:
            return None
        return self.table.item(row, 0).data(Qt.UserRole)

    def new_order(self):
        dlg = OrderDialog(self)
        if dlg.exec():
            self.refresh()

    def edit_selected(self):
        order_id = self._selected_order_id()
        if order_id is None:
            return
        dlg = OrderDialog(self, order_id)
        if dlg.exec():
            self.refresh()

    def issue_document(self, doc_type):
        order_id = self._selected_order_id()
        if order_id is None:
            return
        from app.ui.invoice_dialog import InvoiceDialog
        if InvoiceDialog(self, doc_type=doc_type, order_id=order_id).exec():
            self.refresh()

    def order_confirmation(self):
        order_id = self._selected_order_id()
        if order_id is None:
            QMessageBox.information(self, "Потвърждение", "Изберете поръчка от списъка.")
            return
        from app import pdf
        from app.ui.confirmation_dialog import ConfirmationDialog
        dlg = ConfirmationDialog(self, order_id)
        try:
            if dlg.exec():
                pdf.open_file(dlg.pdf_path)
        except OSError as e:
            QMessageBox.warning(self, "Потвърждение", f"PDF не можа да се запише: {e}")

    def origin_declaration(self):
        order_id = self._selected_order_id()
        if order_id is None:
            QMessageBox.information(self, "Декларация за произход", "Изберете поръчка от списъка.")
            return
        from app.ui import origin_dialog
        origin_dialog.run(self, order_id=order_id)

    def delete_selected(self):
        order_id = self._selected_order_id()
        if order_id is None:
            return
        row = self.table.currentRow()
        order_number = self.table.item(row, 0).text()
        if QMessageBox.question(
            self, "Изтриване", f"Да изтрия ли поръчка № {order_number} заедно с всички огледала в нея?"
        ) == QMessageBox.Yes:
            models.delete_order(order_id)
            self.refresh()

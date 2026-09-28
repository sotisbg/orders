import re
from collections import Counter
from datetime import date

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
    QMessageBox, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout,
    QWidget,
)

from app import models
from app.statuses import STATUS_COLORS, STATUS_LABELS, STATUS_ORDER
from app.ui.order_dialog import OrderDialog

COLS = ["№", "Клиент", "Държава", "Диаметри", "Статуси на огледалата",
        "Дата на\nзаявка", "Краен\nсрок", "Плащане", "Бележки"]


MAIN_STATUSES = [s for s in STATUS_ORDER if s != "cancelled"]


def _make_chip(status, n):
    chip = QLabel(str(n))
    chip.setToolTip(STATUS_LABELS[status])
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
            slot_layout.addWidget(_make_chip(status, n))
        row.addWidget(slot)
    cancelled_n = counts.get("cancelled", 0)
    if cancelled_n:
        row.addWidget(_make_chip("cancelled", cancelled_n))
    row.addStretch()
    return container

def _order_number_key(order_number: str):
    """Естествено подреждане: '110-2' застава до '110', не след цифрата 1."""
    m = re.match(r"^-?\d+", order_number or "")
    if m:
        return (1, int(m.group()), order_number)
    return (0, 0, order_number)


OVERDUE_COLOR = QColor("#ffcdd2")
DUE_SOON_COLOR = QColor("#fff3cd")
UNPAID_COLOR = QColor("#ffe0b2")
DONE_COLOR = QColor("#c8e6c9")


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
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Търсене по клиент…")
        self.search_edit.textChanged.connect(self.refresh)
        toolbar.addWidget(new_btn)
        toolbar.addWidget(edit_btn)
        toolbar.addWidget(del_btn)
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
        self.table.doubleClicked.connect(self.edit_selected)
        layout.addWidget(self.table)

        self.refresh()

    def refresh(self):
        query = self.search_edit.text().strip().lower()
        orders = models.list_orders()
        today = date.today()

        rows = []
        for o in orders:
            od = o["order"]
            if query and query not in (od["client_name"] or "").lower():
                continue
            rows.append(o)
        rows.sort(key=lambda o: _order_number_key(o["order"]["order_number"]), reverse=True)

        self.table.setRowCount(len(rows))
        for r, o in enumerate(rows):
            od = o["order"]
            mirrors = o["mirrors"]
            diam_counts = Counter(m["diameter_mm"] for m in mirrors if m["diameter_mm"])
            diameters = ", ".join(
                f"{n}×{d:g}мм" if n > 1 else f"{d:g}мм"
                for d, n in sorted(diam_counts.items())
            )
            done = sum(1 for m in mirrors if m["status"] == "shipped_done")
            cancelled = sum(1 for m in mirrors if m["status"] == "cancelled")
            active = len(mirrors) - cancelled
            completed = active > 0 and done == active

            row_color = None
            deadline_text = "Изпълнено" if completed else (od["deadline_date"] or "")
            deadline = od["deadline_date"]
            if not completed and deadline:
                try:
                    y, m_, d_ = (int(p) for p in deadline.split("-"))
                    dl = date(y, m_, d_)
                    if dl < today:
                        row_color = OVERDUE_COLOR
                        deadline_text = f"⚠ {deadline_text} (просрочено)"
                    elif (dl - today).days <= 14:
                        row_color = DUE_SOON_COLOR
                        deadline_text = f"{deadline_text} (наближава)"
                except ValueError:
                    pass
            payment_text = od["payment_status"] or ""
            if row_color is None and "неплатено" in payment_text.lower():
                row_color = UNPAID_COLOR
                payment_text = f"⚠ {payment_text}"
            if row_color is None and completed:
                row_color = DONE_COLOR

            values = [
                od["order_number"], od["client_name"], od["client_country"] or "",
                diameters, "", od["order_date"] or "", deadline_text,
                payment_text, (od["notes"] or "").replace("\n", " | "),
            ]
            for c, val in enumerate(values):
                item = QTableWidgetItem(val)
                item.setData(Qt.UserRole, od["id"])
                self.table.setItem(r, c, item)

            if row_color is DONE_COLOR:
                self.table.item(r, 6).setBackground(row_color)
            elif row_color:
                for c in range(len(COLS)):
                    if c != 4:
                        self.table.item(r, c).setBackground(row_color)
            chip_bg = None if row_color is DONE_COLOR else row_color
            self.table.setCellWidget(r, 4, _status_chips_widget(mirrors, chip_bg))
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

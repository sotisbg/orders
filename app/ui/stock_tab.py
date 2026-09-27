from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView, QHBoxLayout, QHeaderView, QInputDialog, QMessageBox,
    QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from app import models

COLS = ["Диаметър (мм)", "Резервни на склад", "Поръчани от доставчик",
        "Чакащи огледала без заготовка", "Предложение за поръчка"]

NEED_COLOR = QColor("#ffcdd2")


class StockTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)

        toolbar = QHBoxLayout()
        add_btn = QPushButton("+ Нов диаметър")
        add_btn.clicked.connect(self.add_diameter)
        del_btn = QPushButton("Изтрий ред")
        del_btn.clicked.connect(self.delete_selected)
        toolbar.addWidget(add_btn)
        toolbar.addWidget(del_btn)
        toolbar.addStretch()
        layout.addLayout(toolbar)

        self.table = QTableWidget(0, len(COLS))
        self.table.setHorizontalHeaderLabels(COLS)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.itemChanged.connect(self._on_item_changed)
        layout.addWidget(self.table)

        self._loading = False
        self.refresh()

    def refresh(self):
        self._loading = True
        stock = models.list_stock()
        demand = models.pending_demand_by_diameter()

        self.table.setRowCount(len(stock))
        for r, s in enumerate(stock):
            diam = s["diameter_mm"]
            need = demand.get(diam, 0)
            suggestion = max(need - (s["spare_count"] + s["ordered_count"]), 0)

            diam_item = QTableWidgetItem(f"{diam:g}")
            diam_item.setFlags(diam_item.flags() & ~Qt.ItemIsEditable)
            diam_item.setData(Qt.UserRole, diam)
            self.table.setItem(r, 0, diam_item)

            spare_item = QTableWidgetItem(str(s["spare_count"]))
            self.table.setItem(r, 1, spare_item)
            ordered_item = QTableWidgetItem(str(s["ordered_count"]))
            self.table.setItem(r, 2, ordered_item)

            need_item = QTableWidgetItem(str(need))
            need_item.setFlags(need_item.flags() & ~Qt.ItemIsEditable)
            self.table.setItem(r, 3, need_item)

            sug_item = QTableWidgetItem(str(suggestion) if suggestion else "-")
            sug_item.setFlags(sug_item.flags() & ~Qt.ItemIsEditable)
            if suggestion:
                sug_item.setBackground(NEED_COLOR)
            self.table.setItem(r, 4, sug_item)
        self._loading = False

    def _on_item_changed(self, item):
        if self._loading or item.column() not in (1, 2):
            return
        row = item.row()
        diam = self.table.item(row, 0).data(Qt.UserRole)
        try:
            spare = int(self.table.item(row, 1).text())
            ordered = int(self.table.item(row, 2).text())
        except ValueError:
            self.refresh()
            return
        models.upsert_stock(diam, spare, ordered)
        self.refresh()

    def add_diameter(self):
        value, ok = QInputDialog.getDouble(self, "Нов диаметър", "Диаметър (мм):", 0, 0, 2000, 0)
        if ok and value > 0:
            models.upsert_stock(value, 0, 0)
            self.refresh()

    def delete_selected(self):
        row = self.table.currentRow()
        if row < 0:
            return
        diam = self.table.item(row, 0).data(Qt.UserRole)
        if QMessageBox.question(self, "Изтриване", f"Да изтрия ли диаметър {diam:g} мм от склада?") == QMessageBox.Yes:
            models.delete_stock(diam)
            self.refresh()

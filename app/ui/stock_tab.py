from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout,
    QHeaderView, QInputDialog, QMessageBox, QPushButton, QSpinBox,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from app import models

COLS = ["Диаметър (мм)", "Резервни на склад", "Поръчани от доставчик",
        "Чакащи огледала без заготовка", "Предложение за поръчка"]

NEED_COLOR = QColor("#ffcdd2")


class EditStockDialog(QDialog):
    def __init__(self, parent, diameter_mm, spare_count, ordered_count):
        super().__init__(parent)
        self.diameter_mm = diameter_mm
        self.setWindowTitle(f"Склад - {diameter_mm:g} мм")
        layout = QFormLayout(self)

        self.spare = QSpinBox()
        self.spare.setRange(0, 99999)
        self.spare.setValue(spare_count)
        self.ordered = QSpinBox()
        self.ordered.setRange(0, 99999)
        self.ordered.setValue(ordered_count)

        layout.addRow("Резервни на склад:", self.spare)
        layout.addRow("Поръчани от доставчик:", self.ordered)

        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    def save(self):
        models.upsert_stock(self.diameter_mm, self.spare.value(), self.ordered.value())


class StockTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)

        toolbar = QHBoxLayout()
        add_btn = QPushButton("+ Нов диаметър")
        add_btn.clicked.connect(self.add_diameter)
        edit_btn = QPushButton("Редактирай")
        edit_btn.clicked.connect(self.edit_selected)
        del_btn = QPushButton("Изтрий ред")
        del_btn.clicked.connect(self.delete_selected)
        toolbar.addWidget(add_btn)
        toolbar.addWidget(edit_btn)
        toolbar.addWidget(del_btn)
        toolbar.addStretch()
        layout.addLayout(toolbar)

        self.table = QTableWidget(0, len(COLS))
        self.table.setHorizontalHeaderLabels(COLS)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.doubleClicked.connect(self.edit_selected)
        layout.addWidget(self.table)

        self.refresh()

    def refresh(self):
        stock = models.list_stock()
        demand = models.pending_demand_by_diameter()

        self.table.setRowCount(len(stock))
        for r, s in enumerate(stock):
            diam = s["diameter_mm"]
            need = demand.get(diam, 0)
            suggestion = max(need - (s["spare_count"] + s["ordered_count"]), 0)

            values = [
                f"{diam:g}", str(s["spare_count"]), str(s["ordered_count"]),
                str(need), str(suggestion) if suggestion else "-",
            ]
            for c, val in enumerate(values):
                item = QTableWidgetItem(val)
                item.setData(Qt.UserRole, diam)
                if c == 4 and suggestion:
                    item.setBackground(NEED_COLOR)
                self.table.setItem(r, c, item)

    def edit_selected(self):
        row = self.table.currentRow()
        if row < 0:
            return
        diam = self.table.item(row, 0).data(Qt.UserRole)
        spare = int(self.table.item(row, 1).text())
        ordered = int(self.table.item(row, 2).text())
        dlg = EditStockDialog(self, diam, spare, ordered)
        if dlg.exec():
            dlg.save()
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

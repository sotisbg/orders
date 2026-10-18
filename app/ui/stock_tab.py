from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox,
    QFormLayout, QHBoxLayout, QHeaderView, QLineEdit, QMessageBox, QPushButton,
    QSpinBox, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from app import models
from app.ui.widgets import set_cell_tooltips

COLS = ["Диаметър\n(мм)", "Дебелина\n(мм)", "Резервни\nна склад",
        "Поръчани от\nдоставчик", "Доставчик", "Бележки",
        "Чакащи огледала\nбез заготовка", "Предложение\nза поръчка"]

NEED_COLOR = QColor("#ffcdd2")


class EditStockDialog(QDialog):
    def __init__(self, parent, stock=None):
        super().__init__(parent)
        self.stock_id = stock["id"] if stock else None
        self.setWindowTitle("Склад" if stock is None else f"Склад - {stock['diameter_mm']:g} мм")
        self.setMinimumWidth(420)
        layout = QFormLayout(self)

        self.diameter = QDoubleSpinBox()
        self.diameter.setRange(0, 2000)
        self.diameter.setDecimals(0)
        self.diameter.setSuffix(" мм")
        self.thickness = QDoubleSpinBox()
        self.thickness.setRange(0, 200)
        self.thickness.setDecimals(1)
        self.thickness.setSuffix(" мм")
        self.spare = QSpinBox()
        self.spare.setRange(0, 99999)
        self.ordered = QSpinBox()
        self.ordered.setRange(0, 99999)
        self.supplier = QComboBox()
        self.supplier.addItem("", None)
        self._suppliers_by_id = {}
        for s in models.list_suppliers():
            self.supplier.addItem(s["name"], s["id"])
        self.notes = QLineEdit()
        for field in (self.diameter, self.thickness, self.spare, self.ordered,
                      self.supplier, self.notes):
            field.setMinimumWidth(260)

        if stock is not None:
            self.diameter.setValue(stock["diameter_mm"] or 0)
            self.thickness.setValue(stock["thickness_mm"] or 0)
            self.spare.setValue(stock["spare_count"])
            self.ordered.setValue(stock["ordered_count"])
            if stock["supplier_id"]:
                idx = self.supplier.findData(stock["supplier_id"])
                self.supplier.setCurrentIndex(max(idx, 0))
            self.notes.setText(stock["notes"] or "")

        layout.addRow("Диаметър:", self.diameter)
        layout.addRow("Дебелина:", self.thickness)
        layout.addRow("Резервни на склад:", self.spare)
        layout.addRow("Поръчани от доставчик:", self.ordered)
        layout.addRow("Доставчик:", self.supplier)
        layout.addRow("Бележки:", self.notes)

        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    def save(self):
        supplier_id = self.supplier.currentData()
        notes = self.notes.text().strip()
        if self.stock_id is None:
            models.create_stock(
                self.diameter.value(), self.thickness.value(), self.spare.value(),
                self.ordered.value(), supplier_id, notes,
            )
        else:
            models.update_stock(
                self.stock_id, self.diameter.value(), self.thickness.value(),
                self.spare.value(), self.ordered.value(), supplier_id, notes,
            )


class StockTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)

        toolbar = QHBoxLayout()
        add_btn = QPushButton("+ Нов запис")
        add_btn.clicked.connect(self.add_stock)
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
        self.table.horizontalHeader().setDefaultAlignment(Qt.AlignCenter)
        self.table.horizontalHeader().setMinimumHeight(42)
        self.table.horizontalHeader().setSectionResizeMode(5, QHeaderView.Stretch)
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
                f"{diam:g}",
                f"{s['thickness_mm']:g}" if s["thickness_mm"] else "-",
                str(s["spare_count"]), str(s["ordered_count"]),
                s["supplier_name"] or "", s["notes"] or "",
                str(need), str(suggestion) if suggestion else "-",
            ]
            for c, val in enumerate(values):
                item = QTableWidgetItem(val)
                item.setData(Qt.UserRole, s["id"])
                if c == 7 and suggestion:
                    item.setBackground(NEED_COLOR)
                self.table.setItem(r, c, item)
        set_cell_tooltips(self.table)
        self.table.resizeColumnsToContents()

    def _selected_stock(self):
        row = self.table.currentRow()
        if row < 0:
            return None
        stock_id = self.table.item(row, 0).data(Qt.UserRole)
        for s in models.list_stock():
            if s["id"] == stock_id:
                return s
        return None

    def edit_selected(self):
        stock = self._selected_stock()
        if stock is None:
            return
        dlg = EditStockDialog(self, stock)
        if dlg.exec():
            dlg.save()
            self.refresh()

    def add_stock(self):
        dlg = EditStockDialog(self, None)
        if dlg.exec():
            dlg.save()
            self.refresh()

    def delete_selected(self):
        stock = self._selected_stock()
        if stock is None:
            return
        if QMessageBox.question(
            self, "Изтриване", f"Да изтрия ли {stock['diameter_mm']:g} мм от склада?"
        ) == QMessageBox.Yes:
            models.delete_stock(stock["id"])
            self.refresh()

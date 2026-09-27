from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QHBoxLayout, QHeaderView, QInputDialog, QMessageBox,
    QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from app import models

COLS = ["Доставчик", "Контакт", "Бележки"]


class SuppliersTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)

        toolbar = QHBoxLayout()
        add_btn = QPushButton("+ Нов доставчик")
        add_btn.clicked.connect(self.add_supplier)
        del_btn = QPushButton("Изтрий избрания")
        del_btn.clicked.connect(self.delete_selected)
        toolbar.addWidget(add_btn)
        toolbar.addWidget(del_btn)
        toolbar.addStretch()
        layout.addLayout(toolbar)

        self.table = QTableWidget(0, len(COLS))
        self.table.setHorizontalHeaderLabels(COLS)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.table.itemChanged.connect(self._on_item_changed)
        layout.addWidget(self.table)

        self._loading = False
        self.refresh()

    def refresh(self):
        self._loading = True
        rows = models.list_suppliers()
        self.table.setRowCount(len(rows))
        for r, s in enumerate(rows):
            values = [s["name"], s["contact"] or "", s["notes"] or ""]
            for col, val in enumerate(values):
                item = QTableWidgetItem(val)
                item.setData(Qt.UserRole, s["id"])
                self.table.setItem(r, col, item)
        self._loading = False

    def _on_item_changed(self, item):
        if self._loading:
            return
        row = item.row()
        supplier_id = self.table.item(row, 0).data(Qt.UserRole)
        name = self.table.item(row, 0).text().strip()
        contact = self.table.item(row, 1).text().strip()
        notes = self.table.item(row, 2).text().strip()
        if not name:
            self.refresh()
            return
        models.update_supplier(supplier_id, name, contact, notes)

    def add_supplier(self):
        name, ok = QInputDialog.getText(self, "Нов доставчик", "Име:")
        if ok and name.strip():
            models.create_supplier(name.strip())
            self.refresh()

    def delete_selected(self):
        row = self.table.currentRow()
        if row < 0:
            return
        supplier_id = self.table.item(row, 0).data(Qt.UserRole)
        if QMessageBox.question(self, "Изтриване", "Да изтрия ли този доставчик?") == QMessageBox.Yes:
            models.delete_supplier(supplier_id)
            self.refresh()

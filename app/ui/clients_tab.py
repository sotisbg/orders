from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QHBoxLayout, QHeaderView, QMessageBox, QPushButton,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from app import models

COLS = ["Клиент", "Държава", "Контакт", "Брой поръчки"]


class ClientsTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)

        toolbar = QHBoxLayout()
        del_btn = QPushButton("Изтрий избрания клиент")
        del_btn.clicked.connect(self.delete_selected)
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
        rows = models.list_clients()
        self.table.setRowCount(len(rows))
        for r, entry in enumerate(rows):
            c = entry["client"]
            values = [c["name"], c["country"] or "", c["contact"] or "", str(entry["order_count"])]
            for col, val in enumerate(values):
                item = QTableWidgetItem(val)
                item.setData(Qt.UserRole, c["id"])
                if col == 3:
                    item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                self.table.setItem(r, col, item)
        self._loading = False

    def _on_item_changed(self, item):
        if self._loading or item.column() == 3:
            return
        row = item.row()
        client_id = self.table.item(row, 0).data(Qt.UserRole)
        name = self.table.item(row, 0).text().strip()
        country = self.table.item(row, 1).text().strip()
        contact = self.table.item(row, 2).text().strip()
        if not name:
            self.refresh()
            return
        models.update_client(client_id, name, country, contact)

    def delete_selected(self):
        row = self.table.currentRow()
        if row < 0:
            return
        client_id = self.table.item(row, 0).data(Qt.UserRole)
        order_count = int(self.table.item(row, 3).text())
        if order_count > 0:
            QMessageBox.warning(
                self, "Не може", "Този клиент има поръчки - не може да бъде изтрит.",
            )
            return
        if QMessageBox.question(self, "Изтриване", "Да изтрия ли този клиент?") == QMessageBox.Yes:
            models.delete_client(client_id)
            self.refresh()

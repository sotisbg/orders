from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout,
    QHeaderView, QLineEdit, QMessageBox, QPushButton, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget,
)

from app import models

COLS = ["Клиент", "Държава", "Контакт", "Брой\nпоръчки"]


class EditClientDialog(QDialog):
    def __init__(self, parent, client_id, name, country, contact):
        super().__init__(parent)
        self.client_id = client_id
        self.setWindowTitle("Клиент")
        self.setMinimumWidth(420)
        layout = QFormLayout(self)

        self.name_edit = QLineEdit(name)
        self.country_edit = QLineEdit(country)
        self.contact_edit = QLineEdit(contact)
        for field in (self.name_edit, self.country_edit, self.contact_edit):
            field.setMinimumWidth(260)

        layout.addRow("Име:", self.name_edit)
        layout.addRow("Държава:", self.country_edit)
        layout.addRow("Контакт:", self.contact_edit)

        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    def save(self):
        name = self.name_edit.text().strip()
        if not name:
            return
        models.update_client(
            self.client_id, name, self.country_edit.text().strip(),
            self.contact_edit.text().strip(),
        )


class ClientsTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)

        toolbar = QHBoxLayout()
        edit_btn = QPushButton("Редактирай")
        edit_btn.clicked.connect(self.edit_selected)
        del_btn = QPushButton("Изтрий избрания клиент")
        del_btn.clicked.connect(self.delete_selected)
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
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.table.doubleClicked.connect(self.edit_selected)
        layout.addWidget(self.table)

        self.refresh()

    def refresh(self):
        rows = models.list_clients()
        self.table.setRowCount(len(rows))
        for r, entry in enumerate(rows):
            c = entry["client"]
            values = [c["name"], c["country"] or "", c["contact"] or "", str(entry["order_count"])]
            for col, val in enumerate(values):
                item = QTableWidgetItem(val)
                item.setData(Qt.UserRole, c["id"])
                self.table.setItem(r, col, item)
        self.table.resizeColumnsToContents()

    def edit_selected(self):
        row = self.table.currentRow()
        if row < 0:
            return
        client_id = self.table.item(row, 0).data(Qt.UserRole)
        name = self.table.item(row, 0).text()
        country = self.table.item(row, 1).text()
        contact = self.table.item(row, 2).text()
        dlg = EditClientDialog(self, client_id, name, country, contact)
        if dlg.exec():
            dlg.save()
            self.refresh()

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

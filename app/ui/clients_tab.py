from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout,
    QHeaderView, QLineEdit, QMessageBox, QPushButton, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget,
)

from app import models
from app.ui import hints
from app.ui.widgets import TwoLineEdit, set_cell_tooltips

COLS = ["Клиент", "Държава", "Контакт", "Брой\nпоръчки", "ДДС №", "Адрес", "E-mail"]


CLIENT_FORM = [
    ("name", "Име / фирма:"),
    ("country", "Държава:"),
    ("address", "Адрес:"),
    ("city", "Град, пощ. код:"),
    ("vat_number", "ДДС №:"),
    ("eik", "ЕИК / ID №:"),
    ("mol", "МОЛ / лице за контакт:"),
    ("email", "E-mail:"),
    ("phone", "Телефон:"),
    ("contact", "Контакт (бележка):"),
]


class EditClientDialog(QDialog):
    """client_id=None създава нов клиент."""

    def __init__(self, parent, client_id=None):
        super().__init__(parent)
        self.client_id = client_id
        self.setWindowTitle("Клиент")
        self.setMinimumWidth(480)
        layout = QFormLayout(self)

        client = models.get_client(client_id) if client_id is not None else None
        self.edits = {}
        for key, label in CLIENT_FORM:
            value = (client[key] if client else "") or ""
            edit = TwoLineEdit(value) if key == "address" else QLineEdit(value)
            edit.setMinimumWidth(300)
            self.edits[key] = edit
            layout.addRow(label, edit)
        self.edits["vat_number"].setPlaceholderText("напр. DE123456789 - за фирми в ЕС")
        self.edits["country"].setPlaceholderText("напр. Germany / България")
        hints.apply_to(self.edits, hints.CLIENT_FIELDS)
        self.edits["address"].setPlaceholderText("ред 1: улица и номер\nред 2: сграда, етаж, офис (по избор)")

        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    def accept(self):
        if not self.edits["name"].text().strip():
            QMessageBox.warning(self, "Липсва име", "Въведете име на клиента.")
            return
        super().accept()

    def save(self):
        values = {k: e.text().strip() for k, e in self.edits.items()}
        if self.client_id is None:
            self.client_id = models.find_or_create_client(values["name"], values["country"])
        models.update_client(self.client_id, **values)


class ClientsTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)

        toolbar = QHBoxLayout()
        new_btn = QPushButton("+ Нов клиент")
        new_btn.clicked.connect(self.new_client)
        toolbar.addWidget(new_btn)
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
        self.table.horizontalHeader().setSectionResizeMode(5, QHeaderView.Stretch)
        self.table.doubleClicked.connect(self.edit_selected)
        layout.addWidget(self.table)

        self.refresh()

    def refresh(self):
        rows = models.list_clients()
        self.table.setRowCount(len(rows))
        for r, entry in enumerate(rows):
            c = entry["client"]
            address = ", ".join(x for x in ((c["address"] or "").replace("\n", ", "), c["city"]) if x)
            values = [c["name"], c["country"] or "", c["contact"] or "", str(entry["order_count"]),
                      c["vat_number"] or "", address, c["email"] or ""]
            for col, val in enumerate(values):
                item = QTableWidgetItem(val)
                item.setData(Qt.UserRole, c["id"])
                self.table.setItem(r, col, item)
        set_cell_tooltips(self.table)
        self.table.resizeColumnsToContents()

    def edit_selected(self):
        row = self.table.currentRow()
        if row < 0:
            return
        client_id = self.table.item(row, 0).data(Qt.UserRole)
        dlg = EditClientDialog(self, client_id)
        if dlg.exec():
            dlg.save()
            self.refresh()

    def new_client(self):
        dlg = EditClientDialog(self)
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

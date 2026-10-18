from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout,
    QHeaderView, QLineEdit, QMessageBox, QPushButton, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget,
)

from app import models
from app.ui.widgets import set_cell_tooltips

COLS = ["Доставчик", "Контакт", "Бележки"]


class EditSupplierDialog(QDialog):
    def __init__(self, parent, supplier_id, name, contact, notes):
        super().__init__(parent)
        self.supplier_id = supplier_id
        self.setWindowTitle("Доставчик")
        self.setMinimumWidth(420)
        layout = QFormLayout(self)

        self.name_edit = QLineEdit(name)
        self.contact_edit = QLineEdit(contact)
        self.notes_edit = QLineEdit(notes)
        for field in (self.name_edit, self.contact_edit, self.notes_edit):
            field.setMinimumWidth(260)

        layout.addRow("Име:", self.name_edit)
        layout.addRow("Контакт:", self.contact_edit)
        layout.addRow("Бележки:", self.notes_edit)

        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    def save(self):
        name = self.name_edit.text().strip()
        if not name:
            return
        if self.supplier_id is None:
            models.create_supplier(name, self.contact_edit.text().strip(), self.notes_edit.text().strip())
        else:
            models.update_supplier(
                self.supplier_id, name, self.contact_edit.text().strip(),
                self.notes_edit.text().strip(),
            )


class SuppliersTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)

        toolbar = QHBoxLayout()
        add_btn = QPushButton("+ Нов доставчик")
        add_btn.clicked.connect(self.add_supplier)
        edit_btn = QPushButton("Редактирай")
        edit_btn.clicked.connect(self.edit_selected)
        del_btn = QPushButton("Изтрий избрания")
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
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.table.doubleClicked.connect(self.edit_selected)
        layout.addWidget(self.table)

        self.refresh()

    def refresh(self):
        rows = models.list_suppliers()
        self.table.setRowCount(len(rows))
        for r, s in enumerate(rows):
            values = [s["name"], s["contact"] or "", s["notes"] or ""]
            for col, val in enumerate(values):
                item = QTableWidgetItem(val)
                item.setData(Qt.UserRole, s["id"])
                self.table.setItem(r, col, item)
        set_cell_tooltips(self.table)
        self.table.resizeColumnsToContents()

    def edit_selected(self):
        row = self.table.currentRow()
        if row < 0:
            return
        supplier_id = self.table.item(row, 0).data(Qt.UserRole)
        name = self.table.item(row, 0).text()
        contact = self.table.item(row, 1).text()
        notes = self.table.item(row, 2).text()
        dlg = EditSupplierDialog(self, supplier_id, name, contact, notes)
        if dlg.exec():
            dlg.save()
            self.refresh()

    def add_supplier(self):
        dlg = EditSupplierDialog(self, None, "", "", "")
        if dlg.exec():
            dlg.save()
            self.refresh()

    def delete_selected(self):
        row = self.table.currentRow()
        if row < 0:
            return
        supplier_id = self.table.item(row, 0).data(Qt.UserRole)
        if QMessageBox.question(self, "Изтриване", "Да изтрия ли този доставчик?") == QMessageBox.Yes:
            models.delete_supplier(supplier_id)
            self.refresh()

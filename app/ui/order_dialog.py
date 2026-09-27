from PySide6.QtCore import Qt
from PySide6.QtGui import QIntValidator
from PySide6.QtWidgets import (
    QComboBox, QDateEdit, QDialog, QDialogButtonBox, QDoubleSpinBox,
    QFormLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMessageBox,
    QPlainTextEdit, QPushButton, QTableWidget, QTableWidgetItem,
    QVBoxLayout, QWidget,
)

from app import models
from app.statuses import COATING_TYPES, PAYMENT_STATUSES, STATUS_LABELS, STATUS_ORDER


MIRROR_COLS = ["Диаметър (мм)", "Дебелина (мм)", "Спецификация",
               "Заготовка №", "Покритие", "Статус", "Бележки"]


class OrderDialog(QDialog):
    def __init__(self, parent=None, order_id: int | None = None):
        super().__init__(parent)
        self.order_id = order_id
        self._original_order_id = order_id
        self.setWindowTitle("Поръчка" if order_id is None else f"Поръчка № {order_id}")
        self.resize(760, 560)
        self._mirror_rows_to_delete = []
        self._next_suggested_blank = None

        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.order_number_edit = QLineEdit()
        self.order_number_edit.setValidator(QIntValidator(1, 999999))
        self.order_number_edit.setText(str(order_id if order_id is not None else models.next_order_id()))
        self.client_edit = QLineEdit()
        self.country_edit = QLineEdit()
        self.order_date_edit = QDateEdit(calendarPopup=True)
        self.order_date_edit.setDisplayFormat("yyyy-MM-dd")
        self.deadline_edit = QDateEdit(calendarPopup=True)
        self.deadline_edit.setDisplayFormat("yyyy-MM-dd")
        self.invoice_number_edit = QLineEdit()
        self.invoice_amount_edit = QLineEdit()
        self.payment_combo = QComboBox()
        self.payment_combo.addItems(PAYMENT_STATUSES)
        self.payment_combo.setEditable(True)
        self.notes_edit = QPlainTextEdit()
        self.notes_edit.setFixedHeight(70)

        form.addRow("№ на поръчка:", self.order_number_edit)
        form.addRow("Клиент:", self.client_edit)
        form.addRow("Държава:", self.country_edit)
        form.addRow("Дата на заявка:", self.order_date_edit)
        form.addRow("Краен срок:", self.deadline_edit)
        form.addRow("Фактура №:", self.invoice_number_edit)
        form.addRow("Сума по фактура:", self.invoice_amount_edit)
        form.addRow("Плащане:", self.payment_combo)
        form.addRow("Бележки:", self.notes_edit)
        layout.addLayout(form)

        layout.addWidget(QLabel("Огледала в тази поръчка:"))
        self.mirror_table = QTableWidget(0, len(MIRROR_COLS))
        self.mirror_table.setHorizontalHeaderLabels(MIRROR_COLS)
        self.mirror_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        layout.addWidget(self.mirror_table)

        mirror_btns = QHBoxLayout()
        add_btn = QPushButton("+ Добави огледало")
        add_btn.clicked.connect(self.add_mirror_row)
        del_btn = QPushButton("Премахни избраното")
        del_btn.clicked.connect(self.remove_selected_mirror)
        mirror_btns.addWidget(add_btn)
        mirror_btns.addWidget(del_btn)
        mirror_btns.addStretch()
        layout.addLayout(mirror_btns)

        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        if order_id is not None:
            self._load_existing(order_id)

    def _load_existing(self, order_id: int):
        order, mirrors = models.get_order(order_id)
        self.client_edit.setText(order["client_name"])
        self.country_edit.setText(order["client_country"] or "")
        if order["order_date"]:
            self.order_date_edit.setDate(_qdate(order["order_date"]))
        if order["deadline_date"]:
            self.deadline_edit.setDate(_qdate(order["deadline_date"]))
        self.invoice_number_edit.setText(order["invoice_number"] or "")
        self.invoice_amount_edit.setText(order["invoice_amount"] or "")
        self.payment_combo.setCurrentText(order["payment_status"] or "")
        self.notes_edit.setPlainText(order["notes"] or "")
        for m in mirrors:
            self.add_mirror_row(m)

    def add_mirror_row(self, mirror=None):
        row = self.mirror_table.rowCount()
        self.mirror_table.insertRow(row)

        diam = QDoubleSpinBox()
        diam.setRange(0, 2000)
        diam.setDecimals(0)
        diam.setSuffix(" мм")
        thickness = QDoubleSpinBox()
        thickness.setRange(0, 200)
        thickness.setDecimals(1)
        thickness.setSuffix(" мм")
        spec = QLineEdit()
        blank = QLineEdit()
        blank.setPlaceholderText("(без №)")
        coating = QComboBox()
        coating.addItems(COATING_TYPES)
        status = QComboBox()
        for s in STATUS_ORDER:
            status.addItem(STATUS_LABELS[s], s)
        notes = QLineEdit()

        if mirror is not None:
            diam.setValue(mirror["diameter_mm"] or 0)
            thickness.setValue(mirror["thickness_mm"] or 0)
            spec.setText(mirror["spec_text"] or "")
            blank.setText(mirror["blank_number"] or "")
            coating.setCurrentText(mirror["coating_type"] or "")
            idx = status.findData(mirror["status"])
            status.setCurrentIndex(max(idx, 0))
            notes.setText(mirror["notes"] or "")
            row_id = mirror["id"]
        else:
            row_id = None
            if self._next_suggested_blank is None:
                suggested = models.next_blank_number()
                self._next_suggested_blank = int(suggested) if suggested else None
            if self._next_suggested_blank is not None:
                blank.setText(str(self._next_suggested_blank))
                self._next_suggested_blank += 1

        self.mirror_table.setCellWidget(row, 0, diam)
        self.mirror_table.setCellWidget(row, 1, thickness)
        self.mirror_table.setCellWidget(row, 2, spec)
        self.mirror_table.setCellWidget(row, 3, blank)
        self.mirror_table.setCellWidget(row, 4, coating)
        self.mirror_table.setCellWidget(row, 5, status)
        self.mirror_table.setCellWidget(row, 6, notes)
        item = QTableWidgetItem()
        item.setData(Qt.UserRole, row_id)
        self.mirror_table.setVerticalHeaderItem(row, item)

    def remove_selected_mirror(self):
        row = self.mirror_table.currentRow()
        if row < 0:
            return
        header_item = self.mirror_table.verticalHeaderItem(row)
        row_id = header_item.data(Qt.UserRole) if header_item else None
        if row_id:
            self._mirror_rows_to_delete.append(row_id)
        self.mirror_table.removeRow(row)

    def save(self):
        client_name = self.client_edit.text().strip()
        if not client_name:
            QMessageBox.warning(self, "Грешка", "Въведете име на клиент.")
            return
        client_id = models.find_or_create_client(client_name, self.country_edit.text().strip())

        try:
            new_order_number = int(self.order_number_edit.text().strip())
        except ValueError:
            QMessageBox.warning(self, "Грешка", "№ на поръчка трябва да е число.")
            return
        if (self._original_order_id is not None
                and new_order_number != self._original_order_id
                and models.order_id_exists(new_order_number)):
            QMessageBox.warning(
                self, "Грешка",
                f"Вече има поръчка № {new_order_number}. Избери друг номер.",
            )
            return

        order_date = self.order_date_edit.date().toString("yyyy-MM-dd")
        deadline_date = self.deadline_edit.date().toString("yyyy-MM-dd")
        invoice_number = self.invoice_number_edit.text().strip()
        invoice_amount = self.invoice_amount_edit.text().strip()
        payment_status = self.payment_combo.currentText().strip()
        notes = self.notes_edit.toPlainText().strip()

        if self.order_id is None:
            self.order_id = models.create_order(
                new_order_number, client_id, order_date, deadline_date,
                invoice_number, invoice_amount, payment_status, notes,
            )
        else:
            models.update_order(
                self.order_id, client_id, order_date, deadline_date,
                invoice_number, invoice_amount, payment_status, notes,
            )
            if new_order_number != self._original_order_id:
                models.change_order_id(self.order_id, new_order_number)
                self.order_id = new_order_number

        for row_id in self._mirror_rows_to_delete:
            models.delete_mirror(row_id)

        for row in range(self.mirror_table.rowCount()):
            diam = self.mirror_table.cellWidget(row, 0).value()
            thickness = self.mirror_table.cellWidget(row, 1).value() or None
            spec = self.mirror_table.cellWidget(row, 2).text().strip()
            blank_number = self.mirror_table.cellWidget(row, 3).text().strip() or None
            coating = self.mirror_table.cellWidget(row, 4).currentText()
            status_combo: QComboBox = self.mirror_table.cellWidget(row, 5)
            status = status_combo.currentData()
            row_notes = self.mirror_table.cellWidget(row, 6).text().strip()
            header_item = self.mirror_table.verticalHeaderItem(row)
            row_id = header_item.data(Qt.UserRole) if header_item else None

            if row_id:
                models.update_mirror(row_id, blank_number, diam, spec, coating, row_notes, thickness)
                models.set_mirror_status(row_id, status)
            else:
                models.add_mirror(self.order_id, blank_number, diam, spec, coating, status,
                                   row_notes, thickness)

        self.accept()


def _qdate(iso_text: str):
    from PySide6.QtCore import QDate
    y, m, d = (int(p) for p in iso_text.split("-"))
    return QDate(y, m, d)

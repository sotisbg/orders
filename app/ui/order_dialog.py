import re

from PySide6.QtCore import Qt, QDate, QTimer
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDateEdit, QDialog, QDialogButtonBox, QDoubleSpinBox,
    QFormLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMessageBox,
    QPlainTextEdit, QPushButton, QTableWidget, QTableWidgetItem,
    QVBoxLayout, QWidget,
)

from app import models
from app.ui import hints
from app.ui.widgets import size_to_screen
from app.statuses import (
    COATING_TYPES, MATERIALS, ORDER_TYPES, PAYMENT_STATUSES, REFIGURE_START, is_refigure,
    status_label, statuses_for,
)


MIRROR_COLS = ["Диаметър\n(мм)", "Дебелина\n(мм)", "Спецификация",
               "Огледало №", "Покритие", "Материал", "Статус", "Бележки"]



def money_text(text: str) -> str:
    """Сума с две цифри след точката: "500" -> "500.00", "500 EUR" -> "500.00 EUR".
    Друг свободен текст (напр. "50% аванс") остава както е."""
    text = (text or "").strip()
    m = re.fullmatch(r"(\d+(?:[.,]\d+)?)(\s*[A-Za-zА-Яа-я€$£]*)", text)
    if not m:
        return text
    return f"{float(m.group(1).replace(',', '.')):.2f}{m.group(2)}"

class OrderDialog(QDialog):
    def __init__(self, parent=None, order_id: int | None = None):
        super().__init__(parent)
        self._checking_blank = False
        self._just_warned = False
        self.order_id = order_id
        self._mirror_rows_to_delete = []
        self._next_suggested_blank = None
        self._clients_by_name = {}
        size_to_screen(self, 0.9, 0.9, 900, 650)

        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.order_number_edit = QLineEdit()
        self.client_po_edit = QLineEdit()
        self.client_po_edit.setPlaceholderText("№ на поръчката при клиента (по избор)")
        self.client_po_edit.setToolTip("Референция на клиента (Purchase Order) - излиза в "
                                       "потвърждението, проформата, фактурата и CI като "
                                       "„Your PO No“.")
        self.type_combo = QComboBox()
        for code, label in ORDER_TYPES.items():
            self.type_combo.addItem(label, code)
        self.type_combo.currentIndexChanged.connect(self._on_type_changed)
        self.client_combo = QComboBox()
        self.client_combo.setEditable(True)
        self._load_clients()
        self.client_combo.currentIndexChanged.connect(self._on_client_picked)
        self.country_edit = QLineEdit()
        self.order_date_edit = QDateEdit(calendarPopup=True)
        self.order_date_edit.setDisplayFormat("yyyy-MM-dd")
        self.order_date_none = QCheckBox("без дата")
        self.order_date_none.toggled.connect(self.order_date_edit.setDisabled)
        self.deadline_edit = QDateEdit(calendarPopup=True)
        self.deadline_edit.setDisplayFormat("yyyy-MM-dd")
        self.deadline_none = QCheckBox("без дата")
        self.deadline_none.toggled.connect(self.deadline_edit.setDisabled)
        self.invoice_number_edit = QLineEdit()
        self.invoice_amount_edit = QLineEdit()
        self.payment_combo = QComboBox()
        self.payment_combo.addItems(PAYMENT_STATUSES)
        self.notes_edit = QPlainTextEdit()
        self.notes_edit.setFixedHeight(70)
        for field in (self.order_number_edit, self.client_po_edit, self.type_combo, self.client_combo, self.country_edit,
                      self.invoice_number_edit, self.invoice_amount_edit, self.payment_combo):
            field.setMinimumWidth(300)

        order_date_row = QHBoxLayout()
        order_date_row.addWidget(self.order_date_edit)
        order_date_row.addWidget(self.order_date_none)
        deadline_row = QHBoxLayout()
        deadline_row.addWidget(self.deadline_edit)
        deadline_row.addWidget(self.deadline_none)

        form.addRow("№ на поръчка:", self.order_number_edit)
        form.addRow("PO № на клиента:", self.client_po_edit)
        form.addRow("Вид:", self.type_combo)
        form.addRow("Клиент:", self.client_combo)
        form.addRow("Държава:", self.country_edit)
        form.addRow("Дата на заявка:", order_date_row)
        form.addRow("Краен срок:", deadline_row)
        form.addRow("Фактура №:", self.invoice_number_edit)
        form.addRow("Сума по фактура:", self.invoice_amount_edit)
        form.addRow("Плащане:", self.payment_combo)
        form.addRow("Бележки:", self.notes_edit)
        layout.addLayout(form)

        layout.addWidget(QLabel("Огледала в тази поръчка:"))
        self.mirror_table = QTableWidget(0, len(MIRROR_COLS))
        self.mirror_table.setHorizontalHeaderLabels(MIRROR_COLS)
        self.mirror_table.horizontalHeader().setDefaultAlignment(Qt.AlignCenter)
        self.mirror_table.horizontalHeader().setMinimumHeight(42)
        self.mirror_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        layout.addWidget(self.mirror_table)

        mirror_btns = QHBoxLayout()
        add_btn = QPushButton("+ Добави огледало")
        add_btn.clicked.connect(lambda _checked=False: self.add_mirror_row())
        del_btn = QPushButton("Премахни избраното")
        del_btn.clicked.connect(self.remove_selected_mirror)
        mirror_btns.addWidget(add_btn)
        mirror_btns.addWidget(del_btn)
        mirror_btns.addStretch()
        layout.addLayout(mirror_btns)

        hints.apply(self, hints.ORDER_FIELDS)
        hints.apply_header(self.mirror_table, hints.MIRROR_COLUMNS)

        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        if order_id is not None:
            self._load_existing(order_id)
        else:
            self.order_number_edit.setText(models.next_order_number())
            self.setWindowTitle("Поръчка")
            self.order_date_edit.setDate(QDate.currentDate())
            self.deadline_none.setChecked(True)

    def _load_clients(self):
        self.client_combo.clear()
        self.client_combo.addItem("")
        self._clients_by_name = {}
        for entry in models.list_clients():
            c = entry["client"]
            self.client_combo.addItem(c["name"])
            self._clients_by_name[c["name"]] = c

    def _on_client_picked(self, index):
        name = self.client_combo.currentText()
        client = self._clients_by_name.get(name)
        if client:
            self.country_edit.setText(client["country"] or "")

    def _load_existing(self, order_id: int):
        order, mirrors = models.get_order(order_id)
        self.setWindowTitle(f"Поръчка № {order['order_number']}")
        self.order_number_edit.setText(order["order_number"])
        self.client_po_edit.setText(order["client_po"] or "")
        self.type_combo.setCurrentIndex(max(self.type_combo.findData(order["order_type"] or "sale"), 0))
        self.client_combo.setCurrentText(order["client_name"])
        self.country_edit.setText(order["client_country"] or "")
        if order["order_date"]:
            self.order_date_edit.setDate(_qdate(order["order_date"]))
        else:
            self.order_date_none.setChecked(True)
        if order["deadline_date"]:
            self.deadline_edit.setDate(_qdate(order["deadline_date"]))
        else:
            self.deadline_none.setChecked(True)
        self.invoice_number_edit.setText(order["invoice_number"] or "")
        self.invoice_amount_edit.setText(money_text(order["invoice_amount"]))
        payment_status = order["payment_status"] or ""
        if payment_status and self.payment_combo.findText(payment_status) < 0:
            self.payment_combo.addItem(payment_status)
        self.payment_combo.setCurrentText(payment_status)
        self.notes_edit.setPlainText(order["notes"] or "")
        for m in mirrors:
            self.add_mirror_row(m)

    def _order_type(self) -> str:
        return self.type_combo.currentData() or "sale"

    def _fill_status_combo(self, combo: QComboBox, current: str):
        """Статусите според вида поръчка; при рефигуриране потокът започва
        от "Получено". Статус извън потока (стари данни) остава избираем."""
        order_type = self._order_type()
        combo.blockSignals(True)
        combo.clear()
        codes = list(statuses_for(order_type))
        if current and current not in codes:
            codes.insert(0, current)
        for s in codes:
            combo.addItem(status_label(s, order_type), s)
        combo.setCurrentIndex(max(combo.findData(current), 0))
        combo.blockSignals(False)

    def _on_type_changed(self, *_):
        refigure = is_refigure(self._order_type())
        for row in range(self.mirror_table.rowCount()):
            combo = self.mirror_table.cellWidget(row, 6)
            current = combo.currentData()
            header_item = self.mirror_table.verticalHeaderItem(row)
            is_new = not (header_item and header_item.data(Qt.UserRole))
            if refigure and is_new and current in ("no_blank", "blank_ordered", "hollowed"):
                current = REFIGURE_START
                self.mirror_table.cellWidget(row, 3).clear()
            elif not refigure and is_new and current == REFIGURE_START:
                current = "no_blank"
            self._fill_status_combo(combo, current)
        self.mirror_table.resizeColumnsToContents()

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
        _f = blank.font()
        _f.setBold(True)
        blank.setFont(_f)
        coating = QComboBox()
        coating.addItems(COATING_TYPES)
        material = QComboBox()
        material.setEditable(True)
        material.addItems(MATERIALS)
        status = QComboBox()
        notes = QLineEdit()

        if mirror is not None:
            diam.setValue(mirror["diameter_mm"] or 0)
            thickness.setValue(mirror["thickness_mm"] or 0)
            spec.setText(mirror["spec_text"] or "")
            blank.setText(mirror["blank_number"] or "")
            blank.setProperty("orig_blank", mirror["blank_number"] or "")
            coating.setCurrentText(mirror["coating_type"] or "")
            material.setCurrentText(mirror["material"] or "")
            self._fill_status_combo(status, mirror["status"])
            notes.setText(mirror["notes"] or "")
            row_id = mirror["id"]
        else:
            row_id = None
            refigure = is_refigure(self._order_type())
            self._fill_status_combo(status, REFIGURE_START if refigure else "no_blank")
            if refigure:
                pass  # огледалото е на клиента - няма наша заготовка
            elif self._next_suggested_blank is None:
                suggested = models.next_blank_number()
                self._next_suggested_blank = int(suggested) if suggested else None
            if not refigure and self._next_suggested_blank is not None:
                blank.setText(str(self._next_suggested_blank))
                self._next_suggested_blank += 1

        # празно поле -> подсказка какво се пише; попълнено -> пълният текст
        for edit, hint in ((spec, hints.MIRROR_COLUMNS[2]), (notes, hints.MIRROR_COLUMNS[7])):
            edit.setToolTip(edit.text() or hint)
            edit.textChanged.connect(lambda text, e=edit, h=hint: e.setToolTip(text or h))
        spec.setPlaceholderText("f/4.5, FL=920mm")
        self.mirror_table.setCellWidget(row, 0, diam)
        self.mirror_table.setCellWidget(row, 1, thickness)
        self.mirror_table.setCellWidget(row, 2, spec)
        self.mirror_table.setCellWidget(row, 3, blank)
        blank.editingFinished.connect(lambda e=blank: self._on_blank_edited(e))
        blank.textChanged.connect(lambda _t, e=blank: self._mark_blank(e, False))
        self.mirror_table.setCellWidget(row, 4, coating)
        self.mirror_table.setCellWidget(row, 5, material)
        self.mirror_table.setCellWidget(row, 6, status)
        self.mirror_table.setCellWidget(row, 7, notes)
        item = QTableWidgetItem()
        item.setData(Qt.UserRole, row_id)
        self.mirror_table.setVerticalHeaderItem(row, item)
        self.mirror_table.resizeColumnsToContents()

    def remove_selected_mirror(self):
        row = self.mirror_table.currentRow()
        if row < 0:
            return
        header_item = self.mirror_table.verticalHeaderItem(row)
        row_id = header_item.data(Qt.UserRole) if header_item else None
        if row_id:
            self._mirror_rows_to_delete.append(row_id)
        self.mirror_table.removeRow(row)

    def _blank_problems(self):
        """Един номер на огледало не може да е на две огледала. Проверяват се
        само новите и сменените номера (старите дубликати в базата не спират
        записа). Връща [(ред, съобщение)]; при два еднакви реда в поръчката -
        по едно за всеки от двата."""
        rows = []
        dialog_ids = list(self._mirror_rows_to_delete)
        for row in range(self.mirror_table.rowCount()):
            edit = self.mirror_table.cellWidget(row, 3)
            header_item = self.mirror_table.verticalHeaderItem(row)
            row_id = header_item.data(Qt.UserRole) if header_item else None
            dialog_ids.append(row_id)
            rows.append((row, edit.text().strip(), edit.property("orig_blank"), row_id))

        problems = []
        seen = {}
        for row, text, orig, row_id in rows:
            key = models.blank_key(text)
            if not key:
                continue
            changed = row_id is None or models.blank_key(orig) != key
            if key in seen and (changed or seen[key][1]):
                first = seen[key][0]
                msg = (f"Огледало № {text} е въведено два пъти в тази поръчка "
                       f"(редове {first + 1} и {row + 1}). Смени единия номер.")
                problems += [(row, msg), (first, msg)]
                continue
            seen.setdefault(key, (row, changed))
            if changed:
                owner = models.find_blank_owner(text, exclude_ids=dialog_ids)
                if owner:
                    problems.append((row, f"Огледало № {text} вече е използвано в {owner}. "
                                          f"Смени номера."))
        return problems

    def _mark_blank(self, edit, bad: bool):
        edit.setStyleSheet("background: #ffd6d6;" if bad else "")

    def _on_blank_edited(self, edit):
        """Проверка веднага след въвеждане на номера (Enter или излизане от полето)."""
        if self._checking_blank:
            return
        row = next((r for r in range(self.mirror_table.rowCount())
                    if self.mirror_table.cellWidget(r, 3) is edit), None)
        if row is None:
            return
        msg = next((m for r, m in self._blank_problems() if r == row), None)
        self._mark_blank(edit, msg is not None)
        if msg is None:
            return
        self._checking_blank = True
        try:
            QMessageBox.warning(self, "Повтарящ се номер на огледало", msg)
            edit.setFocus()
            edit.selectAll()
        finally:
            self._checking_blank = False
        # Enter в полето натиска и „Запиши“ - да не излиза второ предупреждение
        self._just_warned = True
        QTimer.singleShot(0, lambda: setattr(self, "_just_warned", False))

    def _check_blank_numbers(self) -> bool:
        """При запис: False и предупреждение, ако има повтарящ се номер."""
        problems = self._blank_problems()
        if not problems:
            return True
        row, msg = problems[0]
        edit = self.mirror_table.cellWidget(row, 3)
        self._mark_blank(edit, True)
        if self._just_warned:
            return False
        QMessageBox.warning(self, "Повтарящ се номер на огледало", msg)
        edit.setFocus()
        return False

    def save(self):
        client_name = self.client_combo.currentText().strip()
        if not client_name:
            QMessageBox.warning(self, "Грешка", "Въведете име на клиент.")
            return
        client_id = models.find_or_create_client(client_name, self.country_edit.text().strip())

        order_number = self.order_number_edit.text().strip()
        if not order_number:
            QMessageBox.warning(self, "Грешка", "Въведете № на поръчка.")
            return
        existing_id = models.find_order_by_number(order_number)
        if existing_id is not None and existing_id != self.order_id:
            QMessageBox.warning(
                self, "Грешка",
                f"Вече има поръчка с № {order_number}. Избери друг номер.",
            )
            return

        if not self._check_blank_numbers():
            return

        order_date = "" if self.order_date_none.isChecked() else self.order_date_edit.date().toString("yyyy-MM-dd")
        deadline_date = "" if self.deadline_none.isChecked() else self.deadline_edit.date().toString("yyyy-MM-dd")
        invoice_number = self.invoice_number_edit.text().strip()
        invoice_amount = money_text(self.invoice_amount_edit.text())
        payment_status = self.payment_combo.currentText().strip()
        notes = self.notes_edit.toPlainText().strip()

        if self.order_id is None:
            self.order_id = models.create_order(
                order_number, client_id, order_date, deadline_date,
                invoice_number, invoice_amount, payment_status, notes, self._order_type(),
                client_po=self.client_po_edit.text().strip(),
            )
        else:
            models.update_order(
                self.order_id, order_number, client_id, order_date, deadline_date,
                invoice_number, invoice_amount, payment_status, notes, self._order_type(),
                client_po=self.client_po_edit.text().strip(),
            )

        for row_id in self._mirror_rows_to_delete:
            models.delete_mirror(row_id)

        for row in range(self.mirror_table.rowCount()):
            diam = self.mirror_table.cellWidget(row, 0).value()
            thickness = self.mirror_table.cellWidget(row, 1).value() or None
            spec = self.mirror_table.cellWidget(row, 2).text().strip()
            blank_number = self.mirror_table.cellWidget(row, 3).text().strip() or None
            coating = self.mirror_table.cellWidget(row, 4).currentText()
            material = self.mirror_table.cellWidget(row, 5).currentText().strip()
            status_combo: QComboBox = self.mirror_table.cellWidget(row, 6)
            status = status_combo.currentData()
            row_notes = self.mirror_table.cellWidget(row, 7).text().strip()
            header_item = self.mirror_table.verticalHeaderItem(row)
            row_id = header_item.data(Qt.UserRole) if header_item else None

            if row_id:
                models.update_mirror(row_id, blank_number, diam, spec, coating, row_notes, thickness,
                                     material=material)
                models.set_mirror_status(row_id, status)
            else:
                models.add_mirror(self.order_id, blank_number, diam, spec, coating, status,
                                   row_notes, thickness, material=material)

        self.accept()


def _qdate(iso_text: str):
    from PySide6.QtCore import QDate
    y, m, d = (int(p) for p in iso_text.split("-"))
    return QDate(y, m, d)

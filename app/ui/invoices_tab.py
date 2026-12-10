from datetime import date

from PySide6.QtCore import QDate, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QDateEdit, QDialog, QDialogButtonBox,
    QDoubleSpinBox, QFormLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
    QMenu, QMessageBox, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout,
    QWidget,
)

from app import models, pdf, settings
from app.company import DOC_TYPES, PAYMENT_METHODS, VAT_REGIMES
from app.ui.invoice_dialog import InvoiceDialog
from app.ui.widgets import set_cell_tooltips

COLS = ["Вид", "Номер", "Дата", "Клиент", "Държава", "Поръчка", "ДДС режим",
        "Сума", "Валута", "Платено", "Остава", "Падеж", "Статус"]

CANCELLED_COLOR = QColor("#ececec")
OVERDUE_COLOR = QColor("#ffe1e4")
PAID_COLOR = QColor("#def0df")
PARTIAL_COLOR = QColor("#fff8e1")


def _doc_label(doc_type: str) -> str:
    if doc_type == models.CONFIRMATION_TYPE:
        return models.CONFIRMATION_LABEL
    return DOC_TYPES[doc_type][0]


class PaymentDialog(QDialog):
    """Плащания по документ: списък + добавяне на ново плащане."""

    def __init__(self, parent, invoice_id, total, currency):
        super().__init__(parent)
        self.invoice_id = invoice_id
        self.total = total
        self.currency = currency
        self.setWindowTitle("Плащания")
        self.resize(560, 420)
        layout = QVBoxLayout(self)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Дата", "Сума", "Начин", "Бележка"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        layout.addWidget(self.table)
        del_btn = QPushButton("Изтрий избраното плащане")
        del_btn.clicked.connect(self._delete)
        layout.addWidget(del_btn, alignment=Qt.AlignLeft)
        self.summary = QLabel()
        layout.addWidget(self.summary)

        form = QFormLayout()
        self.date_edit = QDateEdit(QDate.currentDate(), calendarPopup=True)
        self.date_edit.setDisplayFormat("dd.MM.yyyy")
        self.amount_spin = QDoubleSpinBox()
        self.amount_spin.setRange(0, 10_000_000)
        self.amount_spin.setDecimals(2)
        self.amount_spin.setSuffix(f" {currency}")
        self.method_combo = QComboBox()
        for code, (bg, _en) in PAYMENT_METHODS.items():
            self.method_combo.addItem(bg, code)
        self.notes_edit = QLineEdit()
        form.addRow("Дата:", self.date_edit)
        form.addRow("Сума:", self.amount_spin)
        form.addRow("Начин:", self.method_combo)
        form.addRow("Бележка:", self.notes_edit)
        layout.addLayout(form)

        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        add_btn = buttons.addButton("Добави плащане", QDialogButtonBox.ActionRole)
        add_btn.clicked.connect(self._add)
        buttons.rejected.connect(self.accept)
        layout.addWidget(buttons)
        self.refresh()

    def paid(self) -> float:
        return round(sum(p["amount"] or 0 for p in models.list_payments(self.invoice_id)), 2)

    def refresh(self):
        payments = models.list_payments(self.invoice_id)
        self.table.setRowCount(len(payments))
        for r, p in enumerate(payments):
            method = PAYMENT_METHODS.get(p["method"] or "", (p["method"] or "",))[0]
            for c, v in enumerate([pdf.fmt_date(p["pay_date"]), pdf.fmt_money(p["amount"]),
                                   method, p["notes"] or ""]):
                item = QTableWidgetItem(v)
                item.setData(Qt.UserRole, p["id"])
                self.table.setItem(r, c, item)
        paid = self.paid()
        remaining = round(self.total - paid, 2)
        self.summary.setText(f"Общо: <b>{pdf.fmt_money(self.total)}</b> &nbsp; Платено: "
                             f"<b>{pdf.fmt_money(paid)}</b> &nbsp; Остава: "
                             f"<b>{pdf.fmt_money(remaining)} {self.currency}</b>")
        self.amount_spin.setValue(max(remaining, 0))
        self.table.resizeColumnsToContents()

    def _add(self):
        if self.amount_spin.value() <= 0:
            return
        models.add_payment(self.invoice_id, self.date_edit.date().toString("yyyy-MM-dd"),
                           self.amount_spin.value(), self.method_combo.currentData(),
                           self.notes_edit.text().strip())
        self.notes_edit.clear()
        self.refresh()

    def _delete(self):
        row = self.table.currentRow()
        if row < 0:
            return
        if QMessageBox.question(self, "Изтриване", "Да изтрия ли това плащане?") == QMessageBox.Yes:
            models.delete_payment(self.table.item(row, 0).data(Qt.UserRole))
            self.refresh()


class InvoicesTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)

        toolbar = QHBoxLayout()
        new_btn = QPushButton("+ Нов документ ▾")
        new_menu = QMenu(self)
        for code, (bg, _en) in DOC_TYPES.items():
            if code in ("credit_note", "debit_note"):
                continue
            new_menu.addAction(bg, lambda c=code: self.new_document(c))
        new_btn.setMenu(new_menu)
        edit_btn = QPushButton("Редактирай")
        edit_btn.clicked.connect(self.edit_selected)
        pdf_btn = QPushButton("PDF")
        pdf_btn.clicked.connect(lambda: self.make_pdf("invoice"))
        ci_btn = QPushButton("Commercial Invoice PDF")
        ci_btn.clicked.connect(lambda: self.make_pdf("commercial"))
        self.from_proforma_btn = QPushButton("→ Фактура от проформата ▾")
        self.from_proforma_btn.setToolTip(
            "Издава фактура с данните, редовете и цените от избраната проформа")
        proforma_menu = QMenu(self)
        proforma_menu.addAction("Фактура (окончателна)", self.invoice_from_proforma)
        proforma_menu.addAction("Авансова фактура (само аванса)",
                                lambda: self.invoice_from_proforma(advance=True))
        self.from_proforma_btn.setMenu(proforma_menu)
        self.from_proforma_btn.setEnabled(False)
        origin_btn = QPushButton("Декларация за произход…")
        origin_btn.setToolTip("Отделна декларация за преференциален произход към избрания документ")
        origin_btn.clicked.connect(self.origin_declaration)
        pay_btn = QPushButton("Плащания…")
        pay_btn.clicked.connect(self.payments)
        more_btn = QPushButton("Още ▾")
        more = QMenu(self)
        more.addAction("Фактура от тази проформа", self.invoice_from_proforma)
        more.addAction("Кредитно известие към тази фактура", lambda: self.note_for("credit_note"))
        more.addAction("Дебитно известие към тази фактура", lambda: self.note_for("debit_note"))
        more.addAction("Копирай като нов документ", self.copy_selected)
        more.addSeparator()
        more.addAction("Анулирай", self.cancel_selected)
        more.addAction("Изтрий", self.delete_selected)
        more_btn.setMenu(more)
        for b in (new_btn, edit_btn, pdf_btn, ci_btn, origin_btn, self.from_proforma_btn, pay_btn,
                  more_btn):
            toolbar.addWidget(b)
        toolbar.addStretch()
        layout.addLayout(toolbar)

        # филтрите на втори ред - иначе прозорецът не се побира на малък екран
        toolbar = QHBoxLayout()
        self.type_filter = QComboBox()
        self.type_filter.addItem("Всички документи", None)
        for code, (bg, _en) in DOC_TYPES.items():
            self.type_filter.addItem(bg, code)
        self.type_filter.addItem(models.CONFIRMATION_LABEL, models.CONFIRMATION_TYPE)
        self.type_filter.currentIndexChanged.connect(self.refresh)
        self.unpaid_check = QCheckBox("Само неплатени")
        self.unpaid_check.toggled.connect(self.refresh)
        self.from_date = QDateEdit(QDate(date.today().year, 1, 1), calendarPopup=True)
        self.to_date = QDateEdit(QDate(date.today().year, 12, 31), calendarPopup=True)
        for e in (self.from_date, self.to_date):
            e.setDisplayFormat("dd.MM.yyyy")
            e.dateChanged.connect(self.refresh)
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Търсене по клиент / номер…")
        self.search_edit.textChanged.connect(self.refresh)
        for w in (self.type_filter, self.unpaid_check, QLabel("от"), self.from_date,
                  QLabel("до"), self.to_date, self.search_edit):
            toolbar.addWidget(w)
        toolbar.addStretch()
        layout.addLayout(toolbar)

        self.table = QTableWidget(0, len(COLS))
        self.table.setHorizontalHeaderLabels(COLS)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.horizontalHeader().setDefaultAlignment(Qt.AlignCenter)
        self.table.horizontalHeader().setMinimumHeight(42)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        self.table.doubleClicked.connect(self.edit_selected)
        self.table.itemSelectionChanged.connect(self._on_selection_changed)
        layout.addWidget(self.table)

        self.summary = QLabel()
        layout.addWidget(self.summary)
        self.refresh()

    # ---------- списък ----------

    def refresh(self):
        doc_type = self.type_filter.currentData()
        entries = models.list_invoices(
            self.from_date.date().toString("yyyy-MM-dd"),
            self.to_date.date().toString("yyyy-MM-dd"),
            [doc_type] if doc_type else None,
        )
        query = self.search_edit.text().strip().lower()
        today = date.today().isoformat()
        self.invoiced = models.invoiced_proformas()
        self.advance_invoiced = models.invoiced_proformas("advance")
        rows = []
        for e in entries:
            inv = e["invoice"]
            if query and query not in (inv["buyer_name"] or "").lower() and query not in inv["number"]:
                continue
            remaining = round(e["total"] - e["paid"], 2)
            # проформа, по която вече има фактура, не се плаща отделно
            payable = (inv["doc_type"] in ("invoice", "proforma", "debit_note")
                       and inv["status"] != "cancelled" and inv["id"] not in self.invoiced
                       and inv["id"] not in self.advance_invoiced)
            if self.unpaid_check.isChecked() and not (payable and remaining > 0.005):
                continue
            rows.append((e, remaining, payable))

        self.table.setRowCount(len(rows))
        totals = {}
        for r, (e, remaining, payable) in enumerate(rows):
            inv = e["invoice"]
            cancelled = inv["status"] == "cancelled"
            regime = VAT_REGIMES.get(inv["vat_regime"] or "", ("",))[0]
            invoiced = self.invoiced.get(inv["id"])
            advance_no = self.advance_invoiced.get(inv["id"])
            status = "Анулирана" if cancelled else f"Фактурирана ({invoiced.lstrip('0')})" if invoiced else (
                f"Аванс фактуриран ({advance_no.lstrip('0')})" if advance_no else "") or (
                "Платена" if payable and remaining <= 0.005 else
                ("Частично" if payable and e["paid"] > 0 else ("Неплатена" if payable else "")))
            kind = _doc_label(inv["doc_type"])
            if inv["invoice_kind"] == "advance":
                kind += " (аванс)"
            values = [kind, inv["number"], pdf.fmt_date(inv["issue_date"]),
                      inv["buyer_name"] or "", inv["buyer_country"] or "", inv["order_number"] or "",
                      regime, pdf.fmt_money(e["total"]), inv["currency"] or "",
                      pdf.fmt_money(e["paid"]) if payable else "",
                      pdf.fmt_money(remaining) if payable else "",
                      pdf.fmt_date(inv["due_date"]), status]
            color = None
            if cancelled:
                color = CANCELLED_COLOR
            elif invoiced or (payable and remaining <= 0.005):
                color = PAID_COLOR
            elif payable and inv["due_date"] and inv["due_date"] < today:
                color = OVERDUE_COLOR
            elif payable and e["paid"] > 0:
                color = PARTIAL_COLOR
            for c, v in enumerate(values):
                item = QTableWidgetItem(v)
                item.setData(Qt.UserRole, inv["id"])
                if c in (7, 9, 10):
                    item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                if color is not None:
                    item.setBackground(color)
                self.table.setItem(r, c, item)
            if inv["doc_type"] in ("invoice", "debit_note", "credit_note") and not cancelled:
                sign = -1 if inv["doc_type"] == "credit_note" else 1
                t = totals.setdefault(inv["currency"] or "EUR", [0.0, 0.0])
                t[0] += sign * e["total"]
                if payable:
                    t[1] += remaining
        set_cell_tooltips(self.table)
        self.table.resizeColumnsToContents()
        self._on_selection_changed()
        self.summary.setText("Фактурирано в периода: " + (" &nbsp; ".join(
            f"<b>{pdf.fmt_money(v[0])} {cur}</b> (неплатено {pdf.fmt_money(v[1])})"
            for cur, v in totals.items()) or "—"))

    def _on_selection_changed(self):
        row = self.table.currentRow()
        item = self.table.item(row, 0) if row >= 0 and self.table.selectedItems() else None
        is_proforma = item is not None and item.text() == DOC_TYPES["proforma"][0]
        self.from_proforma_btn.setEnabled(is_proforma)

    def _selected_id(self):
        row = self.table.currentRow()
        if row < 0:
            QMessageBox.information(self, "Няма избор", "Изберете документ от списъка.")
            return None
        return self.table.item(row, 0).data(Qt.UserRole)

    # ---------- действия ----------

    def new_document(self, doc_type, order_id=None):
        if InvoiceDialog(self, doc_type=doc_type, order_id=order_id).exec():
            self.refresh()

    def edit_selected(self):
        invoice_id = self._selected_id()
        if invoice_id is None:
            return
        inv, _lines = models.get_invoice(invoice_id)
        if inv["doc_type"] == models.CONFIRMATION_TYPE:
            from app.ui.confirmation_dialog import ConfirmationDialog
            dlg = ConfirmationDialog(self, inv["order_id"])
            if dlg.exec():
                pdf.open_file(dlg.pdf_path)
                self.refresh()
            return
        if inv["status"] == "cancelled":
            QMessageBox.information(self, "Анулиран", "Документът е анулиран - само преглед/PDF.")
        if InvoiceDialog(self, invoice_id=invoice_id).exec():
            self.refresh()

    def origin_declaration(self):
        invoice_id = self._selected_id()
        if invoice_id is None:
            QMessageBox.information(self, "Декларация за произход", "Изберете документ от списъка.")
            return
        from app.ui import origin_dialog
        inv, _lines = models.get_invoice(invoice_id)
        if inv["doc_type"] == models.CONFIRMATION_TYPE:
            # към потвърждение - декларацията е към фактурата/проформата на поръчката
            origin_dialog.run(self, order_id=inv["order_id"])
        else:
            origin_dialog.run(self, invoice_id=invoice_id)
        self.refresh()

    def make_pdf(self, kind):
        invoice_id = self._selected_id()
        if invoice_id is None:
            return
        try:
            inv, _lines = models.get_invoice(invoice_id)
            if inv["doc_type"] == models.CONFIRMATION_TYPE:
                saved = models.get_order_confirmation(inv["order_id"])
                path = pdf.save_order_confirmation_pdf(saved[1])
            else:
                path = pdf.save_invoice_pdf(invoice_id, kind)
        except Exception as e:
            QMessageBox.critical(self, "Грешка при PDF", str(e))
            return
        if settings.get("open_pdf_after_save"):
            pdf.open_file(path)
        else:
            QMessageBox.information(self, "PDF", f"Записан:\n{path}")

    def payments(self):
        invoice_id = self._selected_id()
        if invoice_id is None:
            return
        inv, lines = models.get_invoice(invoice_id)
        if inv["doc_type"] == models.CONFIRMATION_TYPE:
            QMessageBox.information(self, "Плащания", "Потвърждението не е платежен документ.")
            return
        total = models.invoice_totals(inv, lines)["total"]
        dlg = PaymentDialog(self, invoice_id, total, inv["currency"] or "EUR")
        dlg.exec()
        self._sync_order_payment(inv, total, dlg.paid())
        self.refresh()

    def _sync_order_payment(self, inv, total, paid):
        """Предлага да обнови статуса на плащане в поръчката според плащанията."""
        if inv["order_id"] is None or total <= 0:
            return
        if paid >= total - 0.005:
            new_status = "Платено 100%"
        elif paid > 0:
            new_status = "Платено 50%"
        else:
            return
        order, _m = models.get_order(inv["order_id"])
        if order["payment_status"] == new_status:
            return
        if QMessageBox.question(
            self, "Поръчка",
            f"Да отбележа ли поръчка № {order['order_number']} като „{new_status}“?",
        ) == QMessageBox.Yes:
            models.set_order_payment_status(inv["order_id"], new_status)

    def invoice_from_proforma(self, advance=False):
        invoice_id = self._selected_id()
        if invoice_id is None:
            return
        inv, _l = models.get_invoice(invoice_id)
        if inv["doc_type"] != "proforma":
            QMessageBox.information(self, "Не е проформа", "Изберете проформа фактура.")
            return
        if advance and invoice_id in self.advance_invoiced:
            if QMessageBox.question(
                self, "Вече има авансова фактура",
                f"По тази проформа вече е издадена авансова фактура № "
                f"{self.advance_invoiced[invoice_id]}.\nДа издам ли още една?",
            ) != QMessageBox.Yes:
                return
        if not advance and invoice_id in self.invoiced:
            if QMessageBox.question(
                self, "Вече има фактура",
                f"По тази проформа вече е издадена фактура № {self.invoiced[invoice_id]}.\n"
                "Да издам ли още една?",
            ) != QMessageBox.Yes:
                return
        dlg = InvoiceDialog(self, doc_type="invoice", source_id=invoice_id, advance=advance)
        if dlg.exec():
            payments = models.list_payments(invoice_id)
            if payments:
                paid = sum(p["amount"] or 0 for p in payments)
                if QMessageBox.question(
                    self, "Плащания",
                    f"По проформата има плащания за {pdf.fmt_money(paid)} {inv['currency'] or 'EUR'}.\n"
                    "Да ги прехвърля ли към новата фактура?",
                ) == QMessageBox.Yes:
                    models.move_payments(invoice_id, dlg.invoice_id)
            self.refresh()

    def note_for(self, doc_type):
        invoice_id = self._selected_id()
        if invoice_id is None:
            return
        inv, _l = models.get_invoice(invoice_id)
        if inv["doc_type"] != "invoice":
            QMessageBox.information(self, "Не е фактура", "Изберете данъчна фактура.")
            return
        if InvoiceDialog(self, doc_type=doc_type, source_id=invoice_id).exec():
            self.refresh()

    def copy_selected(self):
        invoice_id = self._selected_id()
        if invoice_id is None:
            return
        inv, _l = models.get_invoice(invoice_id)
        if inv["doc_type"] == models.CONFIRMATION_TYPE:
            QMessageBox.information(self, "Копиране", "Потвърждението се редактира с „Редактирай“.")
            return
        doc_type = inv["doc_type"] if inv["doc_type"] not in ("credit_note", "debit_note") else "invoice"
        dlg = InvoiceDialog(self, doc_type=doc_type, source_id=invoice_id)
        dlg.related_id = None
        if dlg.exec():
            self.refresh()

    def cancel_selected(self):
        invoice_id = self._selected_id()
        if invoice_id is None:
            return
        inv, _l = models.get_invoice(invoice_id)
        if inv["status"] == "cancelled":
            if QMessageBox.question(self, "Възстановяване",
                                    "Документът е анулиран. Да го върна ли като валиден?") == QMessageBox.Yes:
                models.set_invoice_status(invoice_id, "issued")
                self.refresh()
            return
        if QMessageBox.question(
            self, "Анулиране",
            f"Да анулирам ли {_doc_label(inv['doc_type']).lower()} № {inv['number']}?\n\n"
            "Номерът остава зает, а документът се маркира като анулиран (не се трие). "
            "Ако фактурата вече е предадена на клиента и е включена в дневника по ДДС, "
            "корекция се прави с кредитно известие, не с анулиране.",
        ) == QMessageBox.Yes:
            models.set_invoice_status(invoice_id, "cancelled")
            self.refresh()

    def delete_selected(self):
        invoice_id = self._selected_id()
        if invoice_id is None:
            return
        inv, _l = models.get_invoice(invoice_id)
        if inv["doc_type"] in ("invoice", "credit_note", "debit_note"):
            last = models.next_invoice_number(inv["doc_type"])
            if int(inv["number"]) != int(last) - 1:
                QMessageBox.warning(
                    self, "Не може",
                    "Данъчни документи не се трият, за да няма дупки в номерацията.\n"
                    "Може да се изтрие само последният издаден номер; за останалите "
                    "използвайте „Анулирай“ или кредитно известие.")
                return
        if QMessageBox.question(
            self, "Изтриване",
            f"Да изтрия ли окончателно {_doc_label(inv['doc_type']).lower()} № {inv['number']}?",
        ) == QMessageBox.Yes:
            models.delete_invoice(invoice_id)
            self.refresh()

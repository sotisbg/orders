"""Редакция на потвърждението на поръчка преди да се направи PDF."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QHBoxLayout,
    QHeaderView, QLabel, QLineEdit, QPlainTextEdit, QPushButton, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget,
)

from app import models, pdf
from app.company import CURRENCIES, LANGUAGES, VAT_REGIMES
from app.ui.widgets import TwoLineEdit, scrollable, set_multiline_columns, size_to_screen

COL_BG, COL_EN, COL_QTY, COL_PRICE = range(4)


def _number(text: str) -> float:
    try:
        return float(str(text or "0").replace(" ", "").replace(",", "."))
    except ValueError:
        return 0.0


class ConfirmationDialog(QDialog):
    def __init__(self, parent, order_id: int):
        super().__init__(parent)
        self.setWindowTitle("Потвърждение на поръчка")
        saved = models.get_order_confirmation(order_id)
        self.data = saved[1] if saved else pdf.order_confirmation_data(order_id)
        self.pdf_path = ""
        d = self.data
        self._loading = True

        form_widget = QWidget()
        form = QFormLayout(form_widget)

        self.lang_combo = QComboBox()
        for key, label in LANGUAGES.items():
            self.lang_combo.addItem(label, key)
        self.lang_combo.setCurrentIndex(max(0, self.lang_combo.findData(d["lang"])))
        self.lang_combo.currentIndexChanged.connect(self._lang_changed)
        form.addRow("Език:", self.lang_combo)

        self.order_number = QLineEdit(d["order_number"])
        # стари записани потвърждения нямат PO - взима се от поръчката
        self.client_po = QLineEdit(d.get("client_po") or
                                   (models.get_order(order_id)[0]["client_po"] or ""))
        self.client_po.setPlaceholderText("№ на поръчката при клиента (по избор)")
        self.order_date = QLineEdit(d["order_date"])
        self.confirm_date = QLineEdit(d["confirm_date"])
        self.deadline = QLineEdit(d["deadline"])
        self.deadline.setToolTip("Срок за изпълнение - дата или свободен текст "
                                 "(напр. „края на декември“); празно = не се показва.")
        form.addRow("Поръчка №:", self.order_number)
        form.addRow("PO № на клиента:", self.client_po)
        form.addRow("Дата на поръчката:", self.order_date)
        form.addRow("Дата на потвърждение:", self.confirm_date)
        form.addRow("Срок за изпълнение:", self.deadline)

        self.buyer_name = QLineEdit(d["buyer_name"])
        self.buyer_address = TwoLineEdit(d["buyer_address"])
        self.buyer_eik = QLineEdit(d["buyer_eik"])
        self.buyer_vat = QLineEdit(d["buyer_vat"])
        self.buyer_mol = QLineEdit(d["buyer_mol"])
        self.buyer_contact = QLineEdit(d["buyer_contact"].replace("\n", " / "))
        form.addRow(QLabel("<b>Клиент</b>"))
        form.addRow("Име:", self.buyer_name)
        form.addRow("Адрес:", self.buyer_address)
        form.addRow("ЕИК / ID №:", self.buyer_eik)
        form.addRow("ДДС №:", self.buyer_vat)
        form.addRow("МОЛ:", self.buyer_mol)
        form.addRow("Тел. / e-mail:", self.buyer_contact)

        # редове
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(
            ["Описание (BG)", "Description (EN)", "К-во", "Ед. цена"])
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(COL_BG, QHeaderView.Stretch)
        header.setSectionResizeMode(COL_EN, QHeaderView.Stretch)
        header.setSectionResizeMode(COL_QTY, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(COL_PRICE, QHeaderView.ResizeToContents)
        self.table.setWordWrap(True)
        set_multiline_columns(self.table, COL_BG, COL_EN)
        self.table.setMinimumHeight(190)
        for line in d["lines"]:
            self._add_row(line)
        self.table.cellChanged.connect(lambda *_: self._update_totals())

        add_btn = QPushButton("+ Ред")
        add_btn.clicked.connect(lambda _c=False: self._add_row(
            {"description": "", "description_en": "", "qty": 1, "unit_price": 0}))
        transport_btn = QPushButton("+ Транспорт")
        transport_btn.setToolTip("Добавя ред „Транспорт и застраховка“ - попълни цената му.")
        transport_btn.clicked.connect(lambda _c=False: self._add_row(
            {**pdf.TRANSPORT_LINE, "qty": 1, "unit_price": 0}))
        del_btn = QPushButton("Изтрий реда")
        del_btn.clicked.connect(self._delete_row)
        line_buttons = QHBoxLayout()
        for b in (add_btn, transport_btn, del_btn):
            line_buttons.addWidget(b)
        line_buttons.addStretch()

        # ДДС и валута
        self.currency = QComboBox()
        self.currency.addItems(CURRENCIES)
        self.currency.setCurrentText(d["currency"])
        self.regime = QComboBox()
        for code, (label, _rate, _bg, _en) in VAT_REGIMES.items():
            self.regime.addItem(label, code)
        self.regime.setCurrentIndex(max(0, self.regime.findData(d["vat_regime"])))
        self.regime.currentIndexChanged.connect(self._regime_changed)
        self.vat_rate = QDoubleSpinBox()
        self.vat_rate.setRange(0, 100)
        self.vat_rate.setDecimals(2)
        self.vat_rate.setSuffix(" %")
        self.vat_rate.setValue(d["vat_rate"])
        self.vat_rate.valueChanged.connect(lambda *_: self._update_totals())
        self.advance = QDoubleSpinBox()
        self.advance.setRange(0, 100)
        self.advance.setSuffix(" %")
        self.advance.setSpecialValueText("няма")
        self.advance.setValue(d["advance_percent"])
        self.advance.setToolTip("Авансово плащане за потвърждаване на поръчката "
                                "(както в проформата); „няма“ = не се показва.")
        self.currency.currentIndexChanged.connect(lambda *_: self._update_totals())
        form.addRow(QLabel("<b>Цени</b>"))
        form.addRow("Валута:", self.currency)
        form.addRow("ДДС режим:", self.regime)
        form.addRow("ДДС ставка:", self.vat_rate)
        form.addRow("Аванс:", self.advance)

        self.notes = QPlainTextEdit(d["notes"])
        self.notes.setFixedHeight(60)
        self.notes.setTabChangesFocus(True)

        self.totals = QLabel()
        self.totals.setAlignment(Qt.AlignRight)

        body = QWidget()
        body_layout = QVBoxLayout(body)
        body_layout.addWidget(form_widget)
        body_layout.addWidget(QLabel("<b>Позиции</b> (еднаквите огледала са един ред с бройка; "
                                     "цените са за 1 бр.)"))
        body_layout.addWidget(self.table)
        body_layout.addLayout(line_buttons)
        body_layout.addWidget(self.totals)
        hint = QLabel("Цените се запомнят в поръчката и се предлагат в проформата и фактурата "
                      "(и обратно - ако вече има цени, те са тук).")
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #555;")
        body_layout.addWidget(hint)
        body_layout.addWidget(QLabel("Забележка:"))
        body_layout.addWidget(self.notes)

        buttons = QDialogButtonBox()
        make_btn = buttons.addButton("Създай PDF", QDialogButtonBox.AcceptRole)
        make_btn.setDefault(True)
        buttons.addButton("Отказ", QDialogButtonBox.RejectRole)
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(scrollable(body))
        layout.addWidget(buttons)
        size_to_screen(self, 0.6, 0.9, max_width=1000)

        self._loading = False
        self._lang_changed()
        self._update_totals()

    # ----- редове -----
    def _add_row(self, line: dict) -> None:
        was = self._loading
        self._loading = True
        r = self.table.rowCount()
        self.table.insertRow(r)
        qty = line["qty"] or 0
        values = [line["description"] or "", line["description_en"] or "",
                  f"{qty:g}", f"{(line['unit_price'] or 0):.2f}"]
        for c, text in enumerate(values):
            item = QTableWidgetItem(text)
            if c >= COL_QTY:
                item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.table.setItem(r, c, item)
        self.table.resizeRowToContents(r)
        self._loading = was
        if not was:
            self._update_totals()

    def _delete_row(self) -> None:
        row = self.table.currentRow()
        if row >= 0:
            self.table.removeRow(row)
            self._update_totals()

    def _lines(self) -> list:
        lines = []
        for r in range(self.table.rowCount()):
            cell = lambda c: (self.table.item(r, c).text() if self.table.item(r, c) else "")
            lines.append({"description": cell(COL_BG).strip(),
                          "description_en": cell(COL_EN).strip(),
                          "qty": _number(cell(COL_QTY)),
                          "unit_price": _number(cell(COL_PRICE))})
        return lines

    # ----- реакции -----
    def _lang_changed(self) -> None:
        lang = self.lang_combo.currentData()
        self.table.setColumnHidden(COL_BG, lang == "en")
        self.table.setColumnHidden(COL_EN, lang == "bg")

    def _regime_changed(self) -> None:
        self.vat_rate.setValue(VAT_REGIMES[self.regime.currentData()][1])

    def _update_totals(self) -> None:
        if self._loading:
            return
        base = round(sum(l["qty"] * l["unit_price"] for l in self._lines()), 2)
        vat = round(base * self.vat_rate.value() / 100, 2)
        cur = self.currency.currentText()
        self.totals.setText(
            f"Данъчна основа: <b>{pdf.fmt_money(base)}</b> &nbsp; ДДС: <b>{pdf.fmt_money(vat)}</b>"
            f" &nbsp; Общо: <b>{pdf.fmt_money(base + vat)} {cur}</b>")

    # ----- запис -----
    def _accept(self) -> None:
        d = self.data
        d.update({
            "lang": self.lang_combo.currentData(),
            "order_number": self.order_number.text().strip(),
            "client_po": self.client_po.text().strip(),
            "order_date": self.order_date.text().strip(),
            "confirm_date": self.confirm_date.text().strip(),
            "deadline": self.deadline.text().strip(),
            "buyer_name": self.buyer_name.text().strip(),
            "buyer_address": self.buyer_address.text(),
            "buyer_eik": self.buyer_eik.text().strip(),
            "buyer_vat": self.buyer_vat.text().strip(),
            "buyer_mol": self.buyer_mol.text().strip(),
            "buyer_contact": self.buyer_contact.text().strip(),
            "currency": self.currency.currentText(),
            "vat_regime": self.regime.currentData(),
            "vat_rate": self.vat_rate.value(),
            "advance_percent": self.advance.value(),
            "lines": self._lines(),
            "notes": self.notes.toPlainText().strip(),
        })
        # цените остават към поръчката - предлагат се в проформата и фактурата
        models.save_order_prices(d["order_id"], models.prices_from_lines(
            {"currency": d["currency"], "vat_regime": d["vat_regime"], "vat_rate": d["vat_rate"],
             "advance_percent": d["advance_percent"]}, d["lines"]))
        models.save_order_confirmation(d["order_id"], d)
        self.pdf_path = pdf.save_order_confirmation_pdf(d)
        self.accept()

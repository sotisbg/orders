from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QDateEdit, QDialog, QDialogButtonBox,
    QDoubleSpinBox, QFormLayout, QGridLayout, QGroupBox, QHBoxLayout, QHeaderView,
    QLabel, QLineEdit, QMessageBox, QPlainTextEdit, QPushButton, QScrollArea, QSpinBox,
    QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget,
)

from app import models, origin, pdf, settings
from app.invoice_lines import apply_prices, mirror_lines, strip_customs_part
from app.statuses import is_refigure
from app.ui import hints
from app.ui import origin_dialog
from app.ui.widgets import TwoLineEdit, scrollable, set_multiline_columns, size_to_screen
from app.company import (
    CURRENCIES, DOC_TYPES, EXPORT_REASONS, INCOTERMS, INCOTERMS_BG, LANGUAGES,
    PAYMENT_METHODS, VAT_REGIMES, suggest_language,
    suggest_vat_regime,
)

LINE_COLS = ["Описание (BG)", "Description (EN)", "Мярка", "К-во", "Ед. цена",
             "Стойност", "HS код", "Произход"]
COL_DESC, COL_DESC_EN, COL_UNIT, COL_QTY, COL_PRICE, COL_AMOUNT, COL_HS, COL_ORIGIN = range(8)

TAX_DOC_TYPES = ("invoice", "credit_note", "debit_note")
ADVANCE_DEDUCTION_HS = ""  # редовете за приспадане на аванс нямат HS код
VARIANTS_ROLE = Qt.UserRole + 1


def _to_float(text) -> float:
    try:
        return float(str(text or "").replace(" ", "").replace(",", "."))
    except ValueError:
        return 0.0


def _iso(edit: QDateEdit) -> str:
    return edit.date().toString("yyyy-MM-dd")


def _qdate(iso: str) -> QDate:
    return QDate.fromString((iso or "")[:10], "yyyy-MM-dd")


CUSTOMS_REGIMES = ("export", "export_service")


class InvoiceDialog(QDialog):
    """Създаване/редакция на документ.

    invoice_id      - редакция на съществуващ документ
    doc_type        - вид на новия документ
    order_id        - нов документ по поръчка (клиент + огледала)
    source_id       - нов документ, копиран от друг (проформа -> фактура,
                      фактура -> кредитно известие и т.н.)
    advance         - авансова фактура по проформа source_id (един ред с
                      аванса); без него фактура от проформа приспада вече
                      издадените авансови фактури
    """

    def __init__(self, parent=None, invoice_id=None, doc_type="invoice",
                 order_id=None, source_id=None, advance=False):
        super().__init__(parent)
        self.invoice_id = invoice_id
        self.invoice_kind = "advance" if advance else ""
        self.related_id = None
        self.order_id = order_id
        self.refigure = False   # документът е по поръчка за рефигуриране (услуга)
        self.client_id = None
        self.cfg = models.get_settings()
        self._clients_by_name = {}
        self._loading = True
        self._loading_origin = False
        size_to_screen(self, 0.95, 0.9, 1150, 820)

        outer = QVBoxLayout(self)
        body = QWidget()
        layout = QVBoxLayout(body)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(self._build_header())
        layout.addWidget(self._build_buyer_and_vat())

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_lines_tab(), "Редове")
        export_scroll = QScrollArea()
        export_scroll.setWidgetResizable(True)
        export_scroll.setFrameShape(QScrollArea.NoFrame)
        export_scroll.setWidget(self._build_export_tab())
        self.export_tab_index = self.tabs.addTab(export_scroll, "Износ / Commercial Invoice")
        layout.addWidget(self.tabs, 1)
        # горната част в плъзгач - на малък екран сумите и бутоните остават видими
        self.tabs.setMinimumHeight(220)
        outer.addWidget(scrollable(body), 1)
        layout = outer

        self.totals_label = QLabel()
        self.totals_label.setAlignment(Qt.AlignRight)
        self.totals_label.setStyleSheet("font-size: 13px;")
        layout.addWidget(self.totals_label)

        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        self.save_pdf_btn = buttons.addButton("Запази и направи PDF", QDialogButtonBox.AcceptRole)
        buttons.button(QDialogButtonBox.Save).clicked.connect(lambda: self.save(make_pdf=False))
        self.save_pdf_btn.clicked.connect(lambda: self.save(make_pdf=True))
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        hints.apply(self, hints.INVOICE_FIELDS)
        hints.apply_to(self.buyer, hints.INVOICE_BUYER)
        hints.apply_header(self.lines_table, hints.INVOICE_LINE_COLUMNS)

        if invoice_id is not None:
            inv, lines = models.get_invoice(invoice_id)
            self._load_invoice(inv, lines, keep_identity=True)
        elif source_id is not None:
            inv, lines = models.get_invoice(source_id)
            self._load_invoice(inv, lines, keep_identity=False)
            self._set_new_doc_type(doc_type)
            self.related_id = source_id
            if doc_type in ("credit_note", "debit_note"):
                self.related_edit.setText(inv["number"])
            if inv["doc_type"] == "proforma" and doc_type == "invoice":
                if advance:
                    self._make_advance_lines(inv, lines)
                else:
                    self._add_advance_deductions(proforma_id=source_id, order_id=inv["order_id"])
        else:
            self._set_new_doc_type(doc_type)
            self.currency_combo.setCurrentText(self.cfg.get("default_currency") or "EUR")
            self.incoterms_combo.setCurrentText(self.cfg.get("default_incoterms") or "")
            self._on_regime_changed()
            if order_id is not None:
                self._load_order(order_id)
        self._on_currency_changed(self.currency_combo.currentText())
        self._loading = False
        if invoice_id is None:
            self._suggest_origin()
        self._update_title()
        self.recalc()

    # ---------- изграждане ----------

    def _build_header(self):
        grid = QGridLayout()
        self.type_combo = QComboBox()
        for code, (bg, _en) in DOC_TYPES.items():
            self.type_combo.addItem(bg, code)
        self.type_combo.currentIndexChanged.connect(self._on_type_changed)
        self.number_edit = QLineEdit()
        self.lang_combo = QComboBox()
        for code, label in LANGUAGES.items():
            self.lang_combo.addItem(label, code)
        self.currency_combo = QComboBox()
        self.currency_combo.addItems(CURRENCIES)
        self.currency_combo.currentTextChanged.connect(self._on_currency_changed)
        self.rate_spin = QDoubleSpinBox()
        self.rate_spin.setDecimals(5)
        self.rate_spin.setRange(0, 1000)
        self.rate_spin.setPrefix("1 = ")
        self.rate_spin.setSuffix(" EUR")
        self.rate_spin.setToolTip("Курс на ЕЦБ/БНБ към датата на данъчното събитие")

        self.issue_date = QDateEdit(QDate.currentDate(), calendarPopup=True)
        self.tax_date = QDateEdit(QDate.currentDate(), calendarPopup=True)
        self.due_date = QDateEdit(calendarPopup=True)
        for e in (self.issue_date, self.tax_date, self.due_date):
            e.setDisplayFormat("dd.MM.yyyy")
        self.due_none = QCheckBox("без")
        self.due_none.toggled.connect(self.due_date.setDisabled)
        self.issue_date.dateChanged.connect(self._on_issue_date_changed)

        self.order_edit = QLineEdit()
        self.order_edit.setPlaceholderText("№ на поръчка (по избор)")
        self.related_edit = QLineEdit()
        self.related_edit.setPlaceholderText("№ на фактурата")
        self.related_label = QLabel("Към фактура №:")
        self.payment_combo = QComboBox()
        self.payment_combo.addItem("", "")
        for code, (bg, _en) in PAYMENT_METHODS.items():
            self.payment_combo.addItem(bg, code)

        # авансово плащане - само при проформа
        self.advance_check = QCheckBox("Авансово плащане")
        self.advance_spin = QSpinBox()
        self.advance_spin.setRange(1, 100)
        self.advance_spin.setValue(50)
        self.advance_spin.setSuffix(" %")
        self.advance_spin.setEnabled(False)
        self.advance_check.toggled.connect(self.advance_spin.setEnabled)
        self.advance_check.toggled.connect(self.recalc)
        self.advance_spin.valueChanged.connect(self.recalc)
        self.advance_label = QLabel("Аванс:")
        self.advance_box = QWidget()
        advance_row = QHBoxLayout(self.advance_box)
        advance_row.setContentsMargins(0, 0, 0, 0)
        advance_row.addWidget(self.advance_check)
        advance_row.addWidget(self.advance_spin)
        advance_row.addWidget(QLabel("от стойността, остатъкът - преди изпращане"))
        advance_row.addStretch()

        # проформа: по желание колони "HS код" и "Произход" в PDF (напр. когато
        # клиентът иска да подготви вноса); фактурата не ги показва
        self.show_hs_check = QCheckBox("HS код")
        self.show_origin_check = QCheckBox("Произход")
        for check in (self.show_hs_check, self.show_origin_check):
            check.setToolTip("Отделна колона в проформата (стойностите са от колоните "
                             "„HS код“ и „Произход“ в редовете)")
        # с HS кода описанието на огледалата е пълното (както при износ)
        self.show_hs_check.toggled.connect(self._apply_customs_descriptions)
        self.customs_label = QLabel("В проформата:")
        self.customs_box = QWidget()
        customs_row = QHBoxLayout(self.customs_box)
        customs_row.setContentsMargins(0, 0, 0, 0)
        customs_row.addWidget(self.show_hs_check)
        customs_row.addWidget(self.show_origin_check)
        customs_row.addStretch()

        due_row = QHBoxLayout()
        due_row.addWidget(self.due_date)
        due_row.addWidget(self.due_none)
        cur_row = QHBoxLayout()
        cur_row.addWidget(self.currency_combo)
        cur_row.addWidget(self.rate_spin)

        cells = [
            ("Вид документ:", self.type_combo), ("Номер:", self.number_edit),
            ("Език:", self.lang_combo), ("Валута / курс:", cur_row),
            ("Дата на издаване:", self.issue_date), ("Дата на дан. събитие:", self.tax_date),
            ("Срок за плащане:", due_row), ("Начин на плащане:", self.payment_combo),
            ("Поръчка №:", self.order_edit), (self.related_label, self.related_edit),
            (self.advance_label, self.advance_box), (self.customs_label, self.customs_box),
        ]
        for i, (label, widget) in enumerate(cells):
            row, col = divmod(i, 2)
            grid.addWidget(label if isinstance(label, QLabel) else QLabel(label), row, col * 2)
            if isinstance(widget, QHBoxLayout):
                grid.addLayout(widget, row, col * 2 + 1)
            else:
                grid.addWidget(widget, row, col * 2 + 1)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(3, 1)
        return grid

    def _build_buyer_and_vat(self):
        box = QWidget()
        row = QHBoxLayout(box)
        row.setContentsMargins(0, 0, 0, 0)

        buyer = QGroupBox("Получател")
        grid = QGridLayout(buyer)
        grid.setVerticalSpacing(4)
        self.client_combo = QComboBox()
        self.client_combo.setEditable(True)
        self.client_combo.addItem("")
        for entry in models.list_clients():
            c = entry["client"]
            self.client_combo.addItem(c["name"])
            self._clients_by_name[c["name"]] = c
        self.client_combo.activated.connect(self._on_client_picked)
        grid.addWidget(QLabel("Клиент:"), 0, 0)
        grid.addWidget(self.client_combo, 0, 1, 1, 3)
        self.buyer = {}
        for i, (key, label) in enumerate((
                ("buyer_name", "Име на док.:"), ("buyer_country", "Държава:"),
                ("buyer_address", "Адрес:"), ("buyer_city", "Град, п. код:"),
                ("buyer_vat", "ДДС №:"), ("buyer_eik", "ЕИК / ID №:"),
                ("buyer_mol", "МОЛ:"), ("buyer_contact", "Контакт:"))):
            edit = TwoLineEdit() if key == "buyer_address" else QLineEdit()
            self.buyer[key] = edit
            row_i, col = divmod(i, 2)
            grid.addWidget(QLabel(label), row_i + 1, col * 2,
                           Qt.AlignTop if key == "buyer_address" else Qt.Alignment())
            grid.addWidget(edit, row_i + 1, col * 2 + 1)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(3, 1)
        self.buyer["buyer_country"].editingFinished.connect(self._suggest_origin)
        row.addWidget(buyer, 3)

        vat = QGroupBox("ДДС")
        form = QFormLayout(vat)
        self.regime_combo = QComboBox()
        for code, (label, *_rest) in VAT_REGIMES.items():
            self.regime_combo.addItem(label, code)
        self.regime_combo.currentIndexChanged.connect(self._on_regime_changed)
        self.vat_rate_spin = QDoubleSpinBox()
        self.vat_rate_spin.setRange(0, 100)
        self.vat_rate_spin.setDecimals(1)
        self.vat_rate_spin.setSuffix(" %")
        self.vat_rate_spin.valueChanged.connect(self.recalc)
        self.vat_reason_edit = QLineEdit()
        self.vat_reason_edit.setPlaceholderText("основание при ДДС 0%")
        suggest_btn = QPushButton("Предложи по държавата на клиента")
        suggest_btn.clicked.connect(self._suggest_regime)
        form.addRow("Режим:", self.regime_combo)
        form.addRow("Ставка:", self.vat_rate_spin)
        form.addRow("Основание:", self.vat_reason_edit)
        form.addRow("", suggest_btn)
        self.notes_edit = QPlainTextEdit()
        self.notes_edit.setFixedHeight(44)
        form.addRow("Забележка:", self.notes_edit)
        row.addWidget(vat, 2)
        return box

    def _build_lines_tab(self):
        w = QWidget()
        layout = QVBoxLayout(w)
        self.lines_table = QTableWidget(0, len(LINE_COLS))
        self.lines_table.setHorizontalHeaderLabels(LINE_COLS)
        self.lines_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        header = self.lines_table.horizontalHeader()
        header.setSectionResizeMode(COL_DESC, QHeaderView.Stretch)
        header.setSectionResizeMode(COL_DESC_EN, QHeaderView.Stretch)
        self.lines_table.itemChanged.connect(self._on_line_changed)
        # дългото описание остава на един ред (както досега), а изричните
        # нови редове (Enter в клетката) разтягат реда
        self.lines_table.setWordWrap(False)
        set_multiline_columns(self.lines_table, COL_DESC, COL_DESC_EN)
        self.lines_table.setMinimumHeight(110)
        layout.addWidget(self.lines_table)

        btns = QHBoxLayout()
        add_btn = QPushButton("+ Ред")
        add_btn.clicked.connect(lambda _c=False: self.add_line())
        mirrors_btn = QPushButton("Добави огледалата от поръчката")
        mirrors_btn.clicked.connect(self._add_order_mirrors)
        shipping_btn = QPushButton("+ Доставка")
        shipping_btn.clicked.connect(lambda _c=False: self.add_line({
            "description": "Транспорт и застраховка", "description_en": "Shipping and insurance",
            "unit": "услуга", "qty": 1, "unit_price": 0}))
        del_btn = QPushButton("Премахни избрания ред")
        del_btn.clicked.connect(self._remove_line)
        for b in (add_btn, mirrors_btn, shipping_btn, del_btn):
            btns.addWidget(b)
        btns.addStretch()
        layout.addLayout(btns)
        return w

    def _build_export_tab(self):
        w = QWidget()
        form = QFormLayout(w)
        form.addRow(QLabel("Попълва се при изпращане извън ЕС - използва се за "
                           "Commercial Invoice, която върви с пратката към митницата."))
        self.ship_to_edit = QPlainTextEdit()
        self.ship_to_edit.setFixedHeight(55)
        self.ship_to_edit.setPlaceholderText("Адрес за доставка, ако е различен от адреса на купувача")
        form.addRow("Доставка до:", self.ship_to_edit)
        inc_row = QHBoxLayout()
        self.incoterms_combo = QComboBox()
        self.incoterms_combo.addItems([""] + INCOTERMS)
        self.incoterms_place = QLineEdit()
        self.incoterms_place.setPlaceholderText("място, напр. град на получателя")
        inc_row.addWidget(self.incoterms_combo)
        inc_row.addWidget(self.incoterms_place)
        form.addRow("Условия на доставка\n(Incoterms 2020):", inc_row)
        incoterms_hint = QLabel()
        incoterms_hint.setWordWrap(True)
        incoterms_hint.setStyleSheet("color: #555;")
        self.incoterms_combo.currentTextChanged.connect(
            lambda code: incoterms_hint.setText(INCOTERMS_BG.get(code, "")))
        form.addRow("", incoterms_hint)
        self.transport_edit = QLineEdit()
        self.transport_edit.setPlaceholderText("напр. DHL Express, FedEx, Български пощи")
        form.addRow("Превозвач:", self.transport_edit)
        self.tracking_edit = QLineEdit()
        form.addRow("Товарителница / AWB №:", self.tracking_edit)
        self.packages_spin = QSpinBox()
        self.packages_spin.setRange(0, 999)
        form.addRow("Брой пакети:", self.packages_spin)
        weights = QHBoxLayout()
        self.gross_spin = QDoubleSpinBox()
        self.net_spin = QDoubleSpinBox()
        for s in (self.gross_spin, self.net_spin):
            s.setRange(0, 9999)
            s.setDecimals(2)
            s.setSuffix(" кг")
        weights.addWidget(QLabel("бруто"))
        weights.addWidget(self.gross_spin)
        weights.addWidget(QLabel("нето"))
        weights.addWidget(self.net_spin)
        weights.addStretch()
        form.addRow("Тегло:", weights)
        self.dimensions_edit = QLineEdit()
        self.dimensions_edit.setPlaceholderText("напр. 40x40x25 cm")
        form.addRow("Размери на пакета:", self.dimensions_edit)
        self.reason_combo = QComboBox()
        self.reason_combo.setEditable(True)
        self.reason_combo.addItems(EXPORT_REASONS)
        form.addRow("Причина за износа:", self.reason_combo)
        # декларация за преференциален произход - според споразумението с държавата
        self.origin_combo = QComboBox()
        origin_dialog.fill_country_combo(self.origin_combo)
        self.origin_combo.currentIndexChanged.connect(self._on_origin_agreement_changed)
        form.addRow("Декларация за\nпроизход -\nдържава:", self.origin_combo)
        self.origin_note = QLabel()
        self.origin_note.setWordWrap(True)
        self.origin_note.setStyleSheet("color: #555;")
        form.addRow("", self.origin_note)
        self.origin_criteria_edit = QLineEdit("C1")
        self.origin_criteria_edit.setMaximumWidth(80)
        self.origin_criteria_label = QLabel("Критерий за\nпроизход:")
        form.addRow(self.origin_criteria_label, self.origin_criteria_edit)
        self.origin_edit = QPlainTextEdit()
        self.origin_edit.setFixedHeight(70)
        form.addRow("Текст:", self.origin_edit)
        hint = QLabel("Декларацията намалява митото в държави със споразумение с ЕС. До 6000 EUR "
                      "може да я направи всеки износител; над тази сума е нужен номер на одобрен "
                      "износител (Корея, PEM) или REX номер (Великобритания, Япония, Канада, Меркосур) - "
                      "въвеждат се в Настройки → Митници. За ЕС и държави без споразумение (САЩ, Китай…) "
                      "декларация не е нужна, но при желание на клиента може да се издаде - "
                      "за непреференциален произход.")
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #777;")
        form.addRow("", hint)
        btns = QHBoxLayout()
        ci_btn = QPushButton("Запази и направи Commercial Invoice PDF")
        ci_btn.clicked.connect(lambda: self.save(make_pdf=True, kind="commercial"))
        self.origin_pdf_btn = QPushButton("Запази и направи Декларация за произход PDF")
        self.origin_pdf_btn.clicked.connect(lambda: self.save(make_pdf=True, kind="origin"))
        btns.addWidget(ci_btn)
        btns.addWidget(self.origin_pdf_btn)
        btns.addStretch()
        form.addRow("", btns)
        self._on_origin_agreement_changed()
        return w

    # ---------- зареждане ----------

    def _set_new_doc_type(self, doc_type):
        self.type_combo.setCurrentIndex(self.type_combo.findData(doc_type))
        self.number_edit.setText(models.next_invoice_number(doc_type))
        self.issue_date.setDate(QDate.currentDate())
        self.tax_date.setDate(QDate.currentDate())
        self._set_default_due()
        self._on_type_changed()

    def _set_default_due(self):
        try:
            days = int(self.cfg.get("payment_terms_days") or 0)
        except ValueError:
            days = 0
        self.due_date.setDate(self.issue_date.date().addDays(days))
        self.due_none.setChecked(False)

    def _load_order(self, order_id):
        order, mirrors = models.get_order(order_id)
        self.refigure = is_refigure(order["order_type"])
        if self.refigure:
            self.reason_combo.setCurrentText("Repair / return")
        self.order_edit.setText(order["order_number"])
        client = models.get_client(order["client_id"])
        self.client_combo.setCurrentText(client["name"])
        self._fill_buyer_from_client(client)
        # цените, въведени в потвърждението/друг документ към поръчката
        lines = apply_prices(mirror_lines(mirrors, self.cfg, self._customs(), self.refigure),
                             models.order_prices(order_id))
        for line in lines:
            self.add_line(line)
        self.payment_combo.setCurrentIndex(self.payment_combo.findData("bank"))
        if self.type_combo.currentData() == "invoice":
            self._add_advance_deductions(order_id=order_id)

    def _make_advance_lines(self, proforma, lines):
        """Авансова фактура: вместо редовете на проформата - един ред с аванса
        (основата без ДДС x процента; ДДС се начислява отгоре)."""
        percent = proforma["advance_percent"] or 50
        base = models.invoice_totals(proforma, lines)["base"]
        self.lines_table.setRowCount(0)
        date_text = pdf.fmt_date(proforma["issue_date"])
        self.add_line({
            "description": f"Авансово плащане {pdf.fmt_qty(percent)}% по проформа фактура "
                           f"№ {proforma['number']} от {date_text}",
            "description_en": f"Advance payment {pdf.fmt_qty(percent)}% under proforma invoice "
                              f"No {proforma['number']} dated {date_text}",
            "unit": "", "qty": 1, "unit_price": round(base * percent / 100, 2),
            "hs_code": ADVANCE_DEDUCTION_HS, "origin": "",
        })

    def _add_advance_deductions(self, proforma_id=None, order_id=None):
        """Окончателна фактура: приспада авансовите фактури с отрицателен ред."""
        for entry in models.advance_invoices(proforma_id, order_id, self.invoice_id):
            adv = entry["invoice"]
            date_text = pdf.fmt_date(adv["issue_date"])
            number = adv["number"]
            self.add_line({
                "description": f"Приспадане на аванс по фактура № {number} от {date_text}",
                "description_en": f"Less advance payment, invoice No {number} dated {date_text}",
                "unit": "", "qty": 1, "unit_price": -entry["base"],
                "hs_code": ADVANCE_DEDUCTION_HS, "origin": "",
            })

    def _load_invoice(self, inv, lines, keep_identity):
        self.type_combo.setCurrentIndex(self.type_combo.findData(inv["doc_type"]))
        if keep_identity:
            self.invoice_kind = inv["invoice_kind"] or ""
            self.number_edit.setText(inv["number"])
            self.issue_date.setDate(_qdate(inv["issue_date"]))
            self.tax_date.setDate(_qdate(inv["tax_date"] or inv["issue_date"]))
            if inv["due_date"]:
                self.due_date.setDate(_qdate(inv["due_date"]))
            else:
                self.due_none.setChecked(True)
            self.related_id = inv["related_id"]
            self.related_edit.setText(inv["related_number"] or "")
        self.order_id = inv["order_id"]
        if inv["order_id"] is not None:
            order, _m = models.get_order(inv["order_id"])
            self.refigure = order is not None and is_refigure(order["order_type"])
        self.order_edit.setText(inv["order_number"] or "")
        self.client_id = inv["client_id"]
        self.client_combo.setCurrentText(inv["buyer_name"] or "")
        for key, edit in self.buyer.items():
            edit.setText(inv[key] or "")
        self.lang_combo.setCurrentIndex(max(0, self.lang_combo.findData(inv["language"])))
        self.currency_combo.setCurrentText(inv["currency"] or "EUR")
        self.rate_spin.setValue(inv["exchange_rate"] or 1)
        self.regime_combo.blockSignals(True)
        self.regime_combo.setCurrentIndex(max(0, self.regime_combo.findData(inv["vat_regime"])))
        self.regime_combo.blockSignals(False)
        self.vat_rate_spin.setValue(inv["vat_rate"] or 0)
        self.vat_reason_edit.setText(inv["vat_reason"] or "")
        self.payment_combo.setCurrentIndex(max(0, self.payment_combo.findData(inv["payment_method"] or "")))
        self.notes_edit.setPlainText(inv["notes"] or "")
        self.ship_to_edit.setPlainText(inv["ship_to"] or "")
        self.incoterms_combo.setCurrentText(inv["incoterms"] or "")
        self.incoterms_place.setText(inv["incoterms_place"] or "")
        self.transport_edit.setText(inv["transport"] or "")
        self.tracking_edit.setText(inv["tracking"] or "")
        self.packages_spin.setValue(inv["packages"] or 0)
        self.gross_spin.setValue(inv["gross_kg"] or 0)
        self.net_spin.setValue(inv["net_kg"] or 0)
        self.dimensions_edit.setText(inv["dimensions"] or "")
        self.reason_combo.setCurrentText(inv["export_reason"] or EXPORT_REASONS[0])
        if inv["doc_type"] == "proforma" and inv["advance_percent"]:
            self.advance_check.setChecked(True)
            self.advance_spin.setValue(int(inv["advance_percent"]))
        if inv["doc_type"] == "proforma":
            self.show_hs_check.setChecked(bool(inv["show_hs_code"]))
            self.show_origin_check.setChecked(bool(inv["show_origin"]))
        self._loading_origin = True
        code = origin.effective_code(inv)
        if code:
            origin_dialog.select_country(self.origin_combo, inv["buyer_country"], code)
        else:
            self.origin_combo.setCurrentIndex(0)   # документът е без декларация
        self._loading_origin = False
        self.origin_edit.setPlainText(inv["origin_declaration"] or "")
        if inv["origin_criteria"]:
            self.origin_criteria_edit.setText(inv["origin_criteria"])
        for line in lines:
            self.add_line(dict(line))
        self.type_combo.setEnabled(not keep_identity)
        self._on_type_changed()

    def _fill_buyer_from_client(self, client):
        self.client_id = client["id"]
        mapping = {"buyer_name": "name", "buyer_address": "address", "buyer_city": "city",
                   "buyer_country": "country", "buyer_vat": "vat_number", "buyer_eik": "eik",
                   "buyer_mol": "mol"}
        for key, col in mapping.items():
            self.buyer[key].setText(client[col] or "")
        contact = " / ".join(x for x in (client["email"], client["phone"]) if x)
        self.buyer["buyer_contact"].setText(contact or client["contact"] or "")
        self.lang_combo.setCurrentIndex(self.lang_combo.findData(suggest_language(client["country"])))
        self._suggest_regime()
        self._suggest_origin()

    # ---------- реакции ----------

    def _on_client_picked(self, _index):
        client = self._clients_by_name.get(self.client_combo.currentText())
        if client:
            self._fill_buyer_from_client(models.get_client(client["id"]))

    def _suggest_regime(self):
        code = suggest_vat_regime(self.buyer["buyer_country"].text(), self.buyer["buyer_vat"].text(),
                                  self.refigure)
        self.regime_combo.setCurrentIndex(self.regime_combo.findData(code))
        self._on_regime_changed()

    def _on_regime_changed(self, *_):
        code = self.regime_combo.currentData()
        _label, rate, reason, _en = VAT_REGIMES[code]
        if code in ("domestic", "eu_b2c"):
            try:
                rate = float(self.cfg.get("default_vat_rate") or rate)
            except ValueError:
                pass
        if code != "other":
            self.vat_rate_spin.setValue(rate)
            self.vat_reason_edit.setText(reason)
        self._apply_customs_descriptions()
        self.recalc()

    def _on_type_changed(self, *_):
        doc_type = self.type_combo.currentData()
        is_note = doc_type in ("credit_note", "debit_note")
        self.related_label.setVisible(is_note)
        self.related_edit.setVisible(is_note)
        is_proforma = doc_type == "proforma"
        self.tax_date.setEnabled(not is_proforma)
        # проформата не върви с пратката - митническите данни са излишни там
        self.tabs.setTabVisible(self.export_tab_index, not is_proforma)
        self.advance_label.setVisible(is_proforma)
        self.advance_box.setVisible(is_proforma)
        self.customs_label.setVisible(is_proforma)
        self.customs_box.setVisible(is_proforma)
        if self.type_combo.isEnabled() and not self._loading:
            self.number_edit.setText(models.next_invoice_number(doc_type))
        self._apply_customs_descriptions()
        self._update_title()

    def _on_currency_changed(self, currency):
        self.rate_spin.setEnabled(currency != "EUR")
        if currency == "EUR":
            self.rate_spin.setValue(1)
        if hasattr(self, "totals_label"):
            self.recalc()

    def _on_issue_date_changed(self, date):
        if self._loading:
            return
        self.tax_date.setDate(date)
        if not self.due_none.isChecked():
            self._set_default_due()

    def _on_origin_agreement_changed(self, *_):
        code = self.origin_combo.currentData() or ""
        a = origin.agreement(code)
        note = origin_dialog.country_note(self.origin_combo)
        self.origin_note.setText(note)
        self.origin_note.setVisible(bool(note))
        criteria = bool(a.get("criteria"))
        self.origin_criteria_label.setVisible(criteria)
        self.origin_criteria_edit.setVisible(criteria)
        has_text = code in origin.DECLARATION_CODES
        self.origin_edit.setEnabled(has_text)
        self.origin_pdf_btn.setEnabled(has_text)
        if self._loading_origin:
            return
        # при смяна на споразумението - неговият предписан текст
        self.origin_edit.setPlainText(origin.declaration_text(code, self.cfg) if has_text else "")

    def _suggest_origin(self):
        """Споразумението по държавата на получателя (само ако още не е избрано)."""
        if self._loading or self.origin_combo.currentIndex() > 0:
            return
        origin_dialog.select_country(self.origin_combo, self.buyer["buyer_country"].text(),
                                     optional=False)

    def _update_title(self):
        bg, _en = DOC_TYPES[self.type_combo.currentData()]
        if self.invoice_kind == "advance":
            bg += " (авансова)"
        self.setWindowTitle(f"{bg} № {self.number_edit.text()}")

    def _customs(self) -> bool:
        """Документът е за износ/митница - описанието е пълно (с материала,
        "оптически обработено, немонтирано"), нужно за HS кода."""
        return (self.regime_combo.currentData() in CUSTOMS_REGIMES
                or self.type_combo.currentData() == "commercial"
                or (self.type_combo.currentData() == "proforma"
                    and self.show_hs_check.isChecked()))

    def _apply_customs_descriptions(self):
        """При смяна на режима сменя описанията на огледалата между пълния
        (износ) и краткия вариант. Ръчно редактирани описания не се пипат."""
        if self._loading or not hasattr(self, "lines_table"):
            return
        target, other = ("full", "short") if self._customs() else ("short", "full")
        t = self.lines_table
        t.blockSignals(True)
        for r in range(t.rowCount()):
            desc, desc_en = t.item(r, COL_DESC), t.item(r, COL_DESC_EN)
            if desc is None or desc_en is None:
                continue
            current = (desc.text(), desc_en.text())
            variants = desc.data(VARIANTS_ROLE)
            if variants:
                if current == tuple(variants[other]):
                    desc.setText(variants[target][0])
                    desc_en.setText(variants[target][1])
            elif target == "short":
                desc.setText(strip_customs_part(current[0]))
                desc_en.setText(strip_customs_part(current[1]))
        t.blockSignals(False)
        t.resizeRowsToContents()

    # ---------- редове ----------

    def add_line(self, line=None):
        line = line or {"unit": "бр.", "qty": 1, "unit_price": 0,
                        "hs_code": self.cfg.get("hs_code", ""), "origin": self.cfg.get("origin", "BG")}
        self.lines_table.blockSignals(True)
        row = self.lines_table.rowCount()
        self.lines_table.insertRow(row)
        values = {
            COL_DESC: line.get("description") or "", COL_DESC_EN: line.get("description_en") or "",
            COL_UNIT: line.get("unit") or "", COL_QTY: pdf.fmt_qty(line.get("qty") or 0),
            COL_PRICE: f'{line.get("unit_price") or 0:.2f}', COL_AMOUNT: "",
            COL_HS: line.get("hs_code") or "", COL_ORIGIN: line.get("origin") or "",
        }
        for col, val in values.items():
            item = QTableWidgetItem(val)
            if col in (COL_QTY, COL_PRICE, COL_AMOUNT):
                item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            if col == COL_AMOUNT:
                item.setFlags(item.flags() & ~Qt.ItemIsEditable)
            if col == COL_DESC:
                item.setData(Qt.UserRole, line.get("mirror_id"))
                item.setData(VARIANTS_ROLE, line.get("variants"))
            self.lines_table.setItem(row, col, item)
        self.lines_table.blockSignals(False)
        self.lines_table.resizeRowToContents(row)
        self.recalc()

    def _remove_line(self):
        row = self.lines_table.currentRow()
        if row >= 0:
            self.lines_table.removeRow(row)
            self.recalc()

    def _add_order_mirrors(self):
        order_id = self._resolve_order_id()
        if order_id is None:
            QMessageBox.information(self, "Няма поръчка", "Въведете валиден № на поръчка.")
            return
        order, mirrors = models.get_order(order_id)
        for line in apply_prices(
                mirror_lines(mirrors, self.cfg, self._customs(), is_refigure(order["order_type"])),
                models.order_prices(order_id), extras=False):
            self.add_line(line)

    def _on_line_changed(self, item):
        if item.column() == COL_PRICE and item.text().strip():
            # цената винаги с две цифри след точката: 500 -> 500.00
            text = f"{_to_float(item.text()):.2f}"
            if text != item.text():
                self.lines_table.blockSignals(True)
                item.setText(text)
                self.lines_table.blockSignals(False)
        self.recalc()

    def collect_lines(self):
        lines = []
        t = self.lines_table
        for r in range(t.rowCount()):
            text = lambda c: (t.item(r, c).text().strip() if t.item(r, c) else "")
            if not (text(COL_DESC) or text(COL_DESC_EN)):
                continue
            lines.append({
                "description": text(COL_DESC), "description_en": text(COL_DESC_EN),
                "unit": text(COL_UNIT), "qty": _to_float(text(COL_QTY)),
                "unit_price": _to_float(text(COL_PRICE)),
                "hs_code": text(COL_HS), "origin": text(COL_ORIGIN),
                "mirror_id": t.item(r, COL_DESC).data(Qt.UserRole),
            })
        return lines

    def _set_row_tooltip(self, r, qty, price, amount):
        t = self.lines_table
        text = lambda c: t.item(r, c).text().strip() if t.item(r, c) else ""
        parts = [p for p in (text(COL_DESC), text(COL_DESC_EN)) if p]
        parts.append(f"{pdf.fmt_qty(qty)} {text(COL_UNIT)} × {pdf.fmt_money(price)} = {pdf.fmt_money(amount)}")
        extra = ", ".join(p for p in (f"HS {text(COL_HS)}" if text(COL_HS) else "",
                                      f"произход {text(COL_ORIGIN)}" if text(COL_ORIGIN) else "") if p)
        if extra:
            parts.append(extra)
        tip = "\n".join(parts)
        for c in range(t.columnCount()):
            if t.item(r, c):
                t.item(r, c).setToolTip(tip)

    def recalc(self, *_):
        t = self.lines_table
        t.blockSignals(True)
        base = 0.0
        for r in range(t.rowCount()):
            qty = _to_float(t.item(r, COL_QTY).text() if t.item(r, COL_QTY) else 0)
            price = _to_float(t.item(r, COL_PRICE).text() if t.item(r, COL_PRICE) else 0)
            amount = round(qty * price, 2)
            base += amount
            if t.item(r, COL_AMOUNT):
                t.item(r, COL_AMOUNT).setText(pdf.fmt_money(amount))
            self._set_row_tooltip(r, qty, price, amount)
        t.blockSignals(False)
        base = round(base, 2)
        vat = round(base * self.vat_rate_spin.value() / 100, 2)
        cur = self.currency_combo.currentText() or "EUR"
        text = (f"Данъчна основа: <b>{pdf.fmt_money(base)}</b> &nbsp; ДДС: <b>{pdf.fmt_money(vat)}</b>"
                f" &nbsp; Общо: <b>{pdf.fmt_money(base + vat)} {cur}</b>")
        percent = self._advance_percent()
        if percent:
            text += (f" &nbsp; | &nbsp; Аванс {percent}%: "
                     f"<b>{pdf.fmt_money(round((base + vat) * percent / 100, 2))} {cur}</b>")
        self.totals_label.setText(text)
        return base + vat

    def _advance_percent(self) -> int:
        if self.type_combo.currentData() != "proforma" or not self.advance_check.isChecked():
            return 0
        return self.advance_spin.value()

    # ---------- запис ----------

    def _resolve_order_id(self):
        number = self.order_edit.text().strip()
        if not number:
            return None
        return models.find_order_by_number(number)

    def _resolve_related_id(self):
        doc_type = self.type_combo.currentData()
        if doc_type not in ("credit_note", "debit_note"):
            return self.related_id
        number = self.related_edit.text().strip()
        if not number:
            return None
        for entry in models.list_invoices(doc_types=["invoice"]):
            if entry["invoice"]["number"].lstrip("0") == number.lstrip("0"):
                return entry["invoice"]["id"]
        return False

    def save(self, make_pdf=False, kind="invoice"):
        doc_type = self.type_combo.currentData()
        number = self.number_edit.text().strip()
        lines = self.collect_lines()
        if not number:
            QMessageBox.warning(self, "Липсва номер", "Въведете номер на документа.")
            return
        if doc_type in TAX_DOC_TYPES and not number.isdigit():
            QMessageBox.warning(self, "Невалиден номер", "Номерът на фактурата трябва да е само цифри.")
            return
        if doc_type in TAX_DOC_TYPES:
            number = number.zfill(10)
        if models.invoice_number_taken(doc_type, number, self.invoice_id):
            QMessageBox.warning(self, "Зает номер", f"Вече има документ с № {number}.")
            return
        if not self.buyer["buyer_name"].text().strip():
            QMessageBox.warning(self, "Липсва получател", "Въведете име на получателя.")
            return
        if not lines:
            QMessageBox.warning(self, "Няма редове", "Добавете поне един ред.")
            return
        order_id = self._resolve_order_id()
        if self.order_edit.text().strip() and order_id is None:
            QMessageBox.warning(self, "Няма такава поръчка",
                                f"Не е намерена поръчка № {self.order_edit.text().strip()}.")
            return
        related_id = self._resolve_related_id()
        if related_id is False or (doc_type in ("credit_note", "debit_note") and not related_id):
            QMessageBox.warning(self, "Към коя фактура?",
                                "Известието трябва да сочи към съществуваща фактура.")
            return
        regime = self.regime_combo.currentData()
        if regime in ("eu_b2b", "eu_b2b_service") and not self.buyer["buyer_vat"].text().strip():
            QMessageBox.warning(self, "Липсва ДДС №",
                                "Вътреобщностната доставка изисква ДДС № на купувача.")
            return
        currency = self.currency_combo.currentText()
        if currency != "EUR" and doc_type in TAX_DOC_TYPES and self.rate_spin.value() <= 0:
            QMessageBox.warning(self, "Липсва курс",
                                "За фактура във валута е нужен курс към EUR (за ДДС в EUR).")
            return
        if any(l["unit_price"] == 0 for l in lines):
            if QMessageBox.question(self, "Нулева цена",
                                    "Има редове с цена 0. Да запиша ли все пак?") != QMessageBox.Yes:
                return

        origin_code = self.origin_combo.currentData() or ""
        origin_text = (self.origin_edit.toPlainText().strip()
                       if origin_code in origin.DECLARATION_CODES else "")
        if kind == "origin" and not origin_text:
            QMessageBox.warning(self, "Няма декларация",
                                "Изберете споразумение и попълнете текста на декларацията.")
            return
        total_eur = self.recalc() * (self.rate_spin.value() if currency != "EUR" else 1)
        if origin_text and origin.needs_number(origin_code, total_eur, self.cfg):
            if QMessageBox.question(
                self, "Над 6000 EUR",
                f"Стойността е {total_eur:.2f} EUR - над 6000 EUR декларацията за произход е "
                "валидна само с номер на одобрен износител / REX номер (Настройки → Митници), "
                "а такъв няма.\nДа запиша ли все пак?") != QMessageBox.Yes:
                return
        client_id = self._ensure_client()
        fields = {
            "doc_type": doc_type, "number": number, "order_id": order_id,
            "client_id": client_id, "related_id": related_id or None,
            "issue_date": _iso(self.issue_date),
            "tax_date": _iso(self.tax_date) if doc_type != "proforma" else None,
            "due_date": None if self.due_none.isChecked() else _iso(self.due_date),
            "language": self.lang_combo.currentData(), "currency": currency,
            "exchange_rate": self.rate_spin.value() if currency != "EUR" else 1,
            "vat_regime": regime, "vat_rate": self.vat_rate_spin.value(),
            "vat_reason": self.vat_reason_edit.text().strip(),
            "payment_method": self.payment_combo.currentData(),
            **{k: e.text().strip() for k, e in self.buyer.items()},
            "ship_to": self.ship_to_edit.toPlainText().strip(),
            "incoterms": self.incoterms_combo.currentText(),
            "incoterms_place": self.incoterms_place.text().strip(),
            "transport": self.transport_edit.text().strip(),
            "tracking": self.tracking_edit.text().strip(),
            "packages": self.packages_spin.value() or None,
            "gross_kg": self.gross_spin.value() or None,
            "net_kg": self.net_spin.value() or None,
            "dimensions": self.dimensions_edit.text().strip(),
            "export_reason": self.reason_combo.currentText().strip(),
            "origin_declaration": origin_text,
            "origin_agreement": origin_code,
            "origin_criteria": self.origin_criteria_edit.text().strip() if origin_code == "jp" else "",
            "notes": self.notes_edit.toPlainText().strip(),
            "advance_percent": self._advance_percent() or None,
            "invoice_kind": self.invoice_kind if doc_type == "invoice" else "",
            "show_hs_code": int(doc_type == "proforma" and self.show_hs_check.isChecked()),
            "show_origin": int(doc_type == "proforma" and self.show_origin_check.isChecked()),
        }
        self.invoice_id = models.save_invoice(self.invoice_id, fields, lines)
        self._sync_order(doc_type, order_id, number)
        if (order_id is not None and doc_type in ("invoice", "proforma")
                and self.invoice_kind != "advance"):
            # цените остават към поръчката - ползват се и в потвърждението
            models.save_order_prices(order_id, models.prices_from_lines(fields, lines))

        if make_pdf:
            try:
                path = pdf.save_invoice_pdf(self.invoice_id, kind)
            except Exception as e:
                QMessageBox.critical(self, "Грешка при PDF", str(e))
                self.accept()
                return
            if settings.get("open_pdf_after_save"):
                pdf.open_file(path)
            else:
                QMessageBox.information(self, "PDF", f"Записан:\n{path}")
        self.accept()

    def _ensure_client(self):
        """Връзка с клиент от списъка; празните полета на клиента се попълват
        от данните във фактурата (без да се презаписва нищо въведено)."""
        name = self.buyer["buyer_name"].text().strip()
        picked = self._clients_by_name.get(self.client_combo.currentText().strip())
        client_id = picked["id"] if picked else (self.client_id or models.find_or_create_client(
            self.client_combo.currentText().strip() or name, self.buyer["buyer_country"].text().strip()))
        client = models.get_client(client_id)
        mapping = {"address": "buyer_address", "city": "buyer_city", "country": "buyer_country",
                   "vat_number": "buyer_vat", "eik": "buyer_eik", "mol": "buyer_mol"}
        missing = {col: self.buyer[key].text().strip() for col, key in mapping.items()
                   if not client[col] and self.buyer[key].text().strip()}
        if missing:
            models.update_client(client_id, client["name"], missing.pop("country", client["country"] or ""),
                                 client["contact"] or "", **missing)
        return client_id

    def _sync_order(self, doc_type, order_id, number):
        if doc_type != "invoice" or order_id is None or self.invoice_kind == "advance":
            return
        order, _m = models.get_order(order_id)
        amount = f"{self.recalc():.2f} {self.currency_combo.currentText()}"
        if (order["invoice_number"] or "") == number and (order["invoice_amount"] or "") == amount:
            return
        if order["invoice_number"] and order["invoice_number"] != number:
            if QMessageBox.question(
                self, "Поръчка",
                f"Поръчка № {order['order_number']} вече има фактура {order['invoice_number']}.\n"
                f"Да я заменя ли с {number} ({amount})?",
            ) != QMessageBox.Yes:
                return
        models.set_order_invoice(order_id, number, amount)

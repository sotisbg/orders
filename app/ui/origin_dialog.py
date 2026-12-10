"""Декларация за преференциален произход направо - от таба Фактури (към
избрания документ) или от таба Поръчки (към фактурата/проформата на
поръчката, а ако няма - от огледалата и цените на поръчката).

Декларацията е самостоятелен документ: по споразуменията на ЕС тя стои
върху „друг търговски документ“, който описва стоките - затова PDF-ът има
износителя, получателя, редовете (описание, HS код, произход, стойност) и
сочи фактурата или поръчката."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox, QDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
    QMessageBox, QPlainTextEdit, QPushButton, QVBoxLayout,
)

from app import models, origin, pdf, settings
from app.company import DOC_TYPES
from app.ui.widgets import size_to_screen


# ---------- падащо меню „Държава“ за декларацията ----------
# данните на всеки ред: Qt.UserRole - код на споразумението; UserRole+1 - вид
# (eu/none/check/unknown) при код ""; UserRole+2 - английското име на държавата
KIND_ROLE = Qt.UserRole + 1
EN_ROLE = Qt.UserRole + 2


def fill_country_combo(combo) -> None:
    combo.clear()
    combo.setMaxVisibleItems(25)
    combo.addItem("— Без декларация за произход —", "")
    for bg, en, code, kind in origin.COUNTRIES:
        combo.addItem(bg, code)
        combo.setItemData(combo.count() - 1, kind, KIND_ROLE)
        combo.setItemData(combo.count() - 1, en, EN_ROLE)
    combo.addItem("Друго споразумение (ръчен текст)", "other")
    combo.addItem("Друга държава", "np")
    combo.setItemData(combo.count() - 1, "unknown", KIND_ROLE)


def select_country(combo, country: str, code: str = "", optional: bool = True) -> None:
    """Избира държавата на получателя. code - записаното за документа
    споразумение (ако не съвпада с държавата - първата държава с него, а за
    „друго“/непреференциален - редовете най-долу). optional=False - държава
    без споразумение (непреференциален произход) НЕ се избира сама: остава
    „Без декларация“ (фактурите да не получават декларация, която не е нужна)."""
    if code == "tr":   # стари документи - Турция вече е непреференциален произход
        code = "np"
    c = origin.find_country(country)
    if code:
        if c and c[2] == code:
            combo.setCurrentIndex(max(0, combo.findData(c[1], EN_ROLE)))
        elif code == "other":
            combo.setCurrentIndex(combo.count() - 2)
        elif code == "np":
            combo.setCurrentIndex(combo.count() - 1)
        else:
            combo.setCurrentIndex(max(0, combo.findData(code)))
        return
    if c and (optional or c[2] != "np"):
        combo.setCurrentIndex(max(0, combo.findData(c[1], EN_ROLE)))
    elif c is None and (country or "").strip() and optional:
        combo.setCurrentIndex(combo.count() - 1)   # непозната държава
    else:
        combo.setCurrentIndex(0)


def country_note(combo) -> str:
    """Обяснение под менюто: кое споразумение се ползва и какво изисква."""
    code = combo.currentData() or ""
    kind = combo.currentData(KIND_ROLE) or ""
    if kind:
        return origin.KIND_NOTES.get(kind, "")
    if code:
        a = origin.agreement(code)
        return f'Споразумение: {a["label"]}.\n{a.get("note", "")}'.strip()
    return origin.KIND_NOTES.get(kind, "")


class OriginDialog(QDialog):
    def __init__(self, parent=None, invoice_id=None, order_id=None):
        super().__init__(parent)
        self.setWindowTitle("Декларация за произход")
        size_to_screen(self, 0.45, 0.6, max_width=720, max_height=560)
        self.cfg = models.get_settings()
        self.invoice_id = invoice_id
        self.pdf_path = ""
        if invoice_id is None and order_id is not None:
            self.invoice_id = models.order_origin_invoice(order_id)
        if self.invoice_id is not None:
            self.inv, self.lines = models.get_invoice(self.invoice_id)
            self.mirrors = (models.get_order(self.inv["order_id"])[1]
                            if self.inv["order_id"] is not None else [])
            doc = DOC_TYPES.get(self.inv["doc_type"], ("Документ",))[0]
            source = f'{doc} № {self.inv["number"]} от {pdf.fmt_date(self.inv["issue_date"])}'
        else:
            self.inv, self.lines, self.mirrors = pdf.order_origin_source(order_id)
            source = (f'Поръчка № {self.inv["order_number"]} (няма фактура/проформа - '
                      "редовете и цените са от поръчката)")
        self.lines = [l for l in self.lines if (l["unit_price"] or 0) >= 0]
        self.base = models.invoice_totals({"vat_rate": 0}, self.lines)["base"]
        currency = self.inv["currency"] or "EUR"

        layout = QVBoxLayout(self)
        form = QFormLayout()
        info = QLabel(f"<b>{source}</b><br>{self.inv['buyer_name']}, "
                      f"{self.inv['buyer_country'] or '—'}<br>"
                      f"Стойност на стоките: {pdf.fmt_money(self.base)} {currency}")
        info.setWordWrap(True)
        form.addRow("Към:", info)

        self.combo = QComboBox()
        fill_country_combo(self.combo)
        form.addRow("Държава на\nполучателя:", self.combo)
        self.note = QLabel()
        self.note.setWordWrap(True)
        self.note.setStyleSheet("color: #555;")
        form.addRow("", self.note)
        self.criteria_label = QLabel("Критерий за\nпроизход:")
        self.criteria_edit = QLineEdit(self.inv["origin_criteria"] or "C1")
        self.criteria_edit.setMaximumWidth(80)
        form.addRow(self.criteria_label, self.criteria_edit)
        self.text_edit = QPlainTextEdit()
        self.text_edit.setFixedHeight(90)
        form.addRow("Текст:", self.text_edit)
        hint = QLabel("До 6000 EUR декларацията може да я направи всеки износител; над тази "
                      "сума е нужен номер на одобрен износител (Корея, PEM) или REX номер "
                      "(Великобритания, Япония, Канада, Меркосур) - Настройки → Митници.")
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #777;")
        form.addRow("", hint)
        layout.addLayout(form)

        btns = QHBoxLayout()
        btns.addStretch()
        self.pdf_btn = QPushButton("Направи PDF")
        self.pdf_btn.setDefault(True)
        self.pdf_btn.clicked.connect(self.make_pdf)
        cancel = QPushButton("Отказ")
        cancel.clicked.connect(self.reject)
        btns.addWidget(self.pdf_btn)
        btns.addWidget(cancel)
        layout.addLayout(btns)

        # записаното споразумение на документа, иначе - според държавата
        saved = origin.effective_code(self.inv)
        select_country(self.combo, self.inv["buyer_country"], saved)
        self.combo.currentIndexChanged.connect(self._on_agreement_changed)
        self._on_agreement_changed()
        if (self.inv["origin_declaration"] or "").strip() and saved == self.combo.currentData():
            self.text_edit.setPlainText(self.inv["origin_declaration"])

    def _on_agreement_changed(self, *_):
        code = self.combo.currentData() or ""
        a = origin.agreement(code)
        note = country_note(self.combo)
        self.note.setText(note)
        self.note.setVisible(bool(note))
        self.criteria_label.setVisible(bool(a.get("criteria")))
        self.criteria_edit.setVisible(bool(a.get("criteria")))
        has_text = code in origin.DECLARATION_CODES
        self.text_edit.setEnabled(has_text)
        self.pdf_btn.setEnabled(has_text)
        self.text_edit.setPlainText(origin.declaration_text(code, self.cfg) if has_text else "")

    def make_pdf(self):
        code = self.combo.currentData() or ""
        text = self.text_edit.toPlainText().strip()
        if code not in origin.DECLARATION_CODES or not text:
            QMessageBox.warning(self, "Няма декларация",
                                "Изберете държава със споразумение и попълнете текста на декларацията.")
            return
        if not any((l["unit_price"] or 0) > 0 for l in self.lines):
            if QMessageBox.question(self, "Няма цени",
                                    "Стоките са без стойност (цена 0). Да направя ли PDF все пак?"
                                    ) != QMessageBox.Yes:
                return
        currency = self.inv["currency"] or "EUR"
        rate = 1 if currency == "EUR" else (self.inv["exchange_rate"] or 0)
        if rate and origin.needs_number(code, self.base * rate, self.cfg):
            if QMessageBox.question(
                self, "Над 6000 EUR",
                f"Стойността е {self.base * rate:.2f} EUR - над 6000 EUR декларацията е "
                "валидна само с номер на одобрен износител / REX номер (Настройки → Митници), "
                "а такъв няма.\nДа направя ли PDF все пак?") != QMessageBox.Yes:
                return
        criteria = self.criteria_edit.text().strip() if origin.agreement(code).get("criteria") else ""
        try:
            if self.invoice_id is not None:
                models.set_invoice_origin(self.invoice_id, code, text, criteria)
                self.pdf_path = pdf.save_invoice_pdf(self.invoice_id, "origin")
            else:
                inv = dict(self.inv, origin_agreement=code, origin_declaration=text,
                           origin_criteria=criteria)
                self.pdf_path = pdf.save_origin_pdf(inv, self.lines, self.mirrors)
        except Exception as e:
            QMessageBox.critical(self, "Грешка при PDF", str(e))
            return
        self.accept()


def run(parent, invoice_id=None, order_id=None) -> bool:
    """Отваря диалога и показва/отваря записания PDF. True - направен е PDF."""
    dlg = OriginDialog(parent, invoice_id=invoice_id, order_id=order_id)
    if not dlg.exec():
        return False
    if settings.get("open_pdf_after_save"):
        pdf.open_file(dlg.pdf_path)
    else:
        QMessageBox.information(parent, "PDF", f"Записан:\n{dlg.pdf_path}")
    return True

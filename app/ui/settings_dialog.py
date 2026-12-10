import os

from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
    QGroupBox, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPlainTextEdit,
    QPushButton, QSpinBox, QTabWidget, QVBoxLayout, QWidget,
)

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap

from app import db, models, pdf, settings
from app.company import CURRENCIES, INCOTERMS, INCOTERMS_BG
from app.ui.widgets import scrollable, size_to_screen

IMAGE_FILTER = ("Изображения (*.png *.PNG *.jpg *.JPG *.jpeg *.JPEG *.bmp *.gif *.webp *.tif *.tiff)"
                ";;Всички файлове (*)")


def _show_preview(label: QLabel, path: str, stored: str = "") -> None:
    """Малък преглед на картинката до полето, за да се види, че е прочетена.
    stored - копието в базата, ползва се, ако файлът не се чете на този компютър."""
    path = path.strip()
    if not path:
        label.clear()
        return
    image = pdf.load_image(path)
    note = ""
    if image.isNull() and stored:
        image = pdf.settings_image({"x_data": stored}, "x")
        note = "файлът не се чете на този компютър - ползва се копието, запазено в базата"
    if image.isNull():
        label.setPixmap(QPixmap())
        label.setText('<span style="color:#c62828;">Файлът липсва или не е картинка</span>')
        return
    label.setPixmap(QPixmap.fromImage(image).scaledToHeight(55, Qt.SmoothTransformation))
    label.setToolTip(note)


def _note(text: str) -> QLabel:
    """Обяснителен текст, който се пренася на ред (не разширява прозореца)."""
    label = QLabel(text)
    label.setWordWrap(True)
    return label


def _path_row(edit: QLineEdit, on_browse) -> QHBoxLayout:
    row = QHBoxLayout()
    row.addWidget(edit)
    btn = QPushButton("…")
    btn.setFixedWidth(32)
    btn.clicked.connect(on_browse)
    row.addWidget(btn)
    return row


class SettingsDialog(QDialog):
    """Настройки: местоположение на базата и архиви (локални за машината),
    данни на фирмата, номерация и митнически данни (пазят се в базата)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Настройки")
        size_to_screen(self, 0.9, 0.9, 820, 680)
        self.db_changed = False
        self.cfg = models.get_settings()
        self.edits = {}

        layout = QVBoxLayout(self)
        tabs = QTabWidget()
        tabs.addTab(scrollable(self._general_tab()), "Общи")
        tabs.addTab(scrollable(self._company_tab()), "Фирма")
        tabs.addTab(scrollable(self._invoice_tab()), "Фактури")
        tabs.addTab(scrollable(self._customs_tab()), "Износ / митници")
        layout.addWidget(tabs)

        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    # ---------- общи ----------

    def _general_tab(self):
        w = QWidget()
        layout = QVBoxLayout(w)

        db_box = QGroupBox("База данни")
        db_layout = QVBoxLayout(db_box)
        self.db_label = QLabel()
        self.db_label.setWordWrap(True)
        db_layout.addWidget(self.db_label)
        path_row = QHBoxLayout()
        self.db_path_edit = QLineEdit()
        self.db_path_edit.setToolTip(
            "Пълен път до файла на базата (.db), с която програмата работи на този компютър.\n"
            "Може да се напише/постави направо, напр. G:\\My Drive\\Astroreflect\\orders.db")
        path_row.addWidget(self.db_path_edit)
        browse_btn = QPushButton("…")
        browse_btn.setFixedWidth(32)
        browse_btn.setToolTip("Избери файл на база (.db)")
        browse_btn.clicked.connect(self._browse_db_path)
        path_row.addWidget(browse_btn)
        apply_btn = QPushButton("Използвай този път")
        apply_btn.clicked.connect(self.apply_db_path)
        path_row.addWidget(apply_btn)
        db_layout.addLayout(path_row)
        self._update_db_label()
        db_btns = QHBoxLayout()
        move_btn = QPushButton("Премести базата в папка…")
        move_btn.setToolTip("Копира текущата база в избраната папка и започва да работи с нея.\n"
                            "Старият файл остава непокътнат като резервно копие.")
        move_btn.clicked.connect(self.move_db)
        open_btn = QPushButton("Отвори друга съществуваща база…")
        open_btn.clicked.connect(self.open_other_db)
        default_btn = QPushButton("Стандартната папка (AppData)")
        default_btn.setToolTip(db.default_db_path())
        default_btn.clicked.connect(self.reset_db)
        for b in (move_btn, open_btn, default_btn):
            db_btns.addWidget(b)
        db_btns.addStretch()
        db_layout.addLayout(db_btns)
        hint = QLabel("Ако базата е в OneDrive/Dropbox/Google Drive папка, не отваряйте "
                      "програмата едновременно на два компютъра.")
        hint.setStyleSheet("color: #777;")
        hint.setWordWrap(True)
        db_layout.addWidget(hint)
        layout.addWidget(db_box)

        share_box = QGroupBox("Обща папка (мрежа)")
        form = QFormLayout(share_box)
        self.shared_dir_edit = QLineEdit(settings.get("shared_dir") or "")
        self.shared_dir_edit.setPlaceholderText(r"\\КОМПЮТЪР\Astroreflect\Orders — празно = без споделяне")
        form.addRow("Обща папка:", _path_row(
            self.shared_dir_edit, lambda: self._pick_dir(self.shared_dir_edit)))
        form.addRow(_note(
            "Попълва се само на ДРУГИЯ компютър - на този, на който е базата, остава празно. "
            "Програмата работи с копие на този компютър и го синхронизира с общата папка при "
            "старт, при изход и от „Файл → Синхронизирай“ (и PDF файловете). Ако и двата "
            "компютъра са променили базата между две синхронизации, програмата пита кое "
            "копие да остане - другото се пази в „_sync_конфликти“."))
        layout.addWidget(share_box)

        backup_box = QGroupBox("Архиви")
        form = QFormLayout(backup_box)
        self.backup_dir_edit = QLineEdit(settings.get("backup_dir") or "")
        form.addRow("Папка за архиви:", _path_row(
            self.backup_dir_edit, lambda: self._pick_dir(self.backup_dir_edit)))
        self.auto_backup_check = QCheckBox("Автоматичен архив при затваряне на програмата")
        self.auto_backup_check.setChecked(bool(settings.get("auto_backup_on_exit")))
        form.addRow("", self.auto_backup_check)
        self.keep_spin = QSpinBox()
        self.keep_spin.setRange(0, 999)
        self.keep_spin.setSpecialValueText("всички")
        self.keep_spin.setValue(int(settings.get("keep_backups") or 0))
        form.addRow("Пази последните (бр.):", self.keep_spin)
        layout.addWidget(backup_box)

        pdf_box = QGroupBox("PDF документи")
        form = QFormLayout(pdf_box)
        self.pdf_dir_edit = QLineEdit(settings.get("pdf_dir") or settings.pdf_dir())
        form.addRow("Папка за PDF:", _path_row(
            self.pdf_dir_edit, lambda: self._pick_dir(self.pdf_dir_edit)))
        self.open_pdf_check = QCheckBox("Отваряй PDF файла веднага след създаване")
        self.open_pdf_check.setChecked(bool(settings.get("open_pdf_after_save")))
        form.addRow("", self.open_pdf_check)
        layout.addWidget(pdf_box)

        layout.addStretch()
        return w

    def _reload_db_values(self):
        """След смяна на базата показва нейните данни на фирмата и номерация,
        за да не се запишат върху нея стойностите от предишната база."""
        self.db_changed = True
        self._update_db_label()
        self.cfg = models.get_settings()
        for key, edit in self.edits.items():
            edit.setText(self.cfg.get(key, ""))
        self.currency_combo.setCurrentText(self.cfg.get("default_currency") or "EUR")
        self.copies_spin.setValue(int(self.cfg.get("copies") or 2))
        self.incoterms_combo.setCurrentText(self.cfg.get("default_incoterms") or "DAP")
        self.footer_edit.setPlainText(self.cfg.get("invoice_footer", ""))
        self.signature_invoices_check.setChecked(self.cfg.get("signature_on_invoices") == "1")

    def _update_db_label(self):
        custom = " (стандартната папка)" if not settings.get("db_path") else ""
        self.db_label.setText(f"Базата, с която се работи на този компютър{custom}:")
        self.db_path_edit.setText(db.db_path())

    def _browse_db_path(self):
        current = self.db_path_edit.text().strip()
        path, _ = QFileDialog.getOpenFileName(
            self, "Избери база (.db)", os.path.dirname(current) if current else "",
            "SQLite бази (*.db);;Всички файлове (*)")
        if path:
            self.db_path_edit.setText(os.path.normpath(path))

    def apply_db_path(self):
        """Програмата започва да работи с написания път - и при следващо стартиране."""
        path = self.db_path_edit.text().strip().strip('"')
        if not path:
            return
        path = os.path.normpath(path)
        if os.path.isdir(path):
            path = os.path.join(path, "orders.db")
        if os.path.abspath(path) == os.path.abspath(db.db_path()):
            self._update_db_label()
            return
        if os.path.isfile(path):
            try:
                db.use_existing_db(path)
            except Exception as e:
                QMessageBox.critical(self, "Грешка", f"Файлът не може да се отвори като база:\n{e}")
                return
        else:
            folder = os.path.dirname(path)
            if not os.path.isdir(folder):
                QMessageBox.warning(self, "Няма такава папка",
                                    f"Папката не съществува или не е достъпна:\n{folder}")
                return
            if os.path.basename(path).lower() != "orders.db":
                QMessageBox.warning(self, "Няма такъв файл", f"Файлът не съществува:\n{path}")
                return
            if QMessageBox.question(
                self, "Няма база там",
                f"В тази папка няма база:\n{folder}\n\n"
                "Да копирам ли текущата база там и да работя с нея?",
            ) != QMessageBox.Yes:
                return
            try:
                db.move_db_to(folder)
            except OSError as e:
                QMessageBox.critical(self, "Грешка", f"Неуспешно копиране:\n{e}")
                return
        self._reload_db_values()
        QMessageBox.information(self, "Готово", f"Програмата вече работи с:\n{db.db_path()}")

    def _pick_dir(self, edit: QLineEdit):
        path = QFileDialog.getExistingDirectory(self, "Избери папка", edit.text() or os.path.expanduser("~"))
        if path:
            edit.setText(os.path.normpath(path))

    def move_db(self):
        target = QFileDialog.getExistingDirectory(self, "Папка за базата", os.path.dirname(db.db_path()))
        if not target:
            return
        try:
            dest = db.move_db_to(target)
        except FileExistsError as e:
            if QMessageBox.question(
                self, "Вече има база",
                f"В тази папка вече има orders.db:\n{e}\n\n"
                "Да започна ли да работя с НЕЯ (без да копирам текущата)?",
            ) != QMessageBox.Yes:
                return
            db.use_existing_db(str(e))
            dest = str(e)
        except OSError as e:
            QMessageBox.critical(self, "Грешка", f"Неуспешно преместване:\n{e}")
            return
        self._reload_db_values()
        QMessageBox.information(self, "Готово", f"Програмата вече работи с:\n{dest}")

    def open_other_db(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Избери база (.db)", os.path.dirname(db.db_path()), "SQLite бази (*.db)")
        if not path:
            return
        try:
            db.use_existing_db(os.path.normpath(path))
        except Exception as e:
            QMessageBox.critical(self, "Грешка", f"Файлът не може да се отвори като база:\n{e}")
            return
        self._reload_db_values()

    def reset_db(self):
        if not settings.get("db_path"):
            return
        if not os.path.exists(db.default_db_path()):
            QMessageBox.warning(self, "Няма база", "В папката по подразбиране няма база - "
                                "използвайте 'Премести базата в папка…'.")
            return
        db.use_existing_db(db.default_db_path())
        self._reload_db_values()

    # ---------- фирма ----------

    def _edit(self, key, width=0, placeholder=""):
        edit = QLineEdit(self.cfg.get(key, ""))
        if placeholder:
            edit.setPlaceholderText(placeholder)
        if width:
            edit.setMinimumWidth(width)
        self.edits[key] = edit
        return edit

    def _pair(self, key):
        row = QHBoxLayout()
        row.addWidget(self._edit(key, placeholder="на български"))
        row.addWidget(self._edit(key + "_en", placeholder="in English"))
        return row

    def _company_tab(self):
        w = QWidget()
        form = QFormLayout(w)
        form.addRow(_note("Полетата вдясно се ползват в английските и двуезичните документи."))
        form.addRow("Име на фирмата:", self._pair("company_name"))
        form.addRow("Адрес:", self._pair("address"))
        form.addRow("Град (с пощ. код):", self._pair("city"))
        form.addRow("Държава:", self._pair("country"))
        form.addRow("ЕИК:", self._edit("eik"))
        form.addRow("ДДС №:", self._edit("vat_number", placeholder="BG…"))
        form.addRow("МОЛ:", self._pair("mol"))
        form.addRow("Телефон:", self._edit("phone"))
        form.addRow("E-mail:", self._edit("email"))
        form.addRow("Уебсайт:", self._edit("website"))
        form.addRow("Банка:", self._pair("bank"))
        form.addRow("IBAN:", self._edit("iban"))
        form.addRow("BIC:", self._edit("bic"))
        logo = self._edit("logo_path")
        logo.setPlaceholderText("печата се горе вляво на фактурите и Commercial Invoice")
        form.addRow("Лого (PNG/JPG):", _path_row(logo, self._pick_logo))
        self.logo_preview = QLabel()
        self.logo_preview.setMinimumHeight(60)
        logo.textChanged.connect(
            lambda p: _show_preview(self.logo_preview, p, self.cfg.get("logo_data", "")))
        _show_preview(self.logo_preview, logo.text(), self.cfg.get("logo_data", ""))
        form.addRow("", self.logo_preview)
        return w

    # ---------- фактури ----------

    def _invoice_tab(self):
        w = QWidget()
        form = QFormLayout(w)
        form.addRow(_note(
            "Следващ номер: програмата взима по-голямото от въведеното тук и последния "
            "издаден документ + 1.\nАко продължавате ръчен кочан - въведете първия "
            "неизползван номер от него."))
        form.addRow("Следващ № фактура / известие:", self._edit("next_invoice_number"))
        form.addRow("Следващ № проформа:", self._edit("next_proforma_number"))
        form.addRow("Следващ № Commercial Invoice:", self._edit("next_commercial_number"))
        form.addRow("ДДС ставка по подразбиране (%):", self._edit("default_vat_rate"))
        self.currency_combo = QComboBox()
        self.currency_combo.addItems(CURRENCIES)
        self.currency_combo.setCurrentText(self.cfg.get("default_currency") or "EUR")
        form.addRow("Валута по подразбиране:", self.currency_combo)
        form.addRow("Срок за плащане (дни):", self._edit("payment_terms_days"))
        self.copies_spin = QSpinBox()
        self.copies_spin.setRange(1, 5)
        self.copies_spin.setValue(int(self.cfg.get("copies") or 2))
        form.addRow("Екземпляри в PDF (оригинал + копия):", self.copies_spin)
        form.addRow("Съставил:", self._pair("issued_by"))
        form.addRow("Място на издаване:", self._pair("place_of_issue"))
        signature = self._edit("signature_path")
        signature.setPlaceholderText("подпис и печат, изрязани - най-добре PNG с прозрачен фон")
        form.addRow("Подпис (PNG/JPG):", _path_row(signature, self._pick_signature))
        self.signature_preview = QLabel()
        signature.textChanged.connect(
            lambda p: _show_preview(self.signature_preview, p, self.cfg.get("signature_data", "")))
        _show_preview(self.signature_preview, signature.text(), self.cfg.get("signature_data", ""))
        form.addRow("", self.signature_preview)
        signature_copy = self._edit("signature_copy_path")
        signature_copy.setPlaceholderText("само подписът, без печата - слага се на КОПИЯТА; празно = като оригинала")
        form.addRow("Подпис за копията:", _path_row(signature_copy, self._pick_signature_copy))
        self.signature_copy_preview = QLabel()
        signature_copy.textChanged.connect(
            lambda p: _show_preview(self.signature_copy_preview, p, self.cfg.get("signature_copy_data", "")))
        _show_preview(self.signature_copy_preview, signature_copy.text(),
                      self.cfg.get("signature_copy_data", ""))
        form.addRow("", self.signature_copy_preview)
        self.signature_height_spin = QSpinBox()
        self.signature_height_spin.setRange(10, 40)
        self.signature_height_spin.setSuffix(" мм")
        try:
            self.signature_height_spin.setValue(round(float(self.cfg.get("signature_height_mm") or 30)))
        except ValueError:
            self.signature_height_spin.setValue(30)
        form.addRow("Височина на подписа/печата в PDF:", self.signature_height_spin)
        self.signature_invoices_check = QCheckBox(
            "Подписът да се печата и на фактурите/проформите (на Commercial Invoice - винаги)")
        self.signature_invoices_check.setChecked(self.cfg.get("signature_on_invoices") == "1")
        form.addRow("", self.signature_invoices_check)
        self.footer_edit = QPlainTextEdit(self.cfg.get("invoice_footer", ""))
        self.footer_edit.setFixedHeight(60)
        form.addRow("Текст в долния край:", self.footer_edit)
        return w

    def _pick_image(self, key, title):
        current = self.edits[key].text()
        path, _ = QFileDialog.getOpenFileName(
            self, title, os.path.dirname(current) if current else "", IMAGE_FILTER)
        if not path:
            return
        path = os.path.normpath(path)
        if pdf.load_image(path).isNull():
            QMessageBox.warning(self, "Неразпозната картинка",
                                f"Файлът не може да се прочете като картинка:\n{path}")
            return
        self.edits[key].setText(path)

    def _pick_signature(self):
        self._pick_image("signature_path", "Подпис")

    def _pick_signature_copy(self):
        self._pick_image("signature_copy_path", "Подпис за копията")

    def _pick_logo(self):
        self._pick_image("logo_path", "Лого")

    # ---------- митници ----------

    def _customs_tab(self):
        w = QWidget()
        form = QFormLayout(w)
        form.addRow(_note(
            "EORI номерът е задължителен за износ извън ЕС. Издава се от Агенция Митници "
            "и се вижда в митническа декларация (напр. BGC123456789ZZZZ1)."))
        form.addRow("EORI №:", self._edit("eori"))
        form.addRow("№ одобрен износител:", self._edit(
            "approved_exporter_no", placeholder="напр. BG/123/2026 - ако имате разрешение"))
        form.addRow("REX №:", self._edit("rex_no", placeholder="напр. BGREXBG123456789"))
        form.addRow(_note(
            "Декларацията за преференциален произход до 6000 EUR може да се прави без номер. "
            "Над 6000 EUR: за Корея и PEM държавите (Швейцария, Норвегия, Западни Балкани, "
            "Украйна…) е нужно разрешение за одобрен износител, а за Великобритания, Япония "
            "и Канада - регистрация в REX. И двете се издават от Агенция Митници. Номерът "
            "влиза автоматично в текста на декларацията."))
        form.addRow("HS код по подразбиране:", self._edit("hs_code"))
        hs_hint = QLabel(
            "<b>9001.90.00</b> - огледала, оптически обработени, немонтирани. "
            "<b>Това е кодът за огледалата.</b><br>"
            "<b>9002.90.00</b> - същите огледала, но монтирани (в клетка или рамка).<br>"
            "<b>9005.90.00</b> - части и принадлежности за телескопи. "
            "<b>Не се ползва за огледала:</b> по Забележка 2(а) към глава 90 части, които "
            "сами са стоки от позиция на глава 90 (каквото е немонтираното огледало - "
            "позиция 9001), се класират в собствената си позиция, а не като „части“.<br>"
            "Съобщете кода на куриера, за да съвпада с декларацията за износ.<br><br>"
            "<b>Рефигуриране</b> (полиране и параболизиране на огледало на клиента):<br>"
            "• HS кодовете са само за стоки - <b>отделен код за услугата няма</b>.<br>"
            "• Във фактурата редът е услуга - за ДДС и VIES не се иска никакъв код.<br>"
            "• В Commercial Invoice и пред митницата се декларира самото огледало, което "
            "пресича границата - пак <b>9001.90.00</b>. Че е обработка, а не продажба, се "
            "вижда от причината <b>„Repair / return“</b> и описанието „returned after "
            "refiguring“; стойността е само цената на работата.<br>"
            "• В държавата на клиента (извън ЕС) огледалото се внася по режим за стоки, "
            "върнати след ремонт/обработка - митото е само върху стойността на работата "
            "(в САЩ: 9802.00.50). Декларира го клиентът или неговият куриер.<br>"
            "• Кодове за услуги има само в статистически класификации (CPA 33.13 - ремонт "
            "на оптично оборудване) - в документите не са нужни.<br>"
            "• <b>Входящата пратка:</b> огледало от клиент извън ЕС може да бъде обмитено "
            "с 20% ДДС при внос, все едно го купувате. За да се избегне - режим "
            "<b>„активно усъвършенстване“</b> (временен внос за обработка): клиентът пише "
            "в своя Commercial Invoice „Customer's own mirror sent for refiguring, to be "
            "returned“, а вие предупредете куриера (DHL) предварително.")
        hs_hint.setWordWrap(True)
        form.addRow("", hs_hint)
        form.addRow("Произход по подразбиране:", self._edit("origin"))
        self.incoterms_combo = QComboBox()
        self.incoterms_combo.addItems(INCOTERMS)
        self.incoterms_combo.setCurrentText(self.cfg.get("default_incoterms") or "DAP")
        form.addRow("Условия на доставка\n(Incoterms) по подразбиране:", self.incoterms_combo)
        incoterms_hint = QLabel()
        incoterms_hint.setWordWrap(True)
        incoterms_hint.setStyleSheet("color: #555;")
        self.incoterms_combo.currentTextChanged.connect(
            lambda code: incoterms_hint.setText(INCOTERMS_BG.get(code, "")))
        incoterms_hint.setText(INCOTERMS_BG.get(self.incoterms_combo.currentText(), ""))
        form.addRow("", incoterms_hint)
        form.addRow("", _note(
            "Incoterms са международните условия на доставка: определят кой плаща "
            "транспорта, застраховката и митото.\nПри пратка с DHL до клиент обикновено "
            "е DAP - вие плащате доставката, клиентът плаща митото при получаване."))
        return w

    # ---------- запис ----------

    def save(self):
        for key in ("next_invoice_number", "next_proforma_number", "next_commercial_number",
                    "payment_terms_days"):
            if not self.edits[key].text().strip().isdigit():
                QMessageBox.warning(self, "Невалидно", "Номерата и срокът трябва да са цели числа.")
                return
        try:
            float(self.edits["default_vat_rate"].text().replace(",", "."))
        except ValueError:
            QMessageBox.warning(self, "Невалидно", "ДДС ставката трябва да е число.")
            return

        values = {k: e.text().strip() for k, e in self.edits.items()}
        values["next_invoice_number"] = str(int(values["next_invoice_number"]))
        values["default_vat_rate"] = values["default_vat_rate"].replace(",", ".")
        values["default_currency"] = self.currency_combo.currentText()
        values["copies"] = str(self.copies_spin.value())
        values["default_incoterms"] = self.incoterms_combo.currentText()
        values["invoice_footer"] = self.footer_edit.toPlainText().strip()
        values["signature_height_mm"] = str(self.signature_height_spin.value())
        values["signature_on_invoices"] = "1" if self.signature_invoices_check.isChecked() else "0"
        # копие на логото и подписа в базата - базата е обща за няколко
        # компютъра, а файлът може да го няма (или да е на друго място)
        for key in ("logo", "signature", "signature_copy"):
            path = values[key + "_path"]
            if not path:
                values[key + "_data"] = ""
                continue
            image = pdf.load_image(path)
            if not image.isNull():
                values[key + "_data"] = pdf.image_to_data(image)
        models.save_settings(values)

        settings.set_value("backup_dir", self.backup_dir_edit.text().strip())
        settings.set_value("auto_backup_on_exit", self.auto_backup_check.isChecked())
        settings.set_value("keep_backups", self.keep_spin.value())
        settings.set_value("pdf_dir", self.pdf_dir_edit.text().strip())
        settings.set_value("open_pdf_after_save", self.open_pdf_check.isChecked())
        self._apply_shared_dir()
        self.accept()

    def _apply_shared_dir(self):
        from app import sync
        from app.ui import sync_ui
        new = self.shared_dir_edit.text().strip().strip('"')
        if new == (settings.get("shared_dir") or ""):
            return
        settings.set_value("shared_dir", new)
        settings.set_value("sync_base_hash", "")   # нова обща папка - първа синхронизация
        if not new:
            return
        # досега базата е отваряна направо от общата папка -> работи се с локално копие
        if os.path.abspath(db.db_path()).lower() == os.path.abspath(sync.shared_db_path(new)).lower():
            settings.set_value("db_path", "")
            self.db_changed = True
        if sync_ui.run(self, "manual"):
            self.db_changed = True

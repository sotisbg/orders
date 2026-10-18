import os
from datetime import date

from PySide6.QtCore import QDate
from PySide6.QtWidgets import (
    QComboBox, QDateEdit, QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
    QHBoxLayout, QMessageBox, QPushButton,
)

from app import pdf, settings

REPORTS = [
    ("orders", "Поръчки по дата на заявка (PDF)"),
    ("orders_deadline", "Поръчки по краен срок (PDF)"),
    ("sales", "Продажби - фактури и известия (PDF)"),
    ("sales_csv", "Продажби за счетоводителя (CSV за Excel)"),
]


class ReportsDialog(QDialog):
    def __init__(self, parent=None, report="orders"):
        super().__init__(parent)
        self.setWindowTitle("Справки за период")
        self.setMinimumWidth(460)
        form = QFormLayout(self)

        self.report_combo = QComboBox()
        for code, label in REPORTS:
            self.report_combo.addItem(label, code)
        self.report_combo.setCurrentIndex(max(0, self.report_combo.findData(report)))
        form.addRow("Справка:", self.report_combo)

        today = date.today()
        self.from_date = QDateEdit(QDate(today.year, today.month, 1), calendarPopup=True)
        self.to_date = QDateEdit(QDate.currentDate(), calendarPopup=True)
        for e in (self.from_date, self.to_date):
            e.setDisplayFormat("dd.MM.yyyy")
        form.addRow("От:", self.from_date)
        form.addRow("До:", self.to_date)

        quick = QHBoxLayout()
        for label, fn in (("Този месец", self._this_month), ("Миналия месец", self._last_month),
                          ("Тази година", self._this_year), ("Миналата година", self._last_year)):
            btn = QPushButton(label)
            btn.clicked.connect(fn)
            quick.addWidget(btn)
        form.addRow("", quick)

        buttons = QDialogButtonBox(QDialogButtonBox.Cancel)
        make_btn = buttons.addButton("Създай", QDialogButtonBox.AcceptRole)
        make_btn.clicked.connect(self.make)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def _set(self, d1: QDate, d2: QDate):
        self.from_date.setDate(d1)
        self.to_date.setDate(d2)

    def _this_month(self):
        t = QDate.currentDate()
        self._set(QDate(t.year(), t.month(), 1), QDate(t.year(), t.month(), t.daysInMonth()))

    def _last_month(self):
        t = QDate.currentDate().addMonths(-1)
        self._set(QDate(t.year(), t.month(), 1), QDate(t.year(), t.month(), t.daysInMonth()))

    def _this_year(self):
        y = QDate.currentDate().year()
        self._set(QDate(y, 1, 1), QDate(y, 12, 31))

    def _last_year(self):
        y = QDate.currentDate().year() - 1
        self._set(QDate(y, 1, 1), QDate(y, 12, 31))

    def make(self):
        d1 = self.from_date.date().toString("yyyy-MM-dd")
        d2 = self.to_date.date().toString("yyyy-MM-dd")
        if d1 > d2:
            QMessageBox.warning(self, "Период", "Началната дата е след крайната.")
            return
        code = self.report_combo.currentData()
        stamp = f"{d1}_{d2}"
        try:
            if code == "sales_csv":
                path, _ = QFileDialog.getSaveFileName(
                    self, "Запиши CSV", os.path.join(settings.pdf_dir(), f"Prodazhbi_{stamp}.csv"),
                    "CSV (*.csv)")
                if not path:
                    return
                pdf.export_sales_csv(d1, d2, path)
            elif code == "sales":
                path = pdf.render_pdf(pdf.sales_report_html(d1, d2),
                                      os.path.join(settings.pdf_dir(), f"Prodazhbi_{stamp}.pdf"),
                                      landscape=True)
            else:
                by = "deadline_date" if code == "orders_deadline" else "order_date"
                path = pdf.render_pdf(pdf.orders_report_html(d1, d2, by),
                                      os.path.join(settings.pdf_dir(), f"Porachki_{stamp}.pdf"),
                                      landscape=True)
        except OSError as e:
            QMessageBox.critical(self, "Грешка", f"Файлът не може да се запише (отворен ли е?):\n{e}")
            return
        if settings.get("open_pdf_after_save"):
            pdf.open_file(path)
        else:
            QMessageBox.information(self, "Готово", f"Записано:\n{path}")
        self.accept()

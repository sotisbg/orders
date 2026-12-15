from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout,
    QFrame, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QMessageBox,
    QPushButton, QScrollArea, QVBoxLayout, QWidget,
)

from PySide6.QtCore import QTimer

from app import models
from app.ui import hints
from app.statuses import (
    COATING_TYPES, MATERIALS, STATUS_COLORS, STATUS_LABELS, STATUS_LABELS_LONG,
    STATUS_ORDER, is_refigure, next_status, prev_status, status_label,
)

VISIBLE_STATUSES = [s for s in STATUS_ORDER if s != "cancelled"]


class MirrorCard(QFrame):
    def __init__(self, mirror, on_changed):
        super().__init__()
        self.mirror = mirror
        self.on_changed = on_changed
        self.setFrameShape(QFrame.StyledPanel)
        self.setStyleSheet(
            "QFrame { background: white; border-radius: 6px; border: 1px solid #ccc; }"
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)

        diam = f"{mirror['diameter_mm']:g} мм" if mirror["diameter_mm"] else "?"
        blank = mirror["blank_number"] or "—"
        refigure = is_refigure(mirror["order_type"])
        if refigure:
            title = QLabel(f"<b>{diam}</b>  ·  <span style='color:#7a3e9d;'>рефигуриране</span>")
        else:
            title = QLabel(f"<b>{diam}</b>  ·  огледало №<b>{blank}</b>")
        layout.addWidget(title)

        if mirror["thickness_mm"]:
            layout.addWidget(QLabel(f"Дебелина: {mirror['thickness_mm']:g} мм"))

        if mirror["order_id"] is not None:
            client = QLabel(f"{mirror['client_name']}  (поръчка №{mirror['order_number']})")
            client.setStyleSheet("color: #555;")
            layout.addWidget(client)
        else:
            stock_label = QLabel("На склад (без поръчка)")
            stock_label.setStyleSheet("color: #a05a00; font-style: italic;")
            layout.addWidget(stock_label)
            assign_btn = QPushButton("Задели за поръчка №…")
            assign_btn.clicked.connect(self._assign_to_order)
            layout.addWidget(assign_btn)

        status = mirror["status"]
        status_badge = QLabel(status_label(status, mirror["order_type"]))
        status_badge.setToolTip(status_label(status, mirror["order_type"], long=True))
        status_badge.setWordWrap(True)
        status_badge.setStyleSheet(
            f"background: {STATUS_COLORS[status]}; color: #000; padding: 2px 6px;"
            "border-radius: 3px; font-size: 11px; font-weight: bold;"
        )
        layout.addWidget(status_badge)

        if mirror["coating_type"]:
            layout.addWidget(QLabel(f"Покритие: {mirror['coating_type']}"))
        if mirror["material"]:
            layout.addWidget(QLabel(f"Материал: {mirror['material']}"))

        btn_row = QHBoxLayout()
        prev_btn = QPushButton("←")
        prev_btn.setFixedWidth(32)
        prev_btn.clicked.connect(lambda: self._set(prev_status(mirror["status"], mirror["order_type"])))
        next_btn = QPushButton("→")
        next_btn.setFixedWidth(32)
        next_btn.clicked.connect(lambda: self._move(next_status))
        cancel_btn = QPushButton("✕")
        cancel_btn.setFixedWidth(32)
        cancel_btn.setToolTip("Отказана поръчка")
        cancel_btn.clicked.connect(lambda: self._set("cancelled"))
        btn_row.addWidget(prev_btn)
        btn_row.addWidget(next_btn)
        btn_row.addStretch()
        btn_row.addWidget(cancel_btn)
        layout.addLayout(btn_row)

    def _move(self, fn):
        self._set(fn(self.mirror["status"]))

    def _set(self, new_status):
        if new_status == self.mirror["status"]:
            return
        if QMessageBox.question(
            self, "Смяна на статус",
            f"Да сменя ли статуса на "
            + (f"огледалото за рефигуриране на {self.mirror['client_name']}"
               if is_refigure(self.mirror["order_type"])
               else f"огледало №{self.mirror['blank_number'] or '—'}")
            + f" на \"{status_label(new_status, self.mirror['order_type'])}\"?",
        ) != QMessageBox.Yes:
            return
        models.set_mirror_status(self.mirror["id"], new_status)
        self.on_changed()

    def _assign_to_order(self):
        order_number, ok = QInputDialog.getText(
            self, "Заделяне за поръчка", "№ на поръчка:"
        )
        if not ok or not order_number.strip():
            return
        order_id = models.find_order_by_number(order_number.strip())
        if order_id is None:
            QMessageBox.warning(self, "Грешка", f"Няма поръчка № {order_number}.")
            return
        models.assign_mirror_to_order(self.mirror["id"], order_id)
        self.on_changed()


class NewStockMirrorDialog(QDialog):
    """Добавяне на огледало 'на склад', без поръчка - за спекулативна
    (предварителна) изработка на бланки преди да има конкретен клиент."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Ново огледало на склад")
        self.setMinimumWidth(420)
        layout = QFormLayout(self)

        self.diam = QDoubleSpinBox()
        self.diam.setRange(0, 2000)
        self.diam.setDecimals(0)
        self.diam.setSuffix(" мм")
        self.thickness = QDoubleSpinBox()
        self.thickness.setRange(0, 200)
        self.thickness.setDecimals(1)
        self.thickness.setSuffix(" мм")
        self.spec = QLineEdit()
        self.blank_number = QLineEdit(models.next_blank_number())
        self.blank_number.setPlaceholderText("(без №)")
        self._checking_blank = False
        self._just_warned = False
        self.blank_number.editingFinished.connect(self._on_blank_edited)
        self.blank_number.textChanged.connect(lambda _t: self.blank_number.setStyleSheet(""))
        self.coating = QComboBox()
        self.coating.addItems(COATING_TYPES)
        self.material = QComboBox()
        self.material.setEditable(True)
        self.material.addItems(MATERIALS)
        for field in (self.diam, self.thickness, self.spec, self.blank_number, self.coating,
                      self.material):
            field.setMinimumWidth(260)

        layout.addRow("Диаметър:", self.diam)
        layout.addRow("Дебелина:", self.thickness)
        layout.addRow("Спецификация:", self.spec)
        layout.addRow("Огледало №:", self.blank_number)
        layout.addRow("Покритие:", self.coating)
        layout.addRow("Материал:", self.material)
        hints.apply(self, hints.KANBAN_NEW_MIRROR)

        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    def _blank_ok(self) -> bool:
        text = self.blank_number.text().strip()
        owner = models.find_blank_owner(text)
        if not owner:
            self.blank_number.setStyleSheet("")
            return True
        self.blank_number.setStyleSheet("background: #ffd6d6;")
        self._checking_blank = True
        try:
            QMessageBox.warning(
                self, "Повтарящ се номер на огледало",
                f"Огледало № {text} вече е използвано в {owner}. Смени номера.",
            )
            self.blank_number.setFocus()
            self.blank_number.selectAll()
        finally:
            self._checking_blank = False
        return False

    def _on_blank_edited(self):
        """Проверка веднага след въвеждане на номера."""
        if self._checking_blank or self._blank_ok():
            return
        # Enter в полето натиска и „Запиши“ - да не излиза второ предупреждение
        self._just_warned = True
        QTimer.singleShot(0, lambda: setattr(self, "_just_warned", False))

    def accept(self):
        if self._just_warned:
            return
        if self._blank_ok():
            super().accept()

    def create(self):
        models.add_mirror(
            None, self.blank_number.text().strip() or None, self.diam.value(),
            self.spec.text().strip(), self.coating.currentText(),
            thickness_mm=self.thickness.value() or None,
            material=self.material.currentText().strip(),
        )


class KanbanTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        outer = QVBoxLayout(self)

        toolbar = QHBoxLayout()
        add_btn = QPushButton("+ Ново огледало на склад")
        add_btn.clicked.connect(self.add_stock_mirror)
        toolbar.addWidget(add_btn)
        toolbar.addStretch()
        outer.addLayout(toolbar)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        outer.addWidget(scroll)

        board = QWidget()
        self.board_layout = QHBoxLayout(board)
        scroll.setWidget(board)

        self.columns = {}
        for status in VISIBLE_STATUSES:
            col = QVBoxLayout()
            header = QLabel(STATUS_LABELS[status])
            header.setToolTip(STATUS_LABELS_LONG[status])
            header.setWordWrap(True)
            header.setStyleSheet(
                f"background: {STATUS_COLORS[status]}; padding: 6px; border-radius: 4px; font-weight: bold;"
            )
            col.addWidget(header)

            inner = QScrollArea()
            inner.setWidgetResizable(True)
            inner.setMinimumWidth(210)
            cards_widget = QWidget()
            cards_layout = QVBoxLayout(cards_widget)
            cards_layout.addStretch()
            inner.setWidget(cards_widget)
            col.addWidget(inner)

            container = QWidget()
            container.setLayout(col)
            container.setMaximumWidth(240)
            self.board_layout.addWidget(container)
            self.columns[status] = cards_layout

        self.refresh()

    def add_stock_mirror(self):
        dlg = NewStockMirrorDialog(self)
        if dlg.exec():
            dlg.create()
            self.refresh()

    def refresh(self):
        buckets = models.list_mirrors_by_status()
        for status, layout in self.columns.items():
            while layout.count():
                item = layout.takeAt(0)
                w = item.widget()
                if w:
                    w.deleteLater()
            for mirror in buckets.get(status, []):
                layout.addWidget(MirrorCard(mirror, self.refresh))
            layout.addStretch()

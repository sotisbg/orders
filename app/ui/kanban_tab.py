from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QSizePolicy,
    QVBoxLayout, QWidget,
)

from app import models
from app.statuses import STATUS_COLORS, STATUS_LABELS, STATUS_ORDER, next_status, prev_status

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
        title = QLabel(f"<b>{diam}</b>  ·  заготовка №{blank}")
        client = QLabel(f"{mirror['client_name']}  (поръчка №{mirror['order_id']})")
        client.setStyleSheet("color: #555;")
        layout.addWidget(title)
        layout.addWidget(client)

        status = mirror["status"]
        status_badge = QLabel(STATUS_LABELS[status])
        status_badge.setWordWrap(True)
        status_badge.setStyleSheet(
            f"background: {STATUS_COLORS[status]}; color: #000; padding: 2px 6px;"
            "border-radius: 3px; font-size: 11px; font-weight: bold;"
        )
        layout.addWidget(status_badge)

        if mirror["coating_type"]:
            layout.addWidget(QLabel(f"Покритие: {mirror['coating_type']}"))

        btn_row = QHBoxLayout()
        prev_btn = QPushButton("←")
        prev_btn.setFixedWidth(32)
        prev_btn.clicked.connect(lambda: self._move(prev_status))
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
        models.set_mirror_status(self.mirror["id"], new_status)
        self.on_changed()


class KanbanTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        outer = QVBoxLayout(self)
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

from PySide6.QtCore import QEvent, QObject, QRect, Qt
from PySide6.QtGui import QCursor, QGuiApplication
from PySide6.QtWidgets import (
    QComboBox, QCompleter, QDialog, QMainWindow, QPlainTextEdit, QScrollArea, QWidget,
)

from app import origin


class TwoLineEdit(QPlainTextEdit):
    """Поле на два реда (напр. адрес: улица / сграда, апартамент) със същите
    text()/setText(), както QLineEdit, за да се ползва на негово място."""

    def __init__(self, text: str = "", parent=None):
        super().__init__(parent)
        self.setTabChangesFocus(True)
        line = self.fontMetrics().lineSpacing()
        self.setFixedHeight(2 * line + 12)
        self.setText(text)

    def text(self) -> str:
        return "\n".join(l.strip() for l in self.toPlainText().strip().splitlines() if l.strip())

    def setText(self, text: str) -> None:
        self.setPlainText(text or "")


class CountryCombo(QComboBox):
    """Държава от списъка (app/origin.py COUNTRIES) - пише се или се избира;
    до името е споразумението за декларацията за произход. text()/setText()
    са като на QLineEdit; записва се английското име (напр. Norway), а
    непозната държава - както е написана."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setEditable(True)
        self.setInsertPolicy(QComboBox.NoInsert)
        self.setMaxVisibleItems(20)
        self.addItem("", "")
        for bg, en, code, kind in origin.COUNTRIES:
            self.addItem(f"{en} ({bg}) - {origin.SHORT[code or kind]}", en)
        completer = QCompleter(self.model(), self)
        completer.setCaseSensitivity(Qt.CaseInsensitive)
        completer.setFilterMode(Qt.MatchContains)
        completer.setCompletionMode(QCompleter.PopupCompletion)
        self.setCompleter(completer)

    def text(self) -> str:
        typed = self.currentText().strip()
        i = self.findText(typed)
        if i > 0:
            return self.itemData(i)
        c = origin.find_country(typed)
        return c[1] if c else typed

    def setText(self, text: str) -> None:
        c = origin.find_country(text)
        i = self.findData(c[1]) if c else -1
        if i > 0:
            self.setCurrentIndex(i)
        else:
            self.setCurrentIndex(0)
            self.setEditText(text or "")


def set_cell_tooltips(table) -> None:
    """Подсказка с пълния текст при посочване с мишката - за клетки, в
    които текстът може да е отрязан. Не пипа вече зададени подсказки."""
    for r in range(table.rowCount()):
        for c in range(table.columnCount()):
            item = table.item(r, c)
            if item is not None and item.text() and not item.toolTip():
                item.setToolTip(item.text())


def scrollable(widget: QWidget) -> QScrollArea:
    """Съдържанието в плъзгач - за да се побира и на малък екран."""
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QScrollArea.NoFrame)
    area.setWidget(widget)
    return area


def available_geometry(window: QWidget) -> QRect:
    """Свободната площ (без лентата на задачите) на екрана, на който е прозорецът."""
    screen = None
    parent = window.parentWidget()
    if parent is not None:
        screen = parent.screen()
    if screen is None:
        screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
    return screen.availableGeometry()


def size_to_screen(window: QWidget, width_ratio: float, height_ratio: float,
                   max_width: int = 0, max_height: int = 0) -> None:
    """Начален размер като дял от екрана (по желание с горна граница)."""
    geo = available_geometry(window)
    w = int(geo.width() * width_ratio)
    h = int(geo.height() * height_ratio)
    window.resize(min(w, max_width) if max_width else w, min(h, max_height) if max_height else h)


class FitToScreen(QObject):
    """Глобален филтър: всеки прозорец при показване се смалява до свободната
    площ на екрана и се премества изцяло в нея (заглавната лента - видима)."""

    def eventFilter(self, obj, event):
        if (event.type() == QEvent.Show and isinstance(obj, QWidget) and obj.isWindow()
                and isinstance(obj, (QDialog, QMainWindow))):
            fit_window(obj)
        return False


def fit_window(window: QWidget) -> None:
    if window.isMaximized() or window.isFullScreen():
        return
    geo = available_geometry(window)
    frame = window.frameGeometry()
    extra_w = max(0, frame.width() - window.width())
    extra_h = max(0, frame.height() - window.height())
    # заглавната лента още не е изчислена преди първото показване
    extra_h = max(extra_h, 32)
    extra_w = max(extra_w, 8)
    w = min(window.width(), geo.width() - extra_w)
    h = min(window.height(), geo.height() - extra_h)
    if (w, h) != (window.width(), window.height()):
        window.resize(w, h)
    x = min(max(window.x(), geo.left()), geo.right() - w - extra_w + 1)
    y = min(max(window.y(), geo.top()), geo.bottom() - h - extra_h + 1)
    if (x, y) != (window.x(), window.y()):
        window.move(max(x, geo.left()), max(y, geo.top()))

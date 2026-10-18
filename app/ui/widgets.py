from PySide6.QtWidgets import QPlainTextEdit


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


def set_cell_tooltips(table) -> None:
    """Подсказка с пълния текст при посочване с мишката - за клетки, в
    които текстът може да е отрязан. Не пипа вече зададени подсказки."""
    for r in range(table.rowCount()):
        for c in range(table.columnCount()):
            item = table.item(r, c)
            if item is not None and item.text() and not item.toolTip():
                item.setToolTip(item.text())

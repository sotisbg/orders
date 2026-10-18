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

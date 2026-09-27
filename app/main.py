import os
import sys
import traceback
from datetime import datetime

from PySide6.QtWidgets import QApplication, QMessageBox

from app import db
from app.ui.main_window import MainWindow


def _log_path() -> str:
    return os.path.join(db.data_dir(), "error.log")


def _install_excepthook():
    """Приложението се пуска без конзола (windowed EXE), затова необхваната
    грешка иначе изчезва безследно и просто затваря приложението. Тук се
    записва в лог файл и се показва прозорец, вместо тихо да пропадне."""

    def handle(exc_type, exc_value, exc_tb):
        text = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
        try:
            with open(_log_path(), "a", encoding="utf-8") as f:
                f.write(f"\n--- {datetime.now().isoformat()} ---\n{text}")
        except OSError:
            pass
        try:
            QMessageBox.critical(
                None, "Възникна грешка",
                "Възникна неочаквана грешка. Записана е в error.log в папката "
                f"с данните на приложението.\n\n{exc_type.__name__}: {exc_value}",
            )
        except Exception:
            pass

    sys.excepthook = handle


def main():
    _install_excepthook()
    db.init_db()
    app = QApplication(sys.argv)
    app.setApplicationName("AstroReflect Orders")
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()

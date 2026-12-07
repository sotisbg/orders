import os
import sys
import traceback
from datetime import datetime

from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from app import db, pdf
from app.ui.main_window import MainWindow
from app.ui.widgets import FitToScreen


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


def _check_db_path() -> bool:
    """Записаният път до базата може да не е достъпен на този компютър (Google
    Drive не е закачен, друга буква на диска). Тогава пита, вместо да създаде
    тихо празна база или да спре с грешка. False = изход."""
    from app import settings
    while True:
        custom = settings.get("db_path")
        if not custom or os.path.isfile(custom):
            return True
        box = QMessageBox(QMessageBox.Warning, "Базата не е намерена",
                          f"Не намирам базата на записания път:\n{custom}\n\n"
                          "Ако е в Google Drive/OneDrive - проверете дали е закачен, и "
                          "натиснете \"Опитай пак\".")
        retry = box.addButton("Опитай пак", QMessageBox.AcceptRole)
        pick = box.addButton("Избери база…", QMessageBox.ActionRole)
        default = box.addButton("Стандартната папка", QMessageBox.ActionRole)
        box.addButton("Изход", QMessageBox.RejectRole)
        box.exec()
        clicked = box.clickedButton()
        if clicked is retry:
            continue
        if clicked is pick:
            path, _ = QFileDialog.getOpenFileName(None, "Избери база (.db)", "", "SQLite бази (*.db)")
            if path:
                settings.set_value("db_path", os.path.normpath(path))
            continue
        if clicked is default:
            settings.set_value("db_path", "")
            return True
        return False


def main():
    _install_excepthook()
    app = QApplication(sys.argv)
    app.setApplicationName("AstroReflect Orders")
    if not _check_db_path():
        return
    from app.ui import sync_ui
    sync_ui.run(None, "start")
    db.init_db()
    fit_filter = FitToScreen(app)
    app.installEventFilter(fit_filter)
    try:
        pdf.backfill_settings_images()
    except Exception:
        pass   # само удобство - не бива да спира стартирането
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()

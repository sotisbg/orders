import sys

from PySide6.QtWidgets import QApplication

from app import db
from app.ui.main_window import MainWindow


def main():
    db.init_db()
    app = QApplication(sys.argv)
    app.setApplicationName("AstroReflect Orders")
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()

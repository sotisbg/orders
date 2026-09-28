import os

from PySide6.QtWidgets import QFileDialog, QMainWindow, QMessageBox, QTabWidget

from app import db
from app.ui.clients_tab import ClientsTab
from app.ui.kanban_tab import KanbanTab
from app.ui.orders_tab import OrdersTab
from app.ui.stock_tab import StockTab
from app.ui.suppliers_tab import SuppliersTab

DEFAULT_BACKUP_DIR = r"D:\Pictures\Mirrors\Orders-Backups"


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("AstroReflect - Поръчки")
        self.resize(1450, 800)

        self.tabs = QTabWidget()
        self.orders_tab = OrdersTab()
        self.kanban_tab = KanbanTab()
        self.stock_tab = StockTab()
        self.clients_tab = ClientsTab()
        self.suppliers_tab = SuppliersTab()
        self.tabs.addTab(self.orders_tab, "Поръчки")
        self.tabs.addTab(self.kanban_tab, "Производство (Kanban)")
        self.tabs.addTab(self.stock_tab, "Склад на заготовки")
        self.tabs.addTab(self.clients_tab, "Клиенти")
        self.tabs.addTab(self.suppliers_tab, "Доставчици")
        self.tabs.currentChanged.connect(self._on_tab_changed)
        self.setCentralWidget(self.tabs)

        self._build_menu()

    def _build_menu(self):
        menu = self.menuBar().addMenu("Файл")
        backup_action = menu.addAction("Архивирай локално…")
        backup_action.triggered.connect(self.backup_locally)
        restore_action = menu.addAction("Възстанови от архив…")
        restore_action.triggered.connect(self.restore_from_archive)
        log_action = menu.addAction("Покажи лог за грешки…")
        log_action.triggered.connect(self.show_error_log)

    def show_error_log(self):
        path = os.path.join(db.data_dir(), "error.log")
        if not os.path.exists(path):
            QMessageBox.information(self, "Лог за грешки", "Няма записани грешки досега.")
            return
        with open(path, encoding="utf-8") as f:
            text = f.read()
        QMessageBox.information(self, "Лог за грешки (последно)", text[-3000:])

    def _on_tab_changed(self, index):
        widget = self.tabs.widget(index)
        if hasattr(widget, "refresh"):
            widget.refresh()

    def _refresh_all_tabs(self):
        for i in range(self.tabs.count()):
            widget = self.tabs.widget(i)
            if hasattr(widget, "refresh"):
                widget.refresh()

    def backup_locally(self):
        target = DEFAULT_BACKUP_DIR if os.path.isdir(os.path.dirname(DEFAULT_BACKUP_DIR)) else os.path.expanduser("~")
        target_dir = QFileDialog.getExistingDirectory(self, "Папка за архив", target)
        if not target_dir:
            return
        dest = db.backup_to(target_dir)
        QMessageBox.information(self, "Архивирано", f"Записано в:\n{dest}")

    def restore_from_archive(self):
        start_dir = DEFAULT_BACKUP_DIR if os.path.isdir(DEFAULT_BACKUP_DIR) else os.path.expanduser("~")
        path, _ = QFileDialog.getOpenFileName(
            self, "Избери архивна база (.db) за възстановяване", start_dir, "SQLite бази (*.db)"
        )
        if not path:
            return
        if QMessageBox.question(
            self, "Възстановяване от архив",
            "Това ще ЗАМЕСТИ текущите данни в приложението с избрания файл:\n"
            f"{path}\n\n"
            "Текущата база ще бъде запазена автоматично като защитно копие преди това.\n\n"
            "Продължавам ли?",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        ) != QMessageBox.Yes:
            return

        safety_dir = DEFAULT_BACKUP_DIR if os.path.isdir(os.path.dirname(DEFAULT_BACKUP_DIR)) else os.path.expanduser("~")
        try:
            safety_copy = db.restore_from(path, safety_dir)
        except OSError as e:
            QMessageBox.critical(self, "Грешка", f"Възстановяването не успя:\n{e}")
            return

        self._refresh_all_tabs()
        QMessageBox.information(
            self, "Възстановено",
            f"Данните са възстановени от:\n{path}\n\n"
            f"Предишната база е запазена като защитно копие в:\n{safety_copy}",
        )

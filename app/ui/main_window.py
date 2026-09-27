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

    def backup_locally(self):
        target = DEFAULT_BACKUP_DIR if os.path.isdir(os.path.dirname(DEFAULT_BACKUP_DIR)) else os.path.expanduser("~")
        target_dir = QFileDialog.getExistingDirectory(self, "Папка за архив", target)
        if not target_dir:
            return
        dest = db.backup_to(target_dir)
        QMessageBox.information(self, "Архивирано", f"Записано в:\n{dest}")

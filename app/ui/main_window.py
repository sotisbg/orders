import os

from PySide6.QtWidgets import QFileDialog, QMainWindow, QMessageBox, QTabWidget

from app import db, settings
from app.version import VERSION
from app.ui.clients_tab import ClientsTab
from app.ui.invoices_tab import InvoicesTab
from app.ui.reports_dialog import ReportsDialog
from app.ui.settings_dialog import SettingsDialog
from app.ui.kanban_tab import KanbanTab
from app.ui.orders_tab import OrdersTab
from app.ui.stock_tab import StockTab
from app.ui.suppliers_tab import SuppliersTab
from app.ui.widgets import size_to_screen

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"AR Orders {VERSION} - Поръчки")
        size_to_screen(self, 0.95, 0.92, 1450, 800)

        self.tabs = QTabWidget()
        self.orders_tab = OrdersTab()
        self.kanban_tab = KanbanTab()
        self.invoices_tab = InvoicesTab()
        self.stock_tab = StockTab()
        self.clients_tab = ClientsTab()
        self.suppliers_tab = SuppliersTab()
        self.tabs.addTab(self.orders_tab, "Поръчки")
        self.tabs.addTab(self.kanban_tab, "Производство (Kanban)")
        self.tabs.addTab(self.invoices_tab, "Фактури")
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
        sync_action = menu.addAction("Синхронизирай с общата папка")
        sync_action.triggered.connect(self.sync_now)
        log_action = menu.addAction("Покажи лог за грешки…")
        log_action.triggered.connect(self.show_error_log)
        menu.addSeparator()
        settings_action = menu.addAction("Настройки…")
        settings_action.triggered.connect(self.open_settings)
        menu.addSeparator()
        menu.addAction("Изход", self.close)

        reports = self.menuBar().addMenu("Справки")
        from app.ui.reports_dialog import REPORTS
        for code, label in REPORTS:
            reports.addAction(label + "…", lambda c=code: ReportsDialog(self, c).exec())

        help_menu = self.menuBar().addMenu("Помощ")
        help_menu.addAction("За AR Orders…", lambda: QMessageBox.about(
            self, "За AR Orders",
            f"<b>AR Orders</b><br>Версия {VERSION}<br><br>Поръчки, производство и "
            "документи на АСТРОРЕФЛЕКТ ООД."))

    def open_settings(self):
        dlg = SettingsDialog(self)
        dlg.exec()
        if dlg.db_changed:
            self._refresh_all_tabs()

    def closeEvent(self, event):
        if settings.get("auto_backup_on_exit"):
            try:
                target = settings.backup_dir()
                db.backup_to(target)
                db.prune_backups(target, int(settings.get("keep_backups") or 0))
            except OSError as e:
                QMessageBox.warning(self, "Архив", f"Автоматичният архив не успя:\n{e}")
        from app.ui import sync_ui
        sync_ui.run(self, "exit")
        super().closeEvent(event)

    def sync_now(self):
        from app.ui import sync_ui
        if sync_ui.run(self, "manual"):
            self._refresh_all_tabs()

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
        target = settings.backup_dir()
        target_dir = QFileDialog.getExistingDirectory(self, "Папка за архив", target)
        if not target_dir:
            return
        dest = db.backup_to(target_dir)
        QMessageBox.information(self, "Архивирано", f"Записано в:\n{dest}")

    def restore_from_archive(self):
        start_dir = settings.backup_dir()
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

        safety_dir = settings.backup_dir()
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

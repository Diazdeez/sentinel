"""Windows notification-area integration for the Sentinel desktop app."""

from __future__ import annotations

from PySide6.QtCore import QObject, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap, QWindow
from PySide6.QtWidgets import QMenu, QSystemTrayIcon


class WindowsIntegration(QObject):
    """Connect the dashboard to the Windows notification area."""

    def __init__(self, app, window, backend):
        super().__init__()
        self._app = app
        self._window = window
        self._backend = backend
        self._icon = self._make_icon()
        self._tray = None
        self._menu = None
        self._startup_action = None
        self._minimize_action = None
        self._notifications_action = None

        backend.trayNotificationRequested.connect(self.notify)
        backend.showWindowRequested.connect(self.show_window)
        backend.hideToTrayRequested.connect(self.hide_window)
        backend.quitRequested.connect(app.quit)

        if not QSystemTrayIcon.isSystemTrayAvailable():
            backend.setTrayAvailable(False)
            return

        self._tray = QSystemTrayIcon(self._icon, self)
        self._tray.setToolTip("Sentinel · Local System Assistant")
        self._menu = QMenu()
        open_action = self._menu.addAction("Open Sentinel")
        open_action.triggered.connect(lambda: self.show_window("Dashboard"))
        chat_action = self._menu.addAction("Open chat")
        chat_action.triggered.connect(lambda: self.show_window("Chat AI"))
        self._menu.addSeparator()

        self._startup_action = self._menu.addAction("Start with Windows")
        self._startup_action.setCheckable(True)
        self._startup_action.toggled.connect(backend.setStartWithWindows)
        self._minimize_action = self._menu.addAction("Minimize to tray on close")
        self._minimize_action.setCheckable(True)
        self._minimize_action.toggled.connect(backend.setMinimizeToTray)
        self._notifications_action = self._menu.addAction("Windows notifications")
        self._notifications_action.setCheckable(True)
        self._notifications_action.toggled.connect(backend.setWindowsNotifications)
        self._menu.addSeparator()
        quit_action = self._menu.addAction("Quit Sentinel")
        quit_action.triggered.connect(backend.quitFromTray)

        self._tray.setContextMenu(self._menu)
        self._tray.activated.connect(self._on_activated)
        backend.windowsSettingsChanged.connect(self._sync_settings)
        self._sync_settings()
        self._tray.show()
        backend.setTrayAvailable(True)

    @property
    def icon(self):
        return self._icon

    @staticmethod
    def _make_icon() -> QIcon:
        pixmap = QPixmap(64, 64)
        pixmap.fill(QColor("#061426"))
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor("#32dcff"), 3))
        painter.setBrush(QColor("#0b2440"))
        painter.drawRoundedRect(3, 3, 58, 58, 15, 15)
        painter.setPen(QColor("#e9faff"))
        font = painter.font()
        font.setBold(True)
        font.setItalic(True)
        font.setPixelSize(44)
        painter.setFont(font)
        painter.drawText(pixmap.rect(), Qt.AlignmentFlag.AlignCenter, "S")
        painter.end()
        return QIcon(pixmap)

    def _sync_settings(self):
        if not self._tray:
            return
        self._startup_action.blockSignals(True)
        self._startup_action.setChecked(self._backend.startWithWindows)
        self._startup_action.blockSignals(False)
        self._minimize_action.blockSignals(True)
        self._minimize_action.setChecked(self._backend.minimizeToTray)
        self._minimize_action.blockSignals(False)
        self._notifications_action.blockSignals(True)
        self._notifications_action.setChecked(self._backend.windowsNotifications)
        self._notifications_action.blockSignals(False)

    def _on_activated(self, reason):
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.show_window("Dashboard")

    def show_window(self, page: str = "Dashboard"):
        if page:
            self._backend.navigate(page)
        self._window.setVisibility(QWindow.Visibility.Windowed)
        self._window.show()
        self._window.raise_()
        self._window.requestActivate()

    def hide_window(self):
        if self._tray:
            self._window.hide()

    def notify(self, title: str, body: str):
        if not self._tray or not self._backend.windowsNotifications:
            return
        if self._window.isVisible():
            try:
                if self._window.visibility() != QWindow.Visibility.Minimized:
                    return
            except RuntimeError:
                return
        self._tray.showMessage(
            str(title)[:120],
            str(body)[:480],
            QSystemTrayIcon.MessageIcon.Information,
            8000,
        )

    def close(self):
        if self._tray:
            self._tray.hide()


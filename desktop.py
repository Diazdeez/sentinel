"""Launch Sentinel's PySide6 desktop dashboard."""

import sys
import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent
os.chdir(PROJECT_ROOT)
load_dotenv(PROJECT_ROOT / ".env", override=False)

from PySide6.QtCore import QUrl
from PySide6.QtQuickControls2 import QQuickStyle
from PySide6.QtWidgets import QApplication
from PySide6.QtQml import QQmlApplicationEngine

from ui.backend import SentinelBackend
from ui.windows_integration import WindowsIntegration


def main():
    QQuickStyle.setStyle("Basic")
    app = QApplication(sys.argv)
    app.setApplicationName("Sentinel")
    app.setOrganizationName("Sentinel")

    engine = QQmlApplicationEngine()
    backend = SentinelBackend()
    engine.rootContext().setContextProperty("sentinel", backend)
    engine.load(QUrl.fromLocalFile(str(PROJECT_ROOT / "ui" / "main.qml")))
    if not engine.rootObjects():
        backend.shutdown()
        return 1

    window = engine.rootObjects()[0]
    windows_integration = WindowsIntegration(app, window, backend)
    app.setWindowIcon(windows_integration.icon)
    app.aboutToQuit.connect(backend.shutdown)
    app.aboutToQuit.connect(windows_integration.close)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())

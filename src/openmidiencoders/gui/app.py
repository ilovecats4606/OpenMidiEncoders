"""The OpenMidiEncoders app: one instance per user, a window, a tray icon and the onboarding."""
from __future__ import annotations

import ctypes
import getpass
import sys
import threading

from PySide6.QtCore import QObject, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from .. import APP_NAME
from ..config import Settings
from ..ma import instances
from ..service import Service
from . import theme
from .icon import app_icon
from .main_window import MainWindow
from .onboarding import Onboarding
from .widgets import Events

SCAN_INTERVAL = 2.0  # s between looks for running grandMA3 instances


class Scanner(QObject):
    """Looks for running grandMA3 instances in the background."""
    found = Signal(list)

    def __init__(self):
        super().__init__()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="scanner", daemon=True)

    def start(self):
        self._thread.start()

    def stop(self):
        self._stop.set()

    def _run(self):
        while not self._stop.is_set():
            try:
                self.found.emit(instances.find())
            except Exception:
                pass
            self._stop.wait(SCAN_INTERVAL)


class App(QObject):
    def __init__(self, qapp: QApplication):
        super().__init__()
        self.qapp = qapp
        self.settings = Settings.load()
        self.events = Events()
        self.service = Service(self.settings)
        self.service.engine.subscribe(self.events.engine.emit)
        self.service.on_clients = self.events.clients.emit
        self.service.router.on_message = self.events.midi.emit
        self.instances: list[instances.Instance] = []
        self.clients: list[dict] = []  # the connected apps
        self.user_disconnected = False
        self.events.clients.connect(self._clients)
        self.scanner = Scanner()
        self.scanner.found.connect(self._found)

        from .macsign import MacSigning  # noqa: PLC0415

        self.signing = MacSigning(self)  # macOS: prepare / restore grandMA3 (the picker and Settings use it)
        from .updater import Updater  # noqa: PLC0415

        self.updater = Updater(self)
        self.service.start()
        self.window = MainWindow(self)
        self.tray = self._make_tray()
        self.events.engine.connect(self._tray_status)
        self.scanner.start()
        if self.service.api.error:
            self.events.engine.emit("notice", self.service.api.error)

    def save(self):
        self.settings.save()

    # ---- grandMA3 -------------------------------------------------------------------------------
    def connect_ma(self, pid: int):
        self.user_disconnected = False
        self.service.connect(pid)

    def disconnect_ma(self):
        self.user_disconnected = True
        self.service.disconnect()

    def set_auto_connect(self, on: bool):
        self.service.set_follow_restarts(on)
        self.save()

    def _found(self, found: list):
        self.instances = found
        # connect by itself only when there is no choice to make
        if (self.settings.follow_restarts and not self.user_disconnected and not self.service.injector.target
                and len(found) == 1 and found[0].supported and found[0].attachable):
            self.service.connect(found[0].pid)

    def _clients(self, clients: list):
        self.clients = clients

    # ---- windows --------------------------------------------------------------------------------
    def show_window(self):
        self.window.show()
        self.window.raise_()
        self.window.activateWindow()

    def show_onboarding(self):
        Onboarding(self, self.window).exec()

    def hide_to_tray(self) -> bool:
        if not (self.settings.close_to_tray and self.tray):
            return False
        if not self.settings.tray_hint_shown:
            self.settings.tray_hint_shown = True
            self.save()
            self.tray.showMessage(APP_NAME, "Still running here, so your controllers keep working. "
                                            + ("Click the icon in the menu bar to quit." if theme.MAC
                                               else "Right-click the icon to quit."), app_icon(), 5000)
        return True

    def _make_tray(self) -> QSystemTrayIcon | None:
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return None
        tray = QSystemTrayIcon(app_icon(), self)
        menu = QMenu()
        menu.addAction(f"Open {APP_NAME}", self.show_window)
        menu.addSeparator()
        menu.addAction("Quit", self.quit)
        tray.setContextMenu(menu)
        tray.activated.connect(lambda reason: self.show_window()
                               if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick) else None)
        tray.setToolTip(APP_NAME)
        tray.show()
        self._menu = menu  # keep a reference
        return tray

    def _tray_status(self, event: str, _):
        if event == "ma" and self.tray:
            self.tray.setToolTip(f"{APP_NAME}\n{self.service.injector.status.text}")

    def quit(self):
        self.scanner.stop()
        self.service.stop()
        if self.tray:
            self.tray.hide()
        self.qapp.quit()


def _single_instance(name: str):
    """Returns a server if this is the first instance; otherwise asks the running one to show itself."""
    probe = QLocalSocket()
    probe.connectToServer(name)
    if probe.waitForConnected(300):
        probe.write(b"show")
        probe.waitForBytesWritten(300)
        probe.disconnectFromServer()
        return None
    QLocalServer.removeServer(name)
    server = QLocalServer()
    server.listen(name)
    return server


def run(minimized: bool = False) -> int:
    if sys.platform == "win32":  # our own taskbar icon instead of Python's
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_NAME)
    qapp = QApplication(sys.argv)
    qapp.setApplicationName(APP_NAME)
    qapp.setQuitOnLastWindowClosed(False)
    server = _single_instance(f"{APP_NAME}-{getpass.getuser()}")
    if server is None:
        return 0
    qapp.setStyleSheet(theme.STYLE)
    qapp.setWindowIcon(app_icon())
    app = App(qapp)
    server.newConnection.connect(lambda: (server.nextPendingConnection(), app.show_window()))
    if not app.settings.onboarding_done:
        app.show_window()
        app.show_onboarding()
    elif not (minimized and app.tray):
        app.show_window()
    app.updater.start(app.window)
    return qapp.exec()

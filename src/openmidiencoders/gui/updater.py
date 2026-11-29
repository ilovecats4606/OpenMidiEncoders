"""Checking GitHub for a newer release: the About card's links and buttons, and the update dialog."""
from __future__ import annotations

import threading

from PySide6.QtCore import QObject, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QVBoxLayout, QWidget

from .. import APP_NAME, __version__, updates
from .widgets import Message, button, label, tell


def choose(parent, title, text, buttons, detail="") -> str:
    m = Message(parent, title, text, buttons, detail)
    m.exec()
    return m.choice

REPO = "OpenMidiEncoders"
GITHUB = f"https://github.com/{updates.OWNER}/{REPO}"
START_DELAY_MS = 4000


class Updater(QObject):
    """Asks GitHub off the GUI thread; `state` tells the About card what to show."""
    state = Signal(str)
    _got = Signal(object, str, bool, object)  # release, error, manual, parent

    def __init__(self, app):
        super().__init__()
        self.app = app
        self.busy = False
        self._got.connect(self._result)

    def start(self, parent):
        """Once at start, when the setting is on: only says something when there is a version not skipped."""
        if self.app.settings.check_updates:
            QTimer.singleShot(START_DELAY_MS, lambda: self.check(parent, manual=False))

    def check(self, parent, manual: bool = True):
        if self.busy:
            return
        self.busy = True
        self.state.emit("Checking for updates…")

        def run():
            try:
                release, error = updates.latest(REPO), ""
            except Exception as e:  # offline, rate limited, no release yet
                release, error = None, str(e) or e.__class__.__name__
            self._got.emit(release, error, manual, parent)
        threading.Thread(target=run, name="check-updates", daemon=True).start()

    def _result(self, release, error: str, manual: bool, parent):
        self.busy = False
        if error:
            self.state.emit("Could not check for updates")
            if manual:
                tell(parent, "Check for updates", "Could not check for updates.", error)
            return
        if not updates.newer(release.version, __version__):
            self.state.emit(f"{APP_NAME} {__version__} is the latest version")
            if manual:
                tell(parent, "Check for updates", f"{APP_NAME} {__version__} is the latest version.")
            return
        self.state.emit(f"Version {release.version} is available")
        if not manual and release.version == self.app.settings.skipped_version:
            return
        choice = choose(parent, "Update available",
                        f"A new version of {APP_NAME} is available: {release.version} (you have {__version__}).",
                        [("skip", "Skip this version"), ("later", "Ask me next time"), ("download", "Download")],
                        "Download opens the release on GitHub.")
        if choice == "download":
            QDesktopServices.openUrl(QUrl(release.url))
        elif choice == "skip":
            self.app.settings.skipped_version = release.version
            self.app.save()


class UpdateRow(QWidget):
    """About card: GitHub, Check for updates, and checking at start."""

    def __init__(self, app, updater: Updater):
        super().__init__()
        self.app = app
        self.updater = updater
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 4, 0, 0)
        lay.setSpacing(8)
        row = QHBoxLayout()
        row.addWidget(button("GitHub", on_click=lambda _=False: QDesktopServices.openUrl(QUrl(GITHUB))))
        row.addWidget(button("Check for updates", on_click=lambda _=False: updater.check(self)))
        self.status = label("", "hint")
        row.addWidget(self.status, 1)
        lay.addLayout(row)
        auto = QCheckBox(f"Check for updates when {APP_NAME} starts")
        auto.setChecked(app.settings.check_updates)
        auto.toggled.connect(self._auto)
        lay.addWidget(auto)
        updater.state.connect(self.status.setText)

    def _auto(self, on: bool):
        self.app.settings.check_updates = on
        self.app.save()

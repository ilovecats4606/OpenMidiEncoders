"""The main window: navigation on the left, pages on the right, the last input and notices at the bottom."""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMainWindow, QStackedWidget,
                               QStyledItemDelegate, QStyleOptionViewItem, QVBoxLayout, QWidget)

from .. import APP_NAME, __version__
from . import theme
from .icon import app_icon, dot_icon
from .mappings import MappingsPage
from .pages import ActivityPage, AppsPage, ConnectionPage, MidiPage, SettingsPage
from .widgets import label, ma_state

NOTICE_TIME = 6000  # ms
SUBPAGES = ("Mappings",)  # shown indented under the page before them (Mappings belongs to MIDI)


class NavDelegate(QStyledItemDelegate):
    """Indents sub-pages in the navigation."""

    def paint(self, painter, option, index):
        if index.data(Qt.UserRole) == "sub":
            option = QStyleOptionViewItem(option)
            option.rect = option.rect.adjusted(18, 0, 0, 0)
        super().paint(painter, option, index)


class MainWindow(QMainWindow):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(app_icon())
        self.resize(1000, 680)
        self.setMinimumSize(820, 560)

        central = QWidget()
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        side = QWidget()
        side.setObjectName("side")
        side.setAttribute(Qt.WA_StyledBackground, True)
        side.setFixedWidth(200)
        side.setStyleSheet(f"#side {{ background: {theme.SURFACE}; border-right: 1px solid {theme.BORDER}; }}"
                           "#side QLabel { background: transparent; }")
        side_lay = QVBoxLayout(side)
        side_lay.setContentsMargins(0, 16, 0, 12)
        side_lay.setSpacing(0)
        brand = QHBoxLayout()
        brand.setContentsMargins(16, 0, 16, 10)
        logo = QLabel()
        logo.setPixmap(app_icon().pixmap(22, 22))
        brand.addWidget(logo)
        name = QLabel(APP_NAME)
        name.setStyleSheet("font-weight: 600;")
        brand.addWidget(name, 1)
        side_lay.addLayout(brand)
        self.nav = QListWidget()
        self.nav.setObjectName("nav")
        self.nav.setIconSize(QSize(10, 10))
        side_lay.addWidget(self.nav, 1)
        version = label(f"Version {__version__}", "hint")
        version.setContentsMargins(18, 0, 0, 0)
        side_lay.addWidget(version)
        root.addWidget(side)

        self.stack = QStackedWidget()
        root.addWidget(self.stack, 1)
        self.setCentralWidget(central)

        mappings = MappingsPage(app)
        settings = SettingsPage(app)
        self.pages = {"grandMA3": ConnectionPage(app), "MIDI": MidiPage(app), "Mappings": mappings,
                      "Apps": AppsPage(app), "Activity": ActivityPage(app), "Settings": settings}
        for title, page in self.pages.items():
            item = QListWidgetItem(title)
            if title in SUBPAGES:  # a part of the page above it: indented, smaller
                item.setData(Qt.UserRole, "sub")
                item.setText(title)
                item.setSizeHint(QSize(0, 30))
                f = item.font()
                f.setPointSizeF(max(8.0, f.pointSizeF() * 0.92))
                item.setFont(f)
            else:
                item.setSizeHint(QSize(0, 36))
            self.nav.addItem(item)
            self.stack.addWidget(page)
        self.nav.setItemDelegate(NavDelegate(self.nav))
        self.nav.currentRowChanged.connect(self.stack.setCurrentIndex)
        self.nav.setCurrentRow(0)
        mappings.go_to_midi.connect(lambda: self.show_page("MIDI"))
        settings.restart_onboarding.connect(app.show_onboarding)

        bar = self.statusBar()
        bar.setSizeGripEnabled(False)
        bar.setStyleSheet(f"QStatusBar {{ background: {theme.SURFACE}; border-top: 1px solid {theme.BORDER}; }}"
                          f"QStatusBar QLabel {{ color: {theme.MUTED}; padding: 2px 8px; }}")
        self.notice = QLabel("")
        bar.addWidget(self.notice, 1)
        self.notice_timer = QTimer(self, singleShot=True, interval=NOTICE_TIME, timeout=lambda: self.notice.setText(""))

        app.events.engine.connect(self._event)
        app.events.clients.connect(lambda _: self._dots())
        self.dot_timer = QTimer(self, interval=1000, timeout=self._dots)  # MIDI ports and apps come and go
        self.dot_timer.start()
        self._dots()

    def show_page(self, title: str):
        self.nav.setCurrentRow(list(self.pages).index(title))

    def _dots(self):
        s = self.app.service
        midi = "ok" if s.midi.open_ports else ("warn" if self.app.settings.midi_inputs else "off")
        states = {"grandMA3": ma_state(s.injector.status.state), "MIDI": midi,
                  "Apps": "ok" if s.api.connected else "off"}
        for row, title in enumerate(self.pages):
            item = self.nav.item(row)
            item.setIcon(dot_icon(states.get(title, "none")))

    def _event(self, event: str, payload):
        if event == "ma":
            self._dots()
        elif event in ("notice", "error"):
            text = payload if event == "notice" else f"Not sent to grandMA3: {payload}"
            self.notice.setText(text)
            self.notice.setStyleSheet(f"color: {theme.WARN if event == 'error' else theme.MUTED};")
            self.notice_timer.start()

    def closeEvent(self, event):
        if self.app.hide_to_tray():
            event.ignore()
            self.hide()
        else:
            event.accept()
            self.app.quit()

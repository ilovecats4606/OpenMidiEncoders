"""Small building blocks shared by the pages and the onboarding."""
from __future__ import annotations

from PySide6.QtCore import QObject, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QGuiApplication, QPainter
from PySide6.QtWidgets import (QCheckBox, QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout,
                               QWidget)

from .. import network
from . import theme


class Events(QObject):
    """Engine, API and MIDI callbacks arrive on other threads; these signals deliver them on the GUI thread."""
    engine = Signal(str, object)  # event, payload (see Engine.emit)
    clients = Signal(list)  # the connected apps: [{"name", "address", "via"}]
    midi = Signal(str, object, object)  # port, message, bindings it triggered


def label(text: str = "", role: str = "", wrap: bool = False) -> QLabel:
    w = QLabel(text)
    if role:
        w.setProperty("role", role)
    w.setWordWrap(wrap)
    return w


def button(text: str, role: str = "", on_click=None) -> QPushButton:
    b = QPushButton(text)
    if role:
        b.setProperty("role", role)
    b.setCursor(Qt.PointingHandCursor)
    if on_click:
        b.clicked.connect(on_click)
    return b


class Dot(QWidget):
    """A small status light."""

    def __init__(self, state: str = "off", size: int = 9):
        super().__init__()
        self.state = state
        self.setFixedSize(size, size)

    def set_state(self, state: str):
        if state != self.state:
            self.state = state
            self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(theme.STATE_COLORS.get(self.state, theme.OFF)))
        p.drawEllipse(self.rect())


class Status(QWidget):
    """Dot + text, e.g. in the header: '● Connected to grandMA3 2.5.1.1'."""

    def __init__(self, text: str = "", state: str = "off"):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        self.dot = Dot(state)
        self.text = QLabel(text)
        lay.addWidget(self.dot, 0, Qt.AlignVCenter)
        lay.addWidget(self.text, 1)

    def set(self, state: str, text: str):
        self.dot.set_state(state)
        self.text.setText(text)


class Card(QFrame):
    """A titled section."""

    def __init__(self, title: str = "", subtitle: str = ""):
        super().__init__()
        self.setProperty("role", "card")
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(18, 16, 18, 16)
        self.body.setSpacing(10)
        if title:
            self.body.addWidget(label(title, "heading"))
        if subtitle:
            self.body.addWidget(label(subtitle, "muted", wrap=True))

    def add(self, widget_or_layout):
        if isinstance(widget_or_layout, QWidget):
            self.body.addWidget(widget_or_layout)
        else:
            self.body.addLayout(widget_or_layout)
        return widget_or_layout


class CopyField(QWidget):
    """Read-only text (a grandMA3 command, an address) with a Copy button."""

    def __init__(self, text: str):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.edit = QLineEdit(text)
        self.edit.setReadOnly(True)
        self.copy = button("Copy", on_click=self._copy)
        lay.addWidget(self.edit, 1)
        lay.addWidget(self.copy)

    def set_text(self, text: str):
        self.edit.setText(text)

    def _copy(self):
        QGuiApplication.clipboard().setText(self.edit.text())
        self.copy.setText("Copied")
        QTimer.singleShot(1200, lambda: self.copy.setText("Copy"))


def ma_state(state: str) -> str:
    """Injector state -> dot colour."""
    return {"connected": "ok", "connecting": "warn", "starting": "warn", "off": "off", "lost": "off",
            "locked": "warn"}.get(state, "bad")


class NetworkChoice(QWidget):
    """Which networks other computers may connect from: all of them, or the adapters ticked."""
    changed = Signal()

    def __init__(self, all_networks: bool, chosen: list[str]):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(26, 0, 0, 0)
        lay.setSpacing(6)
        self.all = QCheckBox("All networks, also ones connected later")
        self.all.setChecked(all_networks)
        self.all.toggled.connect(self._all_toggled)
        lay.addWidget(self.all)
        self.list = QWidget()
        self.rows = QVBoxLayout(self.list)
        self.rows.setContentsMargins(26, 0, 0, 0)
        self.rows.setSpacing(6)
        lay.addWidget(self.list)
        self.chosen = list(chosen)
        self._shown = None
        self.timer = QTimer(self, interval=3000, timeout=self.refresh)  # adapters come and go
        self.timer.start()
        self.refresh()
        self.list.setVisible(not all_networks)

    def value(self) -> tuple[bool, list[str]]:
        return self.all.isChecked(), list(self.chosen)

    def refresh(self):
        nets = network.networks()
        shown = [(n.name, ", ".join(n.addresses)) for n in nets]
        shown += [(name, "") for name in self.chosen if name not in {n.name for n in nets}]
        if shown == self._shown:
            return
        self._shown = shown
        while self.rows.count():
            w = self.rows.takeAt(0).widget()
            if w:
                w.deleteLater()
        for name, addresses in shown:
            box = QCheckBox(f"{name}  ·  {addresses or 'not connected'}")
            box.setChecked(name in self.chosen)
            box.toggled.connect(lambda on, n=name: self._ticked(n, on))
            self.rows.addWidget(box)
        if not shown:
            self.rows.addWidget(label("This computer is not on a network right now.", "hint"))

    def _ticked(self, name: str, on: bool):
        if on and name not in self.chosen:
            self.chosen.append(name)
        elif not on and name in self.chosen:
            self.chosen.remove(name)
        self.changed.emit()

    def _all_toggled(self, on: bool):
        self.list.setVisible(not on)
        self.changed.emit()


class Message(QDialog):
    """A question or message in the app's own colours (the system's message boxes come out light on light with the
    app's dark style sheet on macOS)."""

    def __init__(self, parent, title: str, text: str, buttons: list[tuple[str, str]], detail: str = ""):
        # the window, not the widget asking: a dialog inside a card would take on the card's rules (see-through)
        super().__init__(parent.window() if parent is not None else None)
        self.setObjectName("message")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet(f"QDialog#message {{ background: {theme.BG}; }}")
        self.setWindowTitle(title)
        self.setModal(True)
        self.setMinimumWidth(460)
        self.choice = ""
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 18)
        lay.setSpacing(12)
        lay.addWidget(label(title, "heading"))
        lay.addWidget(label(text, wrap=True))
        if detail:
            lay.addWidget(label(detail, "muted", wrap=True))
        row = QHBoxLayout()
        row.addStretch(1)
        for i, (key, text_) in enumerate(buttons):
            b = button(text_, "primary" if i == len(buttons) - 1 else "",
                       lambda _=False, k=key: (setattr(self, "choice", k), self.accept()))
            row.addWidget(b)
            if i == len(buttons) - 1:
                b.setDefault(True)
        lay.addLayout(row)


def ask(parent, title: str, text: str, yes: str = "OK", no: str = "Cancel", detail: str = "") -> bool:
    m = Message(parent, title, text, [("no", no), ("yes", yes)], detail)
    m.exec()
    return m.choice == "yes"


def tell(parent, title: str, text: str, detail: str = ""):
    Message(parent, title, text, [("ok", "OK")], detail).exec()


KOFI_URL = "https://ko-fi.com/ilovecats4606"


class KofiLink(QWidget):
    """Settings → About: support the project on Ko-fi (left out by building with the Ko-fi option off)."""

    def __init__(self, app_name: str):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 6, 0, 0)
        lay.setSpacing(4)
        row = QHBoxLayout()
        row.addWidget(label(f"Enjoying {app_name}? You can help support my development by buying me a coffee on Ko-fi.", wrap=True), 1)
        row.addWidget(button("Support ilovecats4606 on Ko-Fi", "primary",
                             lambda _=False: QDesktopServices.openUrl(QUrl(KOFI_URL))))
        lay.addLayout(row)
        lay.addWidget(label("Tip: you can hide this by building the app yourself from GitHub with the no-Ko-fi "
                            "flag (see the build instructions).", "hint", wrap=True))

"""The pages of the main window (Mappings is in mappings.py)."""
from __future__ import annotations

import sys
import time
from collections import deque

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (QCheckBox, QGridLayout, QHBoxLayout, QScrollArea, QSpinBox, QTreeWidget,
                               QTreeWidgetItem, QVBoxLayout, QWidget)

from .. import APP_NAME, __version__, build_options, controls, network
from ..api.server import API_VERSION
from . import theme
from .mappings import describe_message
from .updater import UpdateRow
from .parts import MaPicker, MidiInputs, PluginSetup, clear
from .widgets import Card, CopyField, Dot, KofiLink, NetworkChoice, Status, button, label

MONITOR_LINES = 60


class Page(QScrollArea):
    """A scrolling column of cards with a title."""

    def __init__(self, title: str, subtitle: str = ""):
        super().__init__()
        self.setWidgetResizable(True)
        self.setFrameShape(QScrollArea.NoFrame)
        inner = QWidget()
        self.column = QVBoxLayout(inner)
        self.column.setContentsMargins(28, 24, 28, 24)
        self.column.setSpacing(14)
        self.column.addWidget(label(title, "title"))
        if subtitle:
            self.column.addWidget(label(subtitle, "muted", wrap=True))
        self.setWidget(inner)

    def add(self, w):
        self.column.addWidget(w)
        return w

    def finish(self):
        self.column.addStretch(1)


class ConnectionPage(Page):
    def __init__(self, app):
        super().__init__("grandMA3", "OpenMidiEncoders works inside grandMA3 onPC on this computer and gives it "
                                     "real hardware input.")
        card = self.add(Card("Choose grandMA3"))
        card.add(MaPicker(app))
        card = self.add(Card("Plugin"))
        card.add(PluginSetup(app))
        self.finish()


class MidiPage(Page):
    def __init__(self, app):
        super().__init__("MIDI", "Choose the controllers OpenMidiEncoders listens to. What they do is set on the "
                                 "Mappings page.")
        card = self.add(Card("Controllers"))
        card.add(MidiInputs(app))
        card = self.add(Card("Monitor", "What your controllers send, and which mapping used it."))
        self.lines: deque[tuple[str, str, str]] = deque(maxlen=MONITOR_LINES)
        self.view = QTreeWidget()
        self.view.setHeaderLabels(["Message", "Mapped to", "Controller"])
        self.view.setRootIsDecorated(False)
        self.view.setMinimumHeight(220)
        self.view.setFocusPolicy(Qt.NoFocus)
        self.view.setSelectionMode(QTreeWidget.NoSelection)
        self.view.setColumnWidth(0, 260)
        self.view.setColumnWidth(1, 220)
        card.add(self.view)
        row = QHBoxLayout()
        self.pause = QCheckBox("Pause")
        row.addWidget(self.pause)
        row.addStretch(1)
        row.addWidget(button("Clear", on_click=self._clear))
        card.add(row)
        self.finish()
        self.dirty = False
        app.events.midi.connect(self._midi)
        self.timer = QTimer(self, interval=100, timeout=self._paint)  # at most 10 repaints a second
        self.timer.start()

    def _midi(self, port, msg, used):
        if self.pause.isChecked():
            return
        target = ", ".join(controls.parse(b.action).label for b in used) if used else "—"
        self.lines.appendleft((describe_message(msg), target, port))
        self.dirty = True

    def _paint(self):
        if self.dirty and self.isVisible():
            self.dirty = False
            self.view.clear()
            self.view.addTopLevelItems([QTreeWidgetItem(list(line)) for line in self.lines])

    def _clear(self):
        self.lines.clear()
        self.dirty = True


class ActivityPage(Page):
    """Every input that reached grandMA3 (or the plugin), newest first: from MIDI, apps and the window."""
    LINES = 300

    def __init__(self, app):
        super().__init__("Activity", "What OpenMidiEncoders sent to grandMA3: every key press and release, turn, fader "
                                     "move and touch, from your MIDI controllers and from apps such as commandPad.")
        self.app = app
        card = self.add(Card("Inputs"))
        self.lines: deque[tuple[str, ...]] = deque(maxlen=self.LINES)
        self.view = QTreeWidget()
        self.view.setHeaderLabels(["Time", "Control", "What", "From"])
        self.view.setRootIsDecorated(False)
        self.view.setMinimumHeight(360)
        self.view.setFocusPolicy(Qt.NoFocus)
        self.view.setSelectionMode(QTreeWidget.NoSelection)
        self.view.setColumnWidth(0, 90)
        self.view.setColumnWidth(1, 230)
        self.view.setColumnWidth(2, 140)
        card.add(self.view)
        row = QHBoxLayout()
        self.pause = QCheckBox("Pause")
        row.addWidget(self.pause)
        self.count = label("", "hint")
        row.addWidget(self.count)
        row.addStretch(1)
        row.addWidget(button("Clear", on_click=self._clear))
        card.add(row)
        card = self.add(Card("Not sent", "Input grandMA3 did not get, and why."))
        self.errors = QTreeWidget()
        self.errors.setHeaderLabels(["Time", "Reason"])
        self.errors.setRootIsDecorated(False)
        self.errors.setMinimumHeight(120)
        self.errors.setFocusPolicy(Qt.NoFocus)
        self.errors.setSelectionMode(QTreeWidget.NoSelection)
        self.errors.setColumnWidth(0, 90)
        self.error_lines: deque[tuple[str, str]] = deque(maxlen=50)
        card.add(self.errors)
        self.finish()
        self.dirty = False
        self.total = 0
        app.events.engine.connect(self._event)
        self.timer = QTimer(self, interval=100, timeout=self._paint)  # at most 10 repaints a second
        self.timer.start()

    def _event(self, event, payload):
        stamp = time.strftime("%H:%M:%S")
        if event == "activity" and not self.pause.isChecked():
            source, action_id, what = payload
            try:
                name = controls.parse(action_id).label
            except ValueError:
                name = action_id
            self.lines.appendleft((stamp, name, what, self.app.service.client_name(source)))
            self.total += 1
            self.dirty = True
        elif event in ("error", "notice"):
            self.error_lines.appendleft((stamp, str(payload)))
            self.dirty = True

    def _paint(self):
        if self.dirty and self.isVisible():
            self.dirty = False
            self.view.clear()
            self.view.addTopLevelItems([QTreeWidgetItem(list(line)) for line in self.lines])
            self.errors.clear()
            self.errors.addTopLevelItems([QTreeWidgetItem(list(line)) for line in self.error_lines])
            self.count.setText(f"{self.total} inputs since OpenMidiEncoders started")

    def _clear(self):
        self.lines.clear()
        self.error_lines.clear()
        self.dirty = True


class AppsPage(Page):
    def __init__(self, app):
        super().__init__("Apps", "Apps such as commandPad send their keys, encoders and faders to OpenMidiEncoders, "
                                 "which passes them on to grandMA3. Apps never talk to grandMA3 themselves.")
        self.app = app
        card = self.add(Card("Address"))
        card.add(label("Enter this address in the app:", "muted"))
        self.address = CopyField("")
        card.add(self.address)
        self.others = label("", "hint", wrap=True)
        card.add(self.others)
        s = app.settings
        self.lan = QCheckBox("Allow apps on other computers")
        self.lan.setChecked(s.api_lan)
        card.add(self.lan)
        self.networks = NetworkChoice(s.api_all_networks, s.api_networks)
        self.networks.setVisible(s.api_lan)
        card.add(self.networks)
        grid = QGridLayout()
        grid.setColumnStretch(2, 1)
        self.port = QSpinBox(minimum=1024, maximum=65535)
        self.port.setValue(s.api_port)
        self.apply = button("Apply", on_click=self._apply)
        grid.addWidget(label("Port"), 0, 0)
        grid.addWidget(self.port, 0, 1)
        grid.addWidget(self.apply, 0, 3)
        card.add(grid)
        self.error = Status()
        self.error.hide()
        card.add(self.error)
        self.lan.toggled.connect(self._dirty)
        self.lan.toggled.connect(self.networks.setVisible)
        self.networks.changed.connect(self._dirty)
        self.port.valueChanged.connect(self._dirty)

        card = self.add(Card("Connected apps"))
        self.client_rows = QVBoxLayout()
        self.client_rows.setSpacing(8)
        card.add(self.client_rows)
        self.finish()
        self._shown_clients = None
        app.events.clients.connect(self._clients)
        # also read the list every second: it stays right through API restarts and reconnects
        self.client_timer = QTimer(self, interval=1000, timeout=lambda: self._clients(app.service.api.connected))
        self.client_timer.start()
        self._clients(app.service.api.connected)
        self._show_address()
        self._dirty()

    def _show_address(self):
        s = self.app.settings
        self.address.set_text(f"ws://127.0.0.1:{s.api_port}/ws")
        lan = s.api_access.reachable()
        if lan:
            self.others.setText("From other computers: " + ", ".join(
                f"ws://{ip}:{s.api_port}/ws ({name})" for ip, name in lan)
                + ". Apps there can press keys and move faders in grandMA3.")
        elif s.api_lan:
            self.others.setText("Other computers are allowed, but none of the chosen networks is connected.")
        else:
            self.others.setText("Only apps on this computer can connect.")

    def _access(self) -> network.Access:
        all_networks, chosen = self.networks.value()
        return network.Access(self.lan.isChecked(), all_networks, chosen)

    def _dirty(self):
        s = self.app.settings
        self.apply.setEnabled(self._access() != s.api_access or self.port.value() != s.api_port)

    def _apply(self):
        error = self.app.service.restart_api(self.port.value(), self._access())
        self.app.save()
        self.error.setVisible(bool(error))
        if error:
            self.error.set("bad", error)
        self._show_address()
        self._dirty()

    def _clients(self, clients: list):
        if clients == self._shown_clients:
            return
        self._shown_clients = list(clients)
        clear(self.client_rows)
        if not clients:
            self.client_rows.addWidget(label("No app is connected.", "muted"))
            return
        for c in clients:
            row = QHBoxLayout()
            row.setSpacing(10)
            row.addWidget(Dot("ok"), 0, Qt.AlignVCenter)
            row.addWidget(label(c["name"]))
            where = "this computer" if network.is_local(c["address"]) else c["address"]
            if c.get("via"):
                where += f" · {c['via']}"
            row.addWidget(label(where, "hint"), 1)
            self.client_rows.addLayout(row)


class MacSigningCard(Card):
    """macOS: whether grandMA3 is prepared for OpenMidiEncoders, and preparing it or restoring MA's original."""

    def __init__(self, app):
        super().__init__("grandMA3 on this Mac")
        self.app = app
        self.sg = app.signing
        self.status = Status()
        self.card_text = label("", "muted", wrap=True)
        self.add(self.status)
        self.add(self.card_text)
        row = QHBoxLayout()
        self.prepare = button("Prepare…", "primary", lambda _=False: self.sg.prepare(self))
        self.restore = button("Restore original…", on_click=lambda _=False: self.sg.restore(self))
        self.restart = button("Restart grandMA3", "primary", lambda _=False: self.sg.restart(self))
        for b in (self.prepare, self.restore, self.restart):
            row.addWidget(b)
        row.addStretch(1)
        self.add(row)
        self.path = label("", "hint", wrap=True)
        self.add(self.path)
        self.sg.changed.connect(self._show)
        app.scanner.found.connect(lambda _: self._show())
        app.events.engine.connect(lambda event, _: event == "ma" and self._show())
        self._key = None
        self._show()

    def _show(self):
        st = self.sg.state()
        key = (st, self.app.service.injector.status.state)
        if key == self._key:
            return
        self._key = key
        connected = self.app.service.injector.status.state == "connected"
        if st.busy:
            words = {"preparing": "Preparing grandMA3…", "restoring": "Restoring grandMA3's original…",
                     "restarting": "Restarting grandMA3…"}
            state, text = "warn", words[st.busy]
            detail = "macOS may ask for an administrator password." if st.busy != "restarting" else                 "grandMA3 quits and starts again."
        elif not st.installed:
            state, text = "off", "grandMA3 onPC is not installed"
            detail = f"Install grandMA3 onPC {st.version} to use OpenMidiEncoders with it."
        elif st.pending == "prepare":
            state, text = "warn", "Prepared · restart grandMA3 to finish"
            detail = "The running grandMA3 started before it was prepared, so it still keeps OpenMidiEncoders out."
        elif st.pending == "restore":
            state, text = "warn", "Original restored · restart grandMA3 to finish"
            detail = "The running grandMA3 started before the original came back."
        elif st.prepared:
            state = "ok"
            text = "Prepared for OpenMidiEncoders" + (" · connected" if connected else "")
            detail = ("grandMA3 is signed on this Mac so OpenMidiEncoders may work inside it. Restore the original "
                      "to give grandMA3 MA Lighting's own signature back." if st.original_kept else
                      "grandMA3 is signed on this Mac so OpenMidiEncoders may work inside it. The original was not "
                      "kept by this OpenMidiEncoders, so it cannot be restored here; reinstall grandMA3 to get it back.")
        else:
            state, text = "off", "Original (MA Lighting's signature)"
            detail = "OpenMidiEncoders cannot connect until grandMA3 is prepared once."
        self.status.set(state, text)
        self.card_text.setText(detail)
        app_dir = st.path.split(".app/")[0] + ".app" if ".app/" in st.path else st.path
        self.path.setText(app_dir)
        idle = not st.busy
        self.prepare.setVisible(st.installed and not st.prepared)
        self.prepare.setEnabled(idle)
        self.restore.setVisible(st.prepared and st.original_kept)
        self.restore.setEnabled(idle)
        self.restart.setVisible(bool(st.pending) and st.running is not None)
        self.restart.setEnabled(idle)


class SettingsPage(Page):
    restart_onboarding = Signal()

    def __init__(self, app):
        super().__init__("Settings")
        self.app = app
        card = self.add(Card("Window"))
        tray = QCheckBox(f"Keep running in the {theme.TRAY} when the window is closed")
        tray.setChecked(app.settings.close_to_tray)
        tray.toggled.connect(self._tray)
        card.add(tray)
        row = QHBoxLayout()
        row.addWidget(button("Run the setup again", on_click=self.restart_onboarding.emit))
        row.addStretch(1)
        card.add(row)

        if sys.platform == "darwin":
            self.add(MacSigningCard(app))

        card = self.add(Card("About"))
        card.add(label(f"{APP_NAME} {__version__} · for grandMA3 onPC 2.5.1.1", "muted"))
        card.add(label(f"OME API - V{API_VERSION}", "hint"))
        card.add(UpdateRow(app, app.updater))
        if build_options.KOFI:
            card.add(KofiLink(APP_NAME))
        self.finish()

    def _tray(self, on: bool):
        self.app.settings.close_to_tray = on
        self.app.save()

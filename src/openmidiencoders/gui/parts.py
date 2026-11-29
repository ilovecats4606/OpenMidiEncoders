"""Setup parts used both in the onboarding and on the pages: choosing grandMA3, the plugin, MIDI inputs."""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QIntValidator
from PySide6.QtWidgets import QCheckBox, QGridLayout, QHBoxLayout, QLineEdit, QVBoxLayout, QWidget

from .. import __version__
from ..ma import plugin
from ..midi import ports
from .widgets import CopyField, Dot, Status, ask, button, label, ma_state, tell


def instances_now(app):
    """A fresh look at the running grandMA3s (also stored for the app)."""
    from ..ma import instances  # noqa: PLC0415

    try:
        app.instances = instances.find()
    except Exception:
        pass
    return app.instances


def clear(layout):
    while layout.count():
        item = layout.takeAt(0)
        if item.widget():
            item.widget().deleteLater()
        elif item.layout():
            clear(item.layout())
            item.layout().deleteLater()


class MaPicker(QWidget):
    """The running grandMA3 instances, a process ID field and the connection state."""
    def __init__(self, app, show_auto: bool = True):
        super().__init__()
        self.app = app
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)

        top = QHBoxLayout()
        self.status = Status()
        self.disconnect = button("Disconnect", on_click=app.disconnect_ma)
        top.addWidget(self.status, 1)
        top.addWidget(self.disconnect)
        lay.addLayout(top)

        self.rows = QVBoxLayout()
        self.rows.setSpacing(6)
        lay.addLayout(self.rows)

        pid = QHBoxLayout()
        pid.addWidget(label("Or enter a process ID", "muted"))
        self.pid = QLineEdit()
        self.pid.setPlaceholderText("PID")
        self.pid.setValidator(QIntValidator(1, 10_000_000))
        self.pid.setFixedWidth(110)
        self.pid.returnPressed.connect(self._connect_pid)
        pid.addWidget(self.pid)
        pid.addWidget(button("Connect", on_click=self._connect_pid))
        pid.addStretch(1)
        lay.addLayout(pid)

        if show_auto:
            self.auto = QCheckBox("Connect automatically when grandMA3 starts (if only one is running)")
            self.auto.setChecked(app.settings.follow_restarts)
            self.auto.toggled.connect(app.set_auto_connect)
            lay.addWidget(self.auto)

        self._shown = None
        app.signing.changed.connect(lambda: self._instances(self.app.instances, force=True))
        app.events.engine.connect(self._event)
        app.scanner.found.connect(self._instances)
        self._instances(app.instances)
        self._update_status()

    def _event(self, event, _):
        if event == "ma":
            self._update_status()
            self._instances(self.app.instances, force=True)

    def _update_status(self):
        st = self.app.service.injector.status
        inst = next((i for i in self.app.instances if i.pid == st.pid), None)
        text = st.text
        if st.state == "locked" and inst is not None and inst.restart_needed:
            text = "grandMA3 is prepared. Restart it to connect."
        self.status.set(ma_state(st.state), text)
        # only while there is something to let go of (not after grandMA3 quit, or before anything was chosen)
        self.disconnect.setVisible(st.state in ("connecting", "starting", "connected"))

    def _instances(self, found, force: bool = False):
        sg = self.app.signing
        key = [(i.pid, i.title, i.attachable, i.restart_needed, i.pid in sg.restored, sg.busy) for i in found]
        if key == self._shown and not force:
            return
        self._shown = key
        clear(self.rows)
        if not found:
            self.rows.addWidget(label("A grandMA3 instance could not be found running on this computer. Make sure it's running; otherwise you can enter it's process ID instead.", "muted", wrap=True))
            return
        st = self.app.service.injector.status
        for inst in found:
            self.rows.addWidget(self._row(inst, st))

    def _row(self, inst, st) -> QWidget:
        w = QWidget()
        w.setObjectName("instance")
        w.setStyleSheet("#instance { background: #2b2d32; border-radius: 6px; }")
        row = QHBoxLayout(w)
        row.setContentsMargins(12, 8, 8, 8)
        text = QVBoxLayout()
        text.setSpacing(1)
        text.addWidget(label(f"grandMA3 onPC {inst.version}" if inst.version else "grandMA3", "heading"))
        bits = [f"Show “{inst.show}”"] if inst.show else []
        bits.append(f"PID {inst.pid}")
        text.addWidget(label(" · ".join(bits), "hint"))
        row.addLayout(text, 1)
        mine = st.pid == inst.pid
        sg = self.app.signing
        if sg.busy:  # macOS: preparing, restoring or restarting
            words = {"preparing": "Preparing grandMA3…", "restoring": "Restoring the original…",
                     "restarting": "Restarting grandMA3…"}
            row.addWidget(label(words[sg.busy], "hint"))
        elif inst.restart_needed:  # macOS: prepared, but this grandMA3 started before that
            row.addWidget(label("Prepared · restart grandMA3 to finish", "hint"))
            row.addWidget(button("Restart grandMA3", "primary", lambda _=False, i=inst: sg.restart(self, i)))
        elif inst.pid in sg.restored:  # macOS: the original is back, this grandMA3 still runs the prepared one
            row.addWidget(label("Original restored · restart grandMA3 to finish", "hint"))
            row.addWidget(button("Restart grandMA3", lambda _=False, i=inst: sg.restart(self, i)))
        elif not inst.attachable:  # macOS: a stock grandMA3 keeps OpenMidiEncoders out until it is prepared
            row.addWidget(label("Needs to be prepared once", "hint"))
            row.addWidget(button("Prepare…", "primary", lambda _=False: sg.prepare(self)))
        elif mine and st.state in ("connected", "connecting", "starting"):
            words = {"connected": "Connected", "connecting": "Connecting…", "starting": "grandMA3 is starting…"}
            row.addWidget(Status(words[st.state], ma_state(st.state)), 0, Qt.AlignRight)
        elif inst.version and not inst.supported:
            row.addWidget(label(f"Version {inst.version} is not supported", "hint"))
        else:
            row.addWidget(button("Connect", "primary", lambda _=False, p=inst.pid: self.app.connect_ma(p)))
        return w

    def _connect_pid(self):
        if self.pid.text().isdigit():
            self.app.connect_ma(int(self.pid.text()))
            self.pid.clear()


class PluginSetup(QWidget):
    """Install the plugin files, then the two grandMA3 commands to import and start it."""

    def __init__(self, app):
        super().__init__()
        self.app = app
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        self.status = Status()
        lay.addWidget(self.status)
        lay.addWidget(label("The plugin moves executor faders and tells OpenMidiEncoders the fader page and positions. If the plugin does not run, keys, encoders and knobs will still work.", "muted", wrap=True))

        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(8)
        grid.setColumnStretch(1, 1)
        self.install = button("Install", on_click=self._install)
        grid.addWidget(self._step(1), 0, 0, Qt.AlignTop)
        grid.addWidget(label("Copy the plugin into grandMA3’s plugin library on this computer."), 0, 1)
        grid.addWidget(self.install, 0, 2)
        grid.addWidget(self._step(2), 1, 0, Qt.AlignTop)
        grid.addWidget(label("In grandMA3, import it into the show. Type this on the command line:", wrap=True), 1, 1, 1, 2)
        grid.addWidget(CopyField(plugin.IMPORT_COMMAND), 2, 1, 1, 2)
        grid.addWidget(self._step(3), 3, 0, Qt.AlignTop)
        grid.addWidget(label("Start it:"), 3, 1, 1, 2)
        grid.addWidget(CopyField(plugin.START_COMMAND), 4, 1, 1, 2)
        lay.addLayout(grid)
        self.update_hint = label("", "hint", wrap=True)
        lay.addWidget(self.update_hint)
        lay.addWidget(label("You'll need to import it once in your showfile. After loading a show or restarting grandMA3, you'll need to run it.",
                            "hint", wrap=True))

        app.events.engine.connect(lambda e, _: self.refresh() if e in ("plugin", "ma") else None)
        self.refresh()

    @staticmethod
    def _step(n: int):
        w = label(str(n), "heading")
        w.setFixedWidth(16)
        return w

    def refresh(self):
        engine = self.app.service.engine
        version = engine.report.version
        if engine.plugin_running and version == __version__:
            self.status.set("ok", f"The plugin is running (version {version})")
        elif engine.plugin_running:
            self.status.set("warn", f"grandMA3 runs an older plugin ({version or 'unknown version'}). Install, then "
                                    "import it again.")
        elif not self.app.service.injector.status.ready:
            self.status.set("off", "The plugin is not running. Connect to grandMA3 first.")
        else:
            self.status.set("warn", "The plugin is not running")
        files = plugin.installed()
        self.install.setText("Installed" if files else "Install")
        self.install.setEnabled(not files)
        old = engine.plugin_running and version != __version__
        self.update_hint.setText('An older plugin is in this show: delete it first with Delete Plugin '
                                 '"OpenMidiEncoders", then import and start it again.' if old else "")
        self.update_hint.setVisible(old)

    def _install(self):
        try:
            plugin.install()
        except OSError as e:
            self.status.set("bad", f"Could not copy the plugin: {e.strerror or e}")
            return
        self.refresh()


class MidiInputs(QWidget):
    """A checkbox per MIDI input port; checked ports are listened to."""

    def __init__(self, app):
        super().__init__()
        self.app = app
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        self.rows = QVBoxLayout()
        self.rows.setSpacing(6)
        lay.addLayout(self.rows)
        self._shown = None
        self.timer = QTimer(self, interval=2000, timeout=self.refresh)
        self.timer.start()
        self.refresh()

    def refresh(self):
        present = ports.available()
        chosen = self.app.settings.midi_inputs
        names = list(present) + [c for c in chosen if not ports.resolve(c, present)]
        midi = self.app.service.midi
        state = [(n, n in chosen or any(ports.resolve(c, [n]) for c in chosen), midi.is_open(n), midi.errors.get(n, ""))
                 for n in names]
        if state == self._shown:
            return
        self._shown = state
        clear(self.rows)
        if not names:
            self.rows.addWidget(label("No MIDI controller found.",
                                      "muted", wrap=True))
            return
        for name, checked, is_open, error in state:
            row = QHBoxLayout()
            box = QCheckBox(name)
            box.setChecked(checked)
            box.toggled.connect(lambda on, n=name: self._toggle(n, on))
            row.addWidget(box, 1)
            if checked:
                dot, text = ("ok", "Listening") if is_open else ("bad" if error and error != "not connected" else "off",
                                                                  error.capitalize() if error else "Not connected")
                status = QHBoxLayout()
                status.setSpacing(6)
                status.addWidget(Dot(dot), 0, Qt.AlignVCenter)
                status.addWidget(label(text, "hint"))
                row.addLayout(status)
            self.rows.addLayout(row)

    def _toggle(self, name: str, on: bool):
        chosen = [c for c in self.app.settings.midi_inputs if not ports.resolve(c, [name])]
        if on:
            chosen.append(name)
        self.app.service.set_midi_inputs(chosen)
        self.app.save()
        self._shown = None
        self.refresh()

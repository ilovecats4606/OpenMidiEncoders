"""First-start setup: connect to grandMA3, add the plugin, choose a MIDI controller. Every step can be
skipped; the same controls are on the pages of the main window."""
from __future__ import annotations

from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QStackedWidget, QVBoxLayout, QWidget

from .. import APP_NAME
from . import theme
from .icon import app_icon
from .parts import MaPicker, MidiInputs, PluginSetup
from .widgets import Status, button, label, ma_state


class Step(QWidget):
    def __init__(self, title: str, intro: str = "", body: QWidget | None = None, hint: str = "", icon: bool = False):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)
        if icon:
            logo = QLabel()
            logo.setPixmap(app_icon().pixmap(56, 56))
            lay.addWidget(logo)
        self.title = label(title, "title")
        lay.addWidget(self.title)
        if intro:
            lay.addWidget(label(intro, "muted", wrap=True))
        if body:
            lay.addSpacing(4)
            lay.addWidget(body)
        lay.addStretch(1)
        if hint:
            lay.addWidget(label(hint, "hint", wrap=True))


class Onboarding(QDialog):
    NAMES = ["grandMA3", "Plugin", "Controller"]

    def __init__(self, app, parent=None):
        super().__init__(parent)
        self.app = app
        self.setWindowTitle(f"Set up {APP_NAME}")
        self.setModal(True)
        self.resize(640, 540)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 22, 28, 20)
        lay.setSpacing(18)

        self.crumbs = QHBoxLayout()
        self.crumbs.setSpacing(18)
        self.crumb_labels: list[QLabel] = []
        for i, name in enumerate(self.NAMES, 1):
            c = QLabel(f"{i}  {name}")
            self.crumb_labels.append(c)
            self.crumbs.addWidget(c)
        self.crumbs.addStretch(1)
        lay.addLayout(self.crumbs)

        self.stack = QStackedWidget()
        lay.addWidget(self.stack, 1)
        self.stack.addWidget(Step(
            f"Welcome to {APP_NAME}",
            "OpenMidiEncoders lets MIDI controllers and apps using the OME API such as commandPad work with grandMA3 onPC like console "
            "hardware to control keys, encoders, the level wheel, executor knobs and faders.\n\n"
            "Setup has three short steps: connect to grandMA3, add the plugin, and choose your MIDI controller. "
            "You can skip any of them and do it later.", icon=True))
        self.stack.addWidget(Step("Connect to grandMA3", "Choose the grandMA3 onPC to work with. (If you're just setting up OpenMidiEncoders, you can skip this step and connect later.)",
                                  MaPicker(app, show_auto=False), "grandMA3 has to run on this computer."))
        self.stack.addWidget(Step("Add the plugin", "", PluginSetup(app)))
        self.stack.addWidget(Step("Choose your MIDI controller", "Tick the controllers to listen to.",
                                  MidiInputs(app), "No controller? Skip this step - apps using the OME API work without one."))
        self.summary = QVBoxLayout()
        summary = QWidget()
        summary.setLayout(self.summary)
        self.summary.setContentsMargins(0, 0, 0, 0)
        self.summary.setSpacing(10)
        self.last = Step("", "", summary,
                         "Next, link the controls on your controller to grandMA3 on the Mappings page.\n"
                         f"apps using the OME API connect to ws://127.0.0.1:{app.settings.api_port}/ws")
        self.stack.addWidget(self.last)

        nav = QHBoxLayout()
        self.skip = button("Skip setup", "link", self.finish)
        nav.addWidget(self.skip)
        nav.addStretch(1)
        self.back = button("Back", on_click=lambda: self.go(-1))
        self.next = button("Next", "primary", lambda: self.go(1))
        nav.addWidget(self.back)
        nav.addWidget(self.next)
        lay.addLayout(nav)

        app.events.engine.connect(lambda e, _: self._update() if e in ("ma", "plugin") else None)
        self._update()

    def _done(self, step: int) -> bool:
        s = self.app.service
        return {1: s.injector.status.ready, 2: s.engine.plugin_running, 3: bool(self.app.settings.midi_inputs)}.get(step, True)

    def go(self, delta: int):
        i = self.stack.currentIndex() + delta
        if i >= self.stack.count():
            self.finish()
            return
        self.stack.setCurrentIndex(max(0, i))
        if i == self.stack.count() - 1:
            self._fill_summary()
        self._update()

    def _update(self):
        i = self.stack.currentIndex()
        last = i == self.stack.count() - 1
        self.back.setVisible(0 < i)
        self.skip.setVisible(not last)
        self.next.setText("Get started" if i == 0 else "Finish" if last else "Next" if self._done(i) else "Skip this step")
        for n, c in enumerate(self.crumb_labels, 1):
            color = theme.ACCENT if n == i else theme.TEXT if n < i else theme.MUTED
            c.setStyleSheet(f"color: {color}; font-weight: {600 if n == i else 400};")

    def _fill_summary(self):
        while self.summary.count():
            w = self.summary.takeAt(0).widget()
            if w:
                w.deleteLater()
        s = self.app.service
        st = s.injector.status
        self.last.title.setText("You’re ready" if st.ready else "Almost there")
        if not st.ready:
            self.summary.addWidget(label("Connect to grandMA3 on the grandMA3 page whenever it is running.", "muted",
                                         wrap=True))
        self.summary.addWidget(Status(st.text if st.state != "off" else "grandMA3: not connected yet",
                                      ma_state(st.state)))
        self.summary.addWidget(Status("Plugin is running" if s.engine.plugin_running else "Plugin: not running yet",
                                      "ok" if s.engine.plugin_running else "off"))
        n = len(s.midi.open_ports)
        self.summary.addWidget(Status(f"Listening to {n} MIDI controller{'s' if n != 1 else ''}" if n
                                      else "MIDI: no controller chosen", "ok" if n else "off"))

    def finish(self):
        self.app.settings.onboarding_done = True
        self.app.save()
        self.accept()

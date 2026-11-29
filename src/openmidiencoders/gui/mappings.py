"""The Mappings page: which MIDI control does which grandMA3 action. New mappings are learned: pick the
action, then press or move the control."""
from __future__ import annotations

import time

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QFormLayout,
                               QHBoxLayout, QHeaderView, QLineEdit, QSizePolicy, QSpinBox, QTableWidget, QTableWidgetItem,
                               QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from .. import controls
from ..midi.mapping import MODES, Binding, guess, modes_for
from . import theme
from .widgets import Card, button, label

FLASH = 0.25  # s a row lights up when its control is used
MESSAGES = {"note": "Note", "cc": "Control change (CC)", "pitchbend": "Pitch bend"}
WAITING = {"button": "Press the button on your MIDI controller.",
           "relative": "Turn the encoder or knob on your MIDI controller.",
           "absolute": "Move the fader on your MIDI controller."}


def describe_message(msg) -> str:
    ch = f"ch {msg.channel + 1}" if hasattr(msg, "channel") else ""
    if msg.type in ("note_on", "note_off"):
        return f"Note {msg.note} · {ch} · velocity {msg.velocity if msg.type == 'note_on' else 0}"
    if msg.type == "control_change":
        return f"CC {msg.control} · {ch} · value {msg.value}"
    if msg.type == "pitchwheel":
        return f"Pitch bend · {ch} · {msg.pitch + 8192}"
    return msg.type


class ActionPicker(QDialog):
    """Choose a grandMA3 action from the catalogue, or type an action id."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Choose a grandMA3 control")
        self.resize(460, 560)
        self.choice = ""
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 18, 18, 18)
        lay.setSpacing(10)
        lay.addWidget(label("What should the MIDI control do in grandMA3?", "heading"))
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search, or type an action such as fader:115")
        self.search.textChanged.connect(self._filter)
        self.search.returnPressed.connect(self._accept)
        lay.addWidget(self.search)
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setIndentation(14)
        self.tree.itemDoubleClicked.connect(lambda *_: self._accept())
        self.tree.currentItemChanged.connect(lambda *_: self._enable())
        lay.addWidget(self.tree, 1)
        self.groups: dict[str, QTreeWidgetItem] = {}
        for a in controls.catalogue():
            self._add(a)
        self.custom = None
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(button("Cancel", on_click=self.reject))
        self.ok = button("Next", "primary", self._accept)
        buttons.addWidget(self.ok)
        lay.addLayout(buttons)
        self._enable()
        self.search.setFocus()

    def _add(self, a: controls.Action, top: bool = False) -> QTreeWidgetItem:
        if top:
            item = QTreeWidgetItem([a.label])
            self.tree.insertTopLevelItem(0, item)
        else:
            group = self.groups.get(a.group)
            if group is None:
                group = self.groups[a.group] = QTreeWidgetItem([a.group])
                group.setFlags(Qt.ItemIsEnabled)
                self.tree.addTopLevelItem(group)
            item = QTreeWidgetItem(group, [a.label])
        item.setData(0, Qt.UserRole, a.id)
        item.setToolTip(0, a.id)
        return item

    def _filter(self, text: str):
        text = text.strip().lower()
        if self.custom is not None:
            self.tree.takeTopLevelItem(self.tree.indexOfTopLevelItem(self.custom))
            self.custom = None
        for group in self.groups.values():
            shown = 0
            for i in range(group.childCount()):
                child = group.child(i)
                hit = not text or text in child.text(0).lower() or text in child.data(0, Qt.UserRole)
                child.setHidden(not hit)
                shown += hit
            group.setHidden(not shown)
            group.setExpanded(bool(text))
        hits = [c for g in self.groups.values() for c in (g.child(i) for i in range(g.childCount()))
                if not c.isHidden() and c.flags() & Qt.ItemIsSelectable]
        if len(hits) == 1:
            self.tree.setCurrentItem(hits[0])
        try:
            a = controls.parse(text)
        except ValueError:
            return
        if not any(self._find(a.id)):
            self.custom = self._add(a, top=True)
            self.tree.setCurrentItem(self.custom)

    def _find(self, action_id: str):
        for group in self.groups.values():
            for i in range(group.childCount()):
                if group.child(i).data(0, Qt.UserRole) == action_id:
                    yield group.child(i)

    def _enable(self):
        item = self.tree.currentItem()
        self.ok.setEnabled(bool(item and item.data(0, Qt.UserRole)))

    def _accept(self):
        item = self.tree.currentItem()
        if item and item.data(0, Qt.UserRole):
            self.choice = item.data(0, Qt.UserRole)
            self.accept()


class LearnDialog(QDialog):
    """Waits for a MIDI message, fills in the mapping from it; every field can also be set by hand."""

    learned = Signal(str, object)
    go_to_midi = Signal()

    def __init__(self, app, binding: Binding, others: list[Binding], parent=None):
        super().__init__(parent)
        self.app = app
        self.binding = binding
        self.others = others
        self.action = controls.parse(binding.action)
        self.setWindowTitle("Learn MIDI")
        self.resize(480, 0)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 20, 20, 20)
        lay.setSpacing(12)
        lay.addWidget(label(self.action.label, "title"))
        self.prompt = label(WAITING[self.action.input], wrap=True)
        lay.addWidget(self.prompt)
        self.heard = label("Waiting for MIDI…", "muted")
        lay.addWidget(self.heard)
        if not app.service.midi.open_ports:
            row = QHBoxLayout()
            row.addWidget(label("No MIDI controller is selected yet.", "hint"))
            row.addWidget(button("Choose a controller", "link", self._to_midi))
            row.addStretch(1)
            lay.addLayout(row)

        form = QFormLayout()
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(8)
        self.message = QComboBox()
        for k, v in MESSAGES.items():
            self.message.addItem(v, k)
        self.number = QSpinBox(minimum=0, maximum=127)
        self.channel = QSpinBox(minimum=0, maximum=16, specialValueText="Any")
        self.mode = QComboBox()
        for m in modes_for(self.action.input):
            self.mode.addItem(MODES[m][0], m)
        self.scale = QDoubleSpinBox(minimum=0.1, maximum=16, singleStep=0.5, decimals=1, suffix=" ×")
        self.port = QComboBox()
        form.addRow("Message", self.message)
        form.addRow("Number", self.number)
        form.addRow("Channel", self.channel)
        form.addRow("Reads as", self.mode)
        if self.action.input == "relative":
            form.addRow("Speed", self.scale)
        form.addRow("Controller", self.port)
        lay.addLayout(form)
        self.conflict = label("", "hint", wrap=True)
        lay.addWidget(self.conflict)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(button("Cancel", on_click=self.reject))
        self.save = button("Save", "primary", self.accept)
        buttons.addWidget(self.save)
        lay.addLayout(buttons)

        self._fill(binding)
        for w in (self.message, self.mode, self.port):
            w.currentIndexChanged.connect(self._changed)
        for w in (self.number, self.channel):
            w.valueChanged.connect(self._changed)
        self.last_control = None
        self.learned.connect(self._learned)
        app.service.router.learning = self.learned.emit
        self._changed()

    def _fill(self, b: Binding):
        self.message.setCurrentIndex(max(0, self.message.findData(b.message)))
        self.number.setValue(b.number)
        self.channel.setValue(b.channel)
        self.mode.setCurrentIndex(max(0, self.mode.findData(b.mode)))
        self.scale.setValue(b.scale)
        self.port.clear()
        self.port.addItem("Any controller", "")
        for p in sorted(set(self.app.settings.midi_inputs) | set(self.app.service.midi.open_ports) | {b.port} - {""}):
            self.port.addItem(p, p)
        self.port.setCurrentIndex(max(0, self.port.findData(b.port)))

    def _learned(self, port: str, msg):
        control = (msg.type.replace("note_off", "note_on"), getattr(msg, "note", getattr(msg, "control", -1)),
                   getattr(msg, "channel", 0), port)
        released = msg.type == "note_off" or getattr(msg, "velocity", 1) == 0 or getattr(msg, "value", 1) == 0
        if released and control == self.last_control:
            return  # the release of the button just learned
        self.last_control = control
        self.heard.setText(f"Heard {describe_message(msg)}")
        g = guess(self.action.id, port, msg)
        g.scale = self.scale.value()
        self._fill(g)
        self.prompt.setText("Got it. Check the fields below, or use another control to learn that one instead.")

    def _changed(self):
        self.number.setEnabled(self.message.currentData() != "pitchbend")
        b = self.result_binding()
        clash = [o for o in self.others if o.id != self.binding.id and o.message == b.message
                 and (o.number == b.number or b.message == "pitchbend")
                 and (not o.channel or not b.channel or o.channel == b.channel)
                 and (not o.port or not b.port or o.port == b.port)]
        names = ", ".join(controls.parse(o.action).label for o in clash[:3])
        self.conflict.setText(f"This control is also mapped to {names}. Both will run." if clash else "")
        self.conflict.setVisible(bool(clash))

    def result_binding(self) -> Binding:
        return Binding(self.action.id, self.message.currentData(), self.number.value(), self.channel.value(),
                       self.mode.currentData(), self.port.currentData() or "", self.scale.value(),
                       self.binding.enabled, self.binding.id)

    def _to_midi(self):
        self.go_to_midi.emit()
        self.reject()

    def done(self, r):
        self.app.service.router.learning = None
        super().done(r)


class MappingsPage(QWidget):
    go_to_midi = Signal()

    def __init__(self, app):
        super().__init__()
        self.app = app
        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 24, 28, 24)
        lay.setSpacing(14)
        head = QHBoxLayout()
        head.addWidget(label("Mappings", "title"))
        head.addStretch(1)
        head.addWidget(button("Add mapping", "primary", self.add))
        lay.addLayout(head)
        lay.addWidget(label("Each mapping links a control on your MIDI controller to a grandMA3 key, encoder, knob "
                            "or fader.", "muted", wrap=True))

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["grandMA3", "MIDI", "Reads as", "On", ""])
        self.table.verticalHeader().hide()
        self.table.setShowGrid(False)
        self.table.setSelectionMode(QAbstractItemView.NoSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setFocusPolicy(Qt.NoFocus)
        h = self.table.horizontalHeader()
        h.setSectionResizeMode(0, QHeaderView.Stretch)
        h.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        h.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        h.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        h.setSectionResizeMode(4, QHeaderView.ResizeToContents)
        h.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.table.verticalHeader().setDefaultSectionSize(40)
        self.table.cellDoubleClicked.connect(lambda row, _: self.edit(self.app.settings.bindings[row]))
        lay.addWidget(self.table, 1)

        self.empty = Card()
        self.empty.add(label("No mappings yet", "heading"))
        self.empty.add(label("Add one, choose what it does in grandMA3, then press or move the control on your "
                             "MIDI controller.", "muted", wrap=True))
        self.empty.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        lay.addWidget(self.empty)
        lay.addStretch(0)  # takes the room while the table is hidden

        self.flash: dict[str, float] = {}
        self.flash_timer = QTimer(self, interval=60, timeout=self._paint_flash)
        app.events.midi.connect(self._midi)
        self.rebuild()

    # ---- table ----------------------------------------------------------------------------------
    def rebuild(self):
        bindings = self.app.settings.bindings
        self.table.setRowCount(len(bindings))
        for row, b in enumerate(bindings):
            try:
                a = controls.parse(b.action)
                name = a.label
            except ValueError:
                name = b.action
            self.table.setItem(row, 0, QTableWidgetItem(name))
            midi = b.describe() + (f" · {b.port}" if b.port else "")
            self.table.setItem(row, 1, QTableWidgetItem(midi))
            mode = MODES.get(b.mode, (b.mode,))[0]
            if b.mode not in ("note", "cc_button", "absolute") and b.scale != 1:
                mode += f" · {b.scale:g}×"
            self.table.setItem(row, 2, QTableWidgetItem(mode))
            on = QCheckBox()
            on.setChecked(b.enabled)
            on.toggled.connect(lambda v, bb=b: self._enable(bb, v))
            self.table.setCellWidget(row, 3, self._centered(on))
            tools = QWidget()
            t = QHBoxLayout(tools)
            t.setContentsMargins(4, 0, 4, 0)
            t.setSpacing(4)
            t.addWidget(button("Edit", "link", lambda _=False, bb=b: self.edit(bb)))
            t.addWidget(button("Remove", "link", lambda _=False, bb=b: self.remove(bb)))
            self.table.setCellWidget(row, 4, tools)
        self.table.setVisible(bool(bindings))
        self.empty.setVisible(not bindings)

    @staticmethod
    def _centered(w) -> QWidget:
        box = QWidget()
        lay = QHBoxLayout(box)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(w, 0, Qt.AlignCenter)
        return box

    # ---- editing --------------------------------------------------------------------------------
    def add(self):
        picker = ActionPicker(self.window())
        if picker.exec() != QDialog.Accepted:
            return
        a = controls.parse(picker.choice)
        mode = modes_for(a.input)[0]
        draft = Binding(a.id, "cc" if a.input != "button" else "note", 0, 0, mode)
        self._learn(draft, new=True)

    def edit(self, b: Binding):
        self._learn(b, new=False)

    def _learn(self, b: Binding, new: bool):
        dlg = LearnDialog(self.app, b, self.app.settings.bindings, self.window())
        dlg.go_to_midi.connect(self.go_to_midi)
        if dlg.exec() != QDialog.Accepted:
            return
        result = dlg.result_binding()
        bindings = self.app.settings.bindings
        if new:
            bindings.append(result)
        else:
            bindings[bindings.index(b)] = result
        self.app.save()
        self.rebuild()

    def remove(self, b: Binding):
        self.app.settings.bindings.remove(b)
        self.app.save()
        self.rebuild()

    def _enable(self, b: Binding, on: bool):
        b.enabled = on
        self.app.save()

    # ---- live feedback --------------------------------------------------------------------------
    def _midi(self, _port, _msg, used):
        now = time.monotonic()
        for b in used:
            self.flash[b.id] = now
        if used and not self.flash_timer.isActive():
            self.flash_timer.start()

    def _paint_flash(self):
        now = time.monotonic()
        lit = {k for k, t in self.flash.items() if now - t < FLASH}
        for row, b in enumerate(self.app.settings.bindings):
            item = self.table.item(row, 1)
            if item:
                item.setForeground(QColor(theme.ACCENT if b.id in lit else theme.TEXT))
        if not lit:
            self.flash.clear()
            self.flash_timer.stop()

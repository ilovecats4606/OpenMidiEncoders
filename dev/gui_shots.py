"""Dev helper, get pics of app
usage: python dev/gui_shots.py <out folder>"""
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["APPDATA"] = tempfile.mkdtemp()  # fresh settings
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))


class FakeFrida:
    """No grandMA3: nothing to find, nothing to attach to."""

    class _Device:
        def enumerate_processes(self):
            return []

    def get_local_device(self):
        return self._Device()

    def attach(self, pid):
        raise RuntimeError("unable to find process with pid %d" % pid)


import openmidiencoders.ma.instances as instances  # noqa: E402

_find = instances.find
instances.find = lambda frida_module=None: _find(FakeFrida())

from PySide6.QtWidgets import QApplication  # noqa: E402

from openmidiencoders.gui import app as gui  # noqa: E402
from openmidiencoders.gui import theme  # noqa: E402
from openmidiencoders.gui.onboarding import Onboarding  # noqa: E402
from openmidiencoders.midi.mapping import Binding  # noqa: E402

out = Path(sys.argv[1] if len(sys.argv) > 1 else "shots")
out.mkdir(parents=True, exist_ok=True)
qapp = QApplication(sys.argv)
qapp.setStyleSheet(theme.STYLE)
app = gui.App(qapp)
app.service.injector._frida = FakeFrida()
w = app.window
w.resize(1000, 680)
w.show()
for title in w.pages:
    w.show_page(title)
    qapp.processEvents()
    w.grab().save(str(out / f"page_{title}.png"))
app.settings.bindings += [Binding("key:STORE", "note", 36, 1, "note"), Binding("encoder:1:inner", "cc", 16, 1, "twos"),
                          Binding("fader:201", "cc", 0, 1, "absolute", "nanoKONTROL2 1")]
w.pages["Mappings"].rebuild()
w.show_page("Mappings")
qapp.processEvents()
w.grab().save(str(out / "page_Mappings_filled.png"))
ob = Onboarding(app, w)
ob.show()
for i in range(ob.stack.count()):
    ob.stack.setCurrentIndex(i)
    if i == ob.stack.count() - 1:
        ob._fill_summary()
    ob._update()
    qapp.processEvents()
    ob.grab().save(str(out / f"onboarding_{i}.png"))
app.quit()
print("ok", out)

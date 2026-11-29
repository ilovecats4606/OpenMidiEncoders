"""Dev helper
usage: python dev/agent_call.py '<events json>' [wait s] ['<events json>' ...]
   e.g. python dev/agent_call.py '[["k",9,1]]' 0.05 '[["k",9,0]]'"""
import json
import sys
import time
from pathlib import Path

import frida

AGENT = Path(__file__).resolve().parents[1] / "src" / "openmidiencoders" / "ma" / "agent.js"
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from openmidiencoders.ma import instances  # noqa: E402

pid = instances.find(frida)[0].pid
session = frida.attach(pid)
if sys.platform == "darwin":  # Frida leaves redirects into its unloaded agent behind (see ma/macos.py)
    from openmidiencoders.ma import macos  # noqa: E402
    _cleanup = lambda: macos.remove_redirects(session, pid)  # noqa: E731
else:
    _cleanup = lambda: []  # noqa: E731
script = session.create_script(AGENT.read_text(encoding="utf-8"))
script.load()
_cleanup()  # after the agent is in: its redirects are taken out at once
try:
    for a in sys.argv[1:]:
        try:
            time.sleep(float(a))
        except ValueError:
            print(a, "->", script.exports_sync.events(json.loads(a)), flush=True)
finally:
    script.unload()
    session.detach()

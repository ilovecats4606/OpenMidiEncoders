"""Dev helper: load a Frida script into the running grandMA3 and print what it sends.
usage: python dev/frida_run.py <script.js> [seconds]   (send(...) payloads are printed as JSON lines)"""
import json
import sys
import time

import frida
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from openmidiencoders.ma import instances  # noqa: E402

pid = instances.find(frida)[0].pid
session = frida.attach(pid)
if sys.platform == "darwin":  # Frida leaves redirects into its unloaded agent behind (see ma/macos.py)
    from openmidiencoders.ma import macos  # noqa: E402
    _cleanup = lambda: macos.remove_redirects(session, pid)  # noqa: E731
else:
    _cleanup = lambda: []  # noqa: E731
script = session.create_script(open(sys.argv[1], encoding="utf-8").read())
script.on("message", lambda m, d: print(json.dumps(m.get("payload", m)), flush=True))
script.load()
_cleanup()  # after the agent is in: its redirects are taken out at once
try:
    time.sleep(float(sys.argv[2]) if len(sys.argv) > 2 else 10)
finally:
    script.unload()
    session.detach()

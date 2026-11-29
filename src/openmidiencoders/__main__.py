"""OpenMidiEncoders

    OpenMidiEncoders                 the app (window, onboarding on first start)
        --minimized                  start in the notification area / menu bar (used when starting with the computer)
    OpenMidiEncoders --headless      no window: connects to grandMA3 and serves MIDI and the API
        --pid N                      the grandMA3 to connect to (default: the only one running)
"""
from __future__ import annotations

import argparse
import sys
import time

from . import APP_NAME, __version__


def headless(pid: int | None) -> int:
    # a console in another code page (e.g. cp932) cannot print every character: never fail on that
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    from .config import Settings
    from .ma import instances
    from .service import Service

    settings = Settings.load()
    service = Service(settings)
    service.engine.subscribe(lambda e, p: print(f"[{e}] {p}", flush=True) if e in ("ma", "plugin", "notice", "error") else None)
    service.start()
    if service.api.error:
        print(service.api.error)
    else:
        print(f"{APP_NAME} {__version__} API on {service.api.address}", flush=True)
    if pid is None:
        found = instances.find()
        if len(found) != 1:
            print("Start exactly one grandMA3 or pass --pid. Running:", [i.describe() for i in found])
            service.stop()
            return 1
        pid = found[0].pid
    service.connect(pid)
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    service.stop()
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog=APP_NAME, description="grandMA3 hardware input from MIDI and apps")
    ap.add_argument("--headless", action="store_true", help="run without a window")
    ap.add_argument("--pid", type=int, help="grandMA3 process to connect to (headless)")
    ap.add_argument("--minimized", action="store_true", help="start in the notification area (Windows) / menu bar (macOS)")
    ap.add_argument("--version", action="version", version=f"{APP_NAME} {__version__}")
    args = ap.parse_args(argv)
    if args.headless:
        return headless(args.pid)
    from .gui.app import run

    return run(minimized=args.minimized)


if __name__ == "__main__":
    sys.exit(main())

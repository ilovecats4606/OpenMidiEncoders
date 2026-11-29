"""Dev helper
usage: python dev/midi_send.py <port> note:36 note:36:0 cc:16:1 pb:8192 wait:0.5 ...
       note:N[:velocity] (velocity 0 = note off), cc:N:value, pb:value (0..16383), wait:seconds"""
import sys
import time

import mido

port = next((p for p in mido.get_output_names() if p.startswith(sys.argv[1])), None)
if port is None:
    sys.exit(f"no output port starting with {sys.argv[1]!r}: {mido.get_output_names()}")
with mido.open_output(port) as out:
    for item in sys.argv[2:]:
        kind, *v = item.split(":")
        if kind == "wait":
            time.sleep(float(v[0]))
            continue
        if kind == "note":
            vel = int(v[1]) if len(v) > 1 else 127
            msg = mido.Message("note_on" if vel else "note_off", note=int(v[0]), velocity=vel)
        elif kind == "cc":
            msg = mido.Message("control_change", control=int(v[0]), value=int(v[1]))
        else:
            msg = mido.Message("pitchwheel", pitch=int(v[0]) - 8192)
        out.send(msg)
        time.sleep(0.02)
print("sent", len(sys.argv) - 2, "to", port)

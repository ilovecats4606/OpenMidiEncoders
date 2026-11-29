"""Settings, saved as JSON in %APPDATA%\\OpenMidiEncoders\\settings.json (Windows) or
~/Library/Application Support/OpenMidiEncoders/settings.json (macOS)."""
from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .api.server import DEFAULT_PORT
from .midi.mapping import Binding
from .network import Access


def settings_path() -> Path:
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "OpenMidiEncoders" / "settings.json"
    base = os.environ.get("APPDATA") or str(Path.home())
    return Path(base) / "OpenMidiEncoders" / "settings.json"


@dataclass
class Settings:
    onboarding_done: bool = False
    follow_restarts: bool = True  # reconnect to grandMA3 after it restarts
    api_port: int = DEFAULT_PORT
    api_lan: bool = False  # accept API clients from other computers
    api_all_networks: bool = True  # ... on every network, or only on the adapters in api_networks
    api_networks: list[str] = field(default_factory=list)  # adapter names: "Ethernet", "Wi-Fi", ...
    midi_inputs: list[str] = field(default_factory=list)
    bindings: list[Binding] = field(default_factory=list)
    close_to_tray: bool = True
    check_updates: bool = True  # ask GitHub for a newer release at start
    skipped_version: str = ""  # 'Skip this version' in the update dialog
    tray_hint_shown: bool = False

    @property
    def api_access(self) -> Access:
        return Access(self.api_lan, self.api_all_networks, list(self.api_networks))

    @classmethod
    def load(cls, path: Path | None = None) -> Settings:
        p = path or settings_path()
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return cls()
        s = cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__ and k != "bindings"})
        s.bindings = [Binding.from_dict(b) for b in data.get("bindings", []) if isinstance(b, dict)]
        return s

    def save(self, path: Path | None = None):
        p = path or settings_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        data = asdict(self)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
        tmp.replace(p)

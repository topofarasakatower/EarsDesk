"""Preset storage: built-ins shipped with the app + user presets."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .dsp import DEFAULT_FREQS, DEFAULT_QS
from .paths import resource

APP_DIR = Path(os.environ.get("APPDATA", Path.home())) / "EarsDesk"
USER_DIR = APP_DIR / "presets"
BUILTIN_DIR = resource("presets")


@dataclass
class Preset:
    name: str
    freqs: np.ndarray
    gains: np.ndarray
    qs: np.ndarray
    builtin: bool = False

    def to_dict(self):
        return {
            "frequencies": [float(x) for x in self.freqs],
            "gains": [float(x) for x in self.gains],
            "qs": [float(x) for x in self.qs],
        }


def _normalize(freqs, gains, qs) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    f = np.array(freqs, dtype=float).ravel()
    g = np.array(gains, dtype=float).ravel()
    q = np.array(qs, dtype=float).ravel() if qs is not None else DEFAULT_QS.copy()
    if len(f) < 11:
        f = np.concatenate([f, DEFAULT_FREQS[len(f):]])
    if len(g) < 11:
        g = np.concatenate([g, np.zeros(11 - len(g))])
    if len(q) < 11:
        q = np.concatenate([q, np.full(11 - len(q), 0.7071)])
    return f[:11], g[:11], np.clip(q[:11], 0.1, 10.0)


def _parse_document(data) -> list[Preset]:
    out: list[Preset] = []
    if isinstance(data, list):
        for item in data:
            out.extend(_parse_document(item))
        return out
    if not isinstance(data, dict):
        return out
    if "gains" in data and "frequencies" in data:
        name = str(data.get("name") or data.get("preset") or "Preset")
        f, g, q = _normalize(data["frequencies"], data["gains"], data.get("qs"))
        out.append(Preset(name, f, g, q))
        return out
    for name, body in data.items():
        if isinstance(body, dict) and "gains" in body and "frequencies" in body:
            f, g, q = _normalize(body["frequencies"], body["gains"], body.get("qs"))
            out.append(Preset(str(name), f, g, q))
    return out


def load_all() -> dict[str, Preset]:
    presets: dict[str, Preset] = {}
    USER_DIR.mkdir(parents=True, exist_ok=True)
    for folder, builtin in ((BUILTIN_DIR, True), (USER_DIR, False)):
        if not folder.exists():
            continue
        for path in sorted(folder.glob("*.json")):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                for p in _parse_document(data):
                    p.builtin = builtin
                    presets[p.name] = p
            except Exception:
                continue
    if not presets:
        presets["Flat"] = Preset("Flat", DEFAULT_FREQS.copy(), np.zeros(11),
                                 DEFAULT_QS.copy(), True)
    return presets


def save(preset: Preset) -> Path:
    USER_DIR.mkdir(parents=True, exist_ok=True)
    safe = "".join(c for c in preset.name if c not in r'\/:*?"<>|').strip() or "Preset"
    path = USER_DIR / f"{safe}.json"
    payload = {preset.name: preset.to_dict()}
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return path


def delete(name: str) -> bool:
    safe = "".join(c for c in name if c not in r'\/:*?"<>|').strip()
    path = USER_DIR / f"{safe}.json"
    if path.exists():
        path.unlink()
        return True
    return False


def import_file(path: str) -> list[Preset]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    presets = _parse_document(data)
    for p in presets:
        save(p)
    return presets

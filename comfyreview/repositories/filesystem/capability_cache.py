"""Filesystem cache for discovered ComfyUI capabilities."""

from __future__ import annotations

import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from comfyreview.application.comfyui import ComfyUiCapabilities

_FIELDS = (
    "node_classes",
    "samplers",
    "schedulers",
    "checkpoints",
    "loras",
    "upscale_models",
)


class JsonComfyUiCapabilityCache:
    """Persist the last usable ComfyUI capability response as JSON."""

    def __init__(self, path: Path) -> None:
        self._path = Path(path)

    def load(self) -> ComfyUiCapabilities | None:
        """Decode legacy partial files and complete snapshots at this boundary."""
        try:
            payload = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, ValueError, json.JSONDecodeError):
            return None
        if not isinstance(payload, dict):
            return None
        values = {name: self._strings(payload.get(name)) for name in _FIELDS}
        return ComfyUiCapabilities(**values) if any(values.values()) else None

    def save(self, capabilities: ComfyUiCapabilities) -> None:
        """Atomically replace all fields without exposing a partial file."""
        self._path.parent.mkdir(parents=True, exist_ok=True)
        payload = {name: list(getattr(capabilities, name)) for name in _FIELDS}
        temporary: Path | None = None
        try:
            with NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=self._path.parent,
                prefix=f".{self._path.name}.",
                suffix=".tmp",
                delete=False,
            ) as handle:
                temporary = Path(handle.name)
                json.dump(payload, handle, ensure_ascii=False, indent=2)
            os.replace(temporary, self._path)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)

    @staticmethod
    def _strings(value: object) -> tuple[str, ...]:
        if not isinstance(value, list):
            return ()
        return tuple(
            item.strip()
            for item in value
            if isinstance(item, str) and item.strip()
        )

"""Typed snapshot compatibility and atomic cache-file replacement."""

from pathlib import Path

import pytest

from comfyreview.application.comfyui import ComfyUiCapabilities
from comfyreview.repositories.filesystem import JsonComfyUiCapabilityCache


def test_capability_cache_round_trips_complete_snapshot(
    tmp_path: Path,
) -> None:
    cache = JsonComfyUiCapabilityCache(tmp_path / "state" / "cache.json")
    values = ComfyUiCapabilities(
        ("SaveImage",),
        ("euler",),
        ("normal",),
        ("example-model",),
        ("example-lora",),
        ("example-upscaler",),
    )
    assert cache.load() is None
    cache.save(values)
    assert cache.load() == values


def test_capability_cache_reads_partial_and_invalid_legacy_files(
    tmp_path: Path,
) -> None:
    path = tmp_path / "cache.json"
    cache = JsonComfyUiCapabilityCache(path)
    for invalid in ("invalid", "[]", "{}"):
        path.write_text(invalid, encoding="utf8")
        assert cache.load() is None
    path.write_text(
        '{"checkpoints":[" model ","",null],"schedulers":"invalid"}',
        encoding="utf8",
    )
    assert cache.load() == ComfyUiCapabilities((), (), (), ("model",))


def test_failed_capability_cache_replace_preserves_previous_snapshot(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    path = tmp_path / "cache.json"
    cache = JsonComfyUiCapabilityCache(path)
    original = ComfyUiCapabilities(("SaveImage",), (), (), ())
    cache.save(original)

    def fail_replace(*_args: object) -> None:
        raise OSError("replace failed")

    monkeypatch.setattr(
        "comfyreview.repositories.filesystem.capability_cache.os.replace",
        fail_replace,
    )
    with pytest.raises(OSError, match="replace failed"):
        cache.save(ComfyUiCapabilities(("OtherNode",), (), (), ()))
    assert cache.load() == original
    assert list(tmp_path.glob("*.tmp")) == []

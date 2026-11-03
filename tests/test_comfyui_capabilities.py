"""Cross-view capability ownership, offline fallback and cache failures."""

from pathlib import Path

import pytest

from comfyreview.application.comfyui import (
    ComfyUiCapabilities,
    ComfyUiConnectionError,
)
from comfyreview.application.comfyui_capabilities import (
    ComfyUiCapabilityService,
)
from comfyreview.application.runtime_diagnostics import (
    RuntimeConfigurationSnapshot,
    RuntimeDiagnosticsService,
)
from comfyreview.repositories.filesystem import JsonComfyUiCapabilityCache
from services.playground_discovery_service import PlaygroundDiscoveryService


class _Provider:
    def __init__(self, value: ComfyUiCapabilities | Exception) -> None:
        self.value = value
        self.calls = 0

    def discover_capabilities(self) -> ComfyUiCapabilities:
        self.calls += 1
        if isinstance(self.value, Exception):
            raise self.value
        return self.value


@pytest.mark.parametrize("diagnostics_first", (True, False))
def test_shared_snapshot_survives_view_order_and_offline(
    tmp_path: Path,
    diagnostics_first: bool,
) -> None:
    values = ComfyUiCapabilities(
        ("SaveImage",),
        ("euler",),
        ("normal",),
        ("example-model",),
        ("example-lora",),
        ("example-upscaler",),
    )
    provider = _Provider(values)
    cache = JsonComfyUiCapabilityCache(tmp_path / "cache.json")
    shared = ComfyUiCapabilityService(provider, cache)
    diagnostics = RuntimeDiagnosticsService(
        RuntimeConfigurationSnapshot(
            "http://localhost:8188",
            "output",
            "workflows",
            "canonical.db",
            18,
            "canonical",
            (),
        ),
        shared,
    )
    discovery = PlaygroundDiscoveryService(shared)
    operations = (diagnostics.inspect, discovery.discover)
    for operation in operations if diagnostics_first else reversed(operations):
        operation()
    assert cache.load() == values
    before = provider.calls
    assert diagnostics.snapshot().node_classes == values.node_classes
    assert provider.calls == before
    provider.value = ComfyUiConnectionError("offline")
    assert discovery.discover().checkpoints == list(values.checkpoints)
    result = diagnostics.inspect()
    assert result.node_classes == values.node_classes
    assert result.upscale_models == values.upscale_models
    assert not result.connected
    assert result.message == "ComfyUiConnectionError"


def test_empty_response_preserves_last_usable_snapshot(tmp_path: Path) -> None:
    values = ComfyUiCapabilities(("SaveImage",), (), (), ())
    cache = JsonComfyUiCapabilityCache(tmp_path / "cache.json")
    cache.save(values)
    shared = ComfyUiCapabilityService(
        _Provider(ComfyUiCapabilities((), (), (), ())), cache
    )
    observed = shared.refresh()
    assert observed.connected
    assert observed.cached
    assert observed.capabilities == values
    assert cache.load() == values


def test_capability_service_tolerates_absent_or_unavailable_cache() -> None:
    values = ComfyUiCapabilities(("SaveImage",), (), (), ())
    provider = _Provider(values)
    shared = ComfyUiCapabilityService(provider)
    assert not shared.snapshot().cached
    assert shared.refresh().capabilities == values
    provider.value = ComfyUiConnectionError("offline")
    assert shared.refresh().failure_code == "ComfyUiConnectionError"

    class BrokenCache:
        def load(self) -> ComfyUiCapabilities | None:
            raise OSError("read failed")

        def save(self, capabilities: ComfyUiCapabilities) -> None:
            raise OSError("write failed")

    shared = ComfyUiCapabilityService(_Provider(values), BrokenCache())
    assert not shared.snapshot().cached
    assert shared.refresh().capabilities == values

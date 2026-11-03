"""Own complete capability snapshots shared by application views."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from comfyreview.application.comfyui import ComfyUiCapabilities, ComfyUiError


class CapabilityProvider(Protocol):
    """Discover capabilities through an injected provider."""

    def discover_capabilities(self) -> ComfyUiCapabilities: ...


class CapabilityCache(Protocol):
    """Persist complete typed snapshots."""

    def load(self) -> ComfyUiCapabilities | None: ...

    def save(self, capabilities: ComfyUiCapabilities) -> None: ...


@dataclass(frozen=True, slots=True)
class CapabilityObservation:
    """Separate connectivity from the provenance of enum values."""

    capabilities: ComfyUiCapabilities
    connected: bool
    cached: bool
    failure_code: str | None = None


class ComfyUiCapabilityService:
    """Own discovery and the only application write path to the cache."""

    def __init__(
        self,
        provider: CapabilityProvider,
        cache: CapabilityCache | None = None,
    ) -> None:
        self._provider = provider
        self._cache = cache

    def snapshot(self) -> CapabilityObservation:
        """Read cached values without calling the provider."""
        try:
            cached = self._cache.load() if self._cache is not None else None
        except OSError:
            cached = None
        return CapabilityObservation(
            cached or ComfyUiCapabilities((), (), (), ()),
            False,
            cached is not None,
        )

    def refresh(self) -> CapabilityObservation:
        """Refresh all fields together and retain usable offline evidence."""
        try:
            capabilities = self._provider.discover_capabilities()
        except ComfyUiError as error:
            previous = self.snapshot()
            return CapabilityObservation(
                previous.capabilities,
                False,
                previous.cached,
                type(error).__name__,
            )
        if not any(
            (
                capabilities.node_classes,
                capabilities.checkpoints,
                capabilities.samplers,
                capabilities.schedulers,
                capabilities.loras,
                capabilities.upscale_models,
            )
        ):
            previous = self.snapshot()
            return CapabilityObservation(
                previous.capabilities, True, previous.cached
            )
        if self._cache is not None:
            try:
                self._cache.save(capabilities)
            except OSError:
                pass
        return CapabilityObservation(capabilities, True, False)

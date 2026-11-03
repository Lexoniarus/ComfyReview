"""Read-only runtime configuration and provider diagnostics."""

from __future__ import annotations

from dataclasses import dataclass

from comfyreview.application.comfyui_capabilities import (
    CapabilityObservation,
    ComfyUiCapabilityService,
)


@dataclass(frozen=True, slots=True)
class RuntimeConfigurationSnapshot:
    """Expose safe runtime configuration without writable environment access."""

    comfyui_base_url: str
    output_root: str
    workflows_directory: str
    canonical_database_path: str
    schema_version: int
    runtime_mode: str
    environment_variables: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class RuntimeDiagnostics:
    """Describe configuration and the latest bounded ComfyUI check."""

    configuration: RuntimeConfigurationSnapshot
    connected: bool
    node_classes: tuple[str, ...]
    checkpoints: tuple[str, ...]
    samplers: tuple[str, ...]
    schedulers: tuple[str, ...]
    loras: tuple[str, ...]
    message: str
    upscale_models: tuple[str, ...] = ()


class RuntimeDiagnosticsService:
    """Project shared discovery without maintaining a competing snapshot."""

    def __init__(
        self,
        configuration: RuntimeConfigurationSnapshot,
        capabilities: ComfyUiCapabilityService,
    ) -> None:
        self._configuration = configuration
        self._capabilities = capabilities

    def inspect(self) -> RuntimeDiagnostics:
        """Perform one bounded provider capability check."""
        return self._result(self._capabilities.refresh())

    def snapshot(self) -> RuntimeDiagnostics:
        """Return configuration and cached values without a provider call."""
        return self._result(self._capabilities.snapshot())

    def _result(
        self, observation: CapabilityObservation
    ) -> RuntimeDiagnostics:
        values = observation.capabilities
        message = observation.failure_code or (
            "connected"
            if observation.connected
            else "cached"
            if observation.cached
            else "not_checked"
        )
        return RuntimeDiagnostics(
            configuration=self._configuration,
            connected=observation.connected,
            node_classes=values.node_classes,
            checkpoints=values.checkpoints,
            samplers=values.samplers,
            schedulers=values.schedulers,
            loras=values.loras,
            upscale_models=values.upscale_models,
            message=message,
        )

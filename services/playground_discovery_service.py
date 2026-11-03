"""Project shared capabilities into the Generator view model."""

from __future__ import annotations

from comfyreview.application.comfyui_capabilities import (
    ComfyUiCapabilityService,
)
from services.playground_generator_ui.types import DiscoveryLists


class PlaygroundDiscoveryService:
    """Read discovery results without owning a second cache writer."""

    def __init__(self, capabilities: ComfyUiCapabilityService) -> None:
        self._capabilities = capabilities

    def discover(self) -> DiscoveryLists:
        """Return live capabilities or the last usable cached enum lists."""
        values = self._capabilities.refresh().capabilities
        return DiscoveryLists(
            checkpoints=list(values.checkpoints),
            samplers=list(values.samplers),
            schedulers=list(values.schedulers),
            loras=list(values.loras),
            upscale_models=list(values.upscale_models),
        )

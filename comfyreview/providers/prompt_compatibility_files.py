"""Filesystem provider for versioned Playground compatibility contracts."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from comfyreview.application.prompt_compatibility import (
    PromptCompatibilityContract,
    PromptCompatibilityContractError,
    PromptCompatibilityKindGate,
    PromptCompatibilityRequirement,
)

_ROOT_FIELDS = {
    "format_version",
    "revision",
    "control_tags",
    "exclusions",
    "requirements",
    "kind_gates",
}


class FilePromptCompatibilityContractSource:
    """Load one immutable compatibility contract from a JSON resource."""

    def __init__(self, path: Path) -> None:
        self._path = Path(path)

    def load(self) -> PromptCompatibilityContract:
        """Read and strictly validate the configured contract."""
        try:
            payload = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            raise PromptCompatibilityContractError(
                "playground compatibility contract could not be read"
            ) from error
        root = _object(payload, "contract")
        _require_fields(root, _ROOT_FIELDS, "contract")
        if root["format_version"] != 1:
            raise PromptCompatibilityContractError(
                "unsupported compatibility contract format_version"
            )
        return PromptCompatibilityContract(
            revision=_text(root["revision"], "revision"),
            control_tags=frozenset(
                _text(item, "control_tags")
                for item in _list(root["control_tags"], "control_tags")
            ),
            exclusions=tuple(
                frozenset(
                    _text(tag, "exclusions")
                    for tag in _list(item, "exclusions")
                )
                for item in _list(root["exclusions"], "exclusions")
            ),
            requirements=tuple(
                _requirement(item)
                for item in _list(root["requirements"], "requirements")
            ),
            kind_gates=tuple(
                _kind_gate(item)
                for item in _list(root["kind_gates"], "kind_gates")
            ),
        )


def _requirement(value: object) -> PromptCompatibilityRequirement:
    item = _object(value, "requirement")
    _require_fields(
        item,
        {"trigger_tag", "required_tags", "alternatives"},
        "requirement",
    )
    return PromptCompatibilityRequirement(
        trigger_tag=_text(item["trigger_tag"], "trigger_tag"),
        required_tags=frozenset(
            _text(tag, "required_tags")
            for tag in _list(item["required_tags"], "required_tags")
        ),
        alternatives=tuple(
            frozenset(
                _text(tag, "alternatives")
                for tag in _list(group, "alternatives")
            )
            for group in _list(item["alternatives"], "alternatives")
        ),
    )


def _kind_gate(value: object) -> PromptCompatibilityKindGate:
    item = _object(value, "kind_gate")
    _require_fields(
        item,
        {"kind", "trigger_tag", "required_active_tags"},
        "kind_gate",
    )
    return PromptCompatibilityKindGate(
        kind=_text(item["kind"], "kind"),
        trigger_tag=_text(item["trigger_tag"], "trigger_tag"),
        required_active_tags=frozenset(
            _text(tag, "required_active_tags")
            for tag in _list(
                item["required_active_tags"], "required_active_tags"
            )
        ),
    )


def _object(value: object, label: str) -> dict[str, Any]:
    if not isinstance(value, dict) or not all(
        isinstance(key, str) for key in value
    ):
        raise PromptCompatibilityContractError(f"{label} must be an object")
    return value


def _list(value: object, label: str) -> list[object]:
    if not isinstance(value, list):
        raise PromptCompatibilityContractError(f"{label} must be a list")
    return value


def _text(value: object, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise PromptCompatibilityContractError(f"{label} must be text")
    normalized = value.strip().lower()
    if normalized != value:
        raise PromptCompatibilityContractError(
            f"{label} must already be normalized"
        )
    return normalized


def _require_fields(
    payload: dict[str, Any], expected: set[str], label: str
) -> None:
    actual = set(payload)
    if actual != expected:
        missing = sorted(expected - actual)
        extra = sorted(actual - expected)
        detail = missing[0] if missing else extra[0]
        raise PromptCompatibilityContractError(
            f"{label} has invalid field: {detail}"
        )

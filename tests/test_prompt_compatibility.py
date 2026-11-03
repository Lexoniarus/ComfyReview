"""Behavior tests for versioned Playground compatibility contracts."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import Any, cast

import pytest

from comfyreview.application import (
    ManualPromptSelection,
    PromptCompatibilityContractError,
    PromptCompatibilityKindGate,
    PromptCompatibilityRequirement,
    PromptComponent,
    PromptRevision,
    PromptSelectionCommand,
    PromptSelectionError,
    PromptSelectionPolicy,
)
from comfyreview.providers import FilePromptCompatibilityContractSource


def _component(
    uid: str,
    kind: str,
    tags: tuple[str, ...],
) -> PromptComponent:
    return PromptComponent(
        component_uid=uid,
        kind=kind,
        component_key=f"{uid}-key",
        name=uid,
        tags=tags,
        notes="",
        archived=False,
        latest_revision=PromptRevision(
            revision_uid=f"revision-{uid}",
            revision_number=1,
            positive_text=uid,
            negative_text="",
            content_hash=f"hash-{uid}",
        ),
    )


def _contract_path() -> Path:
    return (
        Path(__file__).resolve().parents[1]
        / "data"
        / "policies"
        / "playground-compatibility"
        / "v1.json"
    )


def _source() -> FilePromptCompatibilityContractSource:
    return FilePromptCompatibilityContractSource(_contract_path())


def test_file_prompt_compatibility_contract_controls_manual_and_random() -> (
    None
):
    policy = PromptSelectionPolicy(_source().load())
    catalog = (
        _component("character", "character", ("adult",)),
        _component(
            "outfit",
            "outfit",
            ("story_context_required",),
        ),
    )
    disabled = (
        "scene",
        "atmosphere",
        "lighting",
        "optical_effect",
        "pose",
        "expression",
    )

    with pytest.raises(PromptSelectionError, match="no compatible"):
        policy.select(
            catalog,
            PromptSelectionCommand(
                "character",
                manual_selections=(ManualPromptSelection("outfit", "outfit"),),
                disabled_kinds=disabled,
            ),
        )
    manual = policy.select(
        catalog,
        PromptSelectionCommand(
            "character",
            manual_selections=(ManualPromptSelection("outfit", "outfit"),),
            disabled_kinds=disabled,
            context_tags=("story_context",),
        ),
    )
    random = policy.select(
        catalog,
        PromptSelectionCommand(
            "character",
            disabled_kinds=disabled,
            context_tags=("story_context",),
            seed=9,
        ),
    )

    assert manual == random
    assert manual.policy_revision == "playground-compatibility-v1"


def test_prompt_compatibility_contract_fails_closed_for_unknown_control_tag() -> (
    None
):
    policy = PromptSelectionPolicy(_source().load())
    catalog = (
        _component("character", "character", ("adult",)),
        _component("outfit", "outfit", ("new_gate_required",)),
    )

    with pytest.raises(
        PromptSelectionError,
        match="unknown compatibility control tag: new_gate_required",
    ):
        policy.confirm(catalog, ("character", "outfit"))


def test_file_prompt_compatibility_contract_rejects_unknown_fields(
    tmp_path: Path,
) -> None:
    payload = json.loads(_contract_path().read_text(encoding="utf-8"))
    payload["unexpected"] = True
    invalid = tmp_path / "invalid.json"
    invalid.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(
        PromptCompatibilityContractError,
        match="contract has invalid field: unexpected",
    ):
        FilePromptCompatibilityContractSource(invalid).load()


@pytest.mark.parametrize(
    ("mutation", "message"),
    (
        ({"revision": ""}, "revision"),
        ({"exclusions": (frozenset({"single"}),)}, "two tags"),
        (
            {
                "requirements": (
                    PromptCompatibilityRequirement("same"),
                    PromptCompatibilityRequirement("same"),
                )
            },
            "trigger tags must be unique",
        ),
        (
            {
                "kind_gates": (
                    PromptCompatibilityKindGate(
                        "outfit", "adult_cast_only", frozenset({"adult"})
                    ),
                    PromptCompatibilityKindGate(
                        "outfit", "adult_cast_only", frozenset({"adult"})
                    ),
                )
            },
            "kind gate keys must be unique",
        ),
    ),
)
def test_prompt_compatibility_contract_rejects_invalid_structure(
    mutation: dict[str, object],
    message: str,
) -> None:
    with pytest.raises(PromptCompatibilityContractError, match=message):
        replace(_source().load(), **cast(Any, mutation))


def test_prompt_compatibility_contract_rejects_candidate_exclusions() -> None:
    decision = (
        _source()
        .load()
        .candidate_decision(
            kind="outfit",
            candidate_tags={"lewd"},
            active_tags={"adult", "school"},
        )
    )

    assert decision.allowed is False
    assert decision.reason == "incompatible tags: lewd, school"


def test_prompt_selection_reports_invalid_complete_and_context_tags() -> None:
    policy = PromptSelectionPolicy(_source().load())
    catalog = (_component("character", "character", ("adult",)),)
    disabled = (
        "outfit",
        "scene",
        "atmosphere",
        "lighting",
        "optical_effect",
        "pose",
        "expression",
    )

    with pytest.raises(PromptSelectionError, match="unknown compatibility"):
        policy.select(
            catalog,
            PromptSelectionCommand(
                "character",
                disabled_kinds=disabled,
                context_tags=("new_gate_required",),
            ),
        )
    with pytest.raises(PromptSelectionError, match="must not be empty"):
        policy.select(
            catalog,
            PromptSelectionCommand(
                "character",
                disabled_kinds=disabled,
                context_tags=(" ",),
            ),
        )

"""Versioned Playground prompt compatibility contracts."""

from __future__ import annotations

from dataclasses import dataclass


class PromptCompatibilityContractError(ValueError):
    """Reject an invalid or incomplete compatibility contract."""


@dataclass(frozen=True, slots=True)
class PromptCompatibilityRequirement:
    """Require all tags and at least one optional alternative for a trigger."""

    trigger_tag: str
    required_tags: frozenset[str] = frozenset()
    alternatives: tuple[frozenset[str], ...] = ()


@dataclass(frozen=True, slots=True)
class PromptCompatibilityKindGate:
    """Gate one component kind when the candidate contains a trigger tag."""

    kind: str
    trigger_tag: str
    required_active_tags: frozenset[str]


@dataclass(frozen=True, slots=True)
class PromptCompatibilityDecision:
    """Describe whether a component or complete selection is compatible."""

    allowed: bool
    reason: str | None = None


@dataclass(frozen=True, slots=True)
class PromptCompatibilityContract:
    """Hold one immutable, versioned set of Playground compatibility rules."""

    revision: str
    control_tags: frozenset[str]
    exclusions: tuple[frozenset[str], ...]
    requirements: tuple[PromptCompatibilityRequirement, ...]
    kind_gates: tuple[PromptCompatibilityKindGate, ...]

    def __post_init__(self) -> None:
        if not self.revision.strip():
            raise PromptCompatibilityContractError("revision is required")
        if any(len(group) < 2 for group in self.exclusions):
            raise PromptCompatibilityContractError(
                "exclusions must contain at least two tags"
            )
        requirement_triggers = tuple(
            item.trigger_tag for item in self.requirements
        )
        if len(set(requirement_triggers)) != len(requirement_triggers):
            raise PromptCompatibilityContractError(
                "requirement trigger tags must be unique"
            )
        kind_gate_keys = tuple(
            (item.kind, item.trigger_tag) for item in self.kind_gates
        )
        if len(set(kind_gate_keys)) != len(kind_gate_keys):
            raise PromptCompatibilityContractError(
                "kind gate keys must be unique"
            )

    def validate_component_tags(self, tags: set[str]) -> None:
        """Fail closed when a control-looking tag is not contract-owned."""
        unknown = sorted(
            tag
            for tag in tags
            if _looks_like_control_tag(tag) and tag not in self.control_tags
        )
        if unknown:
            raise PromptCompatibilityContractError(
                f"unknown compatibility control tag: {unknown[0]}"
            )

    def candidate_decision(
        self,
        *,
        kind: str,
        candidate_tags: set[str],
        active_tags: set[str],
    ) -> PromptCompatibilityDecision:
        """Evaluate one candidate against the already selected context."""
        self.validate_component_tags(candidate_tags)
        combined = active_tags | candidate_tags
        for gate in self.kind_gates:
            if (
                gate.kind == kind
                and gate.trigger_tag in candidate_tags
                and not gate.required_active_tags <= active_tags
            ):
                return PromptCompatibilityDecision(
                    False,
                    _missing_reason(
                        gate.trigger_tag,
                        gate.required_active_tags - active_tags,
                    ),
                )
        for exclusion in self.exclusions:
            if exclusion <= combined:
                return PromptCompatibilityDecision(
                    False,
                    "incompatible tags: " + ", ".join(sorted(exclusion)),
                )
        return PromptCompatibilityDecision(True)

    def selection_decision(
        self,
        active_tags: set[str],
    ) -> PromptCompatibilityDecision:
        """Evaluate a complete selection against all contract rules."""
        self.validate_component_tags(active_tags)
        for exclusion in self.exclusions:
            if exclusion <= active_tags:
                return PromptCompatibilityDecision(
                    False,
                    "incompatible tags: " + ", ".join(sorted(exclusion)),
                )
        for requirement in self.requirements:
            if requirement.trigger_tag not in active_tags:
                continue
            missing = requirement.required_tags - active_tags
            if missing:
                return PromptCompatibilityDecision(
                    False,
                    _missing_reason(requirement.trigger_tag, missing),
                )
            if requirement.alternatives and not any(
                group <= active_tags for group in requirement.alternatives
            ):
                alternatives = " or ".join(
                    "+".join(sorted(group))
                    for group in requirement.alternatives
                )
                return PromptCompatibilityDecision(
                    False,
                    f"{requirement.trigger_tag} requires {alternatives}",
                )
        return PromptCompatibilityDecision(True)


def default_prompt_compatibility_contract() -> PromptCompatibilityContract:
    """Return the previous in-code policy for isolated callers and tests."""
    return PromptCompatibilityContract(
        revision="legacy-playground-selection-v1",
        control_tags=frozenset({"adult_only"}),
        exclusions=tuple(
            frozenset(pair)
            for pair in (
                ("school", "lewd"),
                ("studio", "lewd"),
                ("minimal", "lewd"),
                ("wet", "dramatic"),
                ("slice of life", "lewd"),
            )
        ),
        requirements=(
            PromptCompatibilityRequirement("rain", frozenset({"rain"})),
            PromptCompatibilityRequirement("adult_only", frozenset({"adult"})),
            PromptCompatibilityRequirement("club", frozenset({"school"})),
            PromptCompatibilityRequirement(
                "kendo", frozenset({"school", "sport"})
            ),
            PromptCompatibilityRequirement("tech", frozenset({"school"})),
            PromptCompatibilityRequirement("music", frozenset({"school"})),
            PromptCompatibilityRequirement(
                "literature", frozenset({"school"})
            ),
            PromptCompatibilityRequirement("art", frozenset({"school"})),
            PromptCompatibilityRequirement(
                "swimwear",
                alternatives=(
                    frozenset({"water"}),
                    frozenset({"water_proxy"}),
                ),
            ),
            PromptCompatibilityRequirement(
                "beach",
                alternatives=(
                    frozenset({"water"}),
                    frozenset({"water_proxy"}),
                ),
            ),
            PromptCompatibilityRequirement(
                "sport",
                alternatives=(
                    frozenset({"school"}),
                    frozenset({"outdoor"}),
                ),
            ),
            PromptCompatibilityRequirement(
                "festival", alternatives=(frozenset({"festival"}),)
            ),
            PromptCompatibilityRequirement(
                "mystery",
                alternatives=(
                    frozenset({"night"}),
                    frozenset({"quiet"}),
                ),
            ),
            PromptCompatibilityRequirement(
                "isekai", alternatives=(frozenset({"fantasy"}),)
            ),
        ),
        kind_gates=(
            PromptCompatibilityKindGate(
                "atmosphere", "rain", frozenset({"rain"})
            ),
            PromptCompatibilityKindGate(
                "atmosphere", "club", frozenset({"school"})
            ),
            PromptCompatibilityKindGate(
                "atmosphere", "kendo", frozenset({"school", "sport"})
            ),
            *tuple(
                PromptCompatibilityKindGate(
                    kind, trigger, frozenset({"adult"})
                )
                for kind in ("outfit", "pose", "expression")
                for trigger in ("adult_only", "lewd")
            ),
            PromptCompatibilityKindGate(
                "lighting", "dramatic", frozenset({"night"})
            ),
        ),
    )


def _looks_like_control_tag(tag: str) -> bool:
    return tag.endswith(("_required", "_only")) or tag in {
        "academy_save_consistency",
        "activity_specific",
        "conditional",
        "conditional_selection",
        "private_context",
        "production_only",
        "seasonal",
        "situation_specific",
    }


def _missing_reason(trigger: str, missing: set[str] | frozenset[str]) -> str:
    return f"{trigger} requires " + ", ".join(sorted(missing))

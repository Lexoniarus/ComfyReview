"""Canonical generation-intent V2 HTTP adapter."""

from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from comfyreview.api import get_application_container
from comfyreview.api.v2_presenters import ImageResponseMapper
from comfyreview.application import (
    AspectFormat,
    ConfirmPlaygroundDraftCommand,
    ContentClassificationError,
    GenerationDetail,
    GenerationLoraSelection,
    GenerationMutationError,
    GenerationNotFoundError,
    GenerationPromptGroup,
    GenerationQueryValidationError,
    GenerationSamplerSettings,
    GenerationSummary,
    GenerationValidationError,
    ImageContextNotFoundError,
    PlaygroundGenerationDraft,
    PlaygroundGenerationSweep,
    PromptCatalogValidationError,
    PromptDraftOverrides,
    PromptRevisionSelection,
    PromptSelectionError,
    ResolutionClass,
)
from routers.api_v2.catalog import PromptAtomRequest, atom_usages
from routers.api_v2.common import error_response

router = APIRouter()


class PlaygroundSamplerRequest(BaseModel):
    """Carry one explicit native sampler configuration."""

    model_config = ConfigDict(extra="forbid")

    seed: int
    steps: int
    cfg: float
    sampler: str
    scheduler: str
    denoise: float
    batch_runs: int = 1
    randomize_seed: bool = False
    steps_max: int | None = None
    cfg_max: float | None = None
    cfg_step: float = 0.1


class GenerationLoraRequest(BaseModel):
    """Carry one ordered LoRA selection without workflow semantics."""

    model_config = ConfigDict(extra="forbid")

    name: str = ""
    lora_uid: str | None = None
    revision_uid: str | None = None
    model_strength: float = 1.0
    clip_strength: float = 1.0


class PromptRevisionSelectionRequest(BaseModel):
    """Carry one exact prompt component revision selected in the draft."""

    model_config = ConfigDict(extra="forbid")

    kind: str
    component_uid: str
    revision_uid: str


class GenerationPromptGroupRequest(PromptRevisionSelectionRequest):
    """Carry the exact edited atoms for one selected prompt component."""

    candidate_uid: str | None = None
    positive_atoms: list[PromptAtomRequest] = Field(default_factory=list)
    negative_atoms: list[PromptAtomRequest] = Field(default_factory=list)


class PlaygroundGenerationRequest(BaseModel):
    """Submit reviewed domain intent without workflow graph semantics."""

    model_config = ConfigDict(extra="forbid")

    draft_uid: str
    prompt_selections: list[PromptRevisionSelectionRequest] = Field(
        default_factory=list
    )
    prompt_groups: list[GenerationPromptGroupRequest] = Field(
        default_factory=list
    )
    source_image_uid: str | None = None
    positive_atoms: list[PromptAtomRequest]
    negative_atoms: list[PromptAtomRequest]
    global_policy_revision_uids: list[str] = Field(default_factory=list)
    checkpoint: str
    aspect_format: AspectFormat
    resolution_class: ResolutionClass
    sampler: PlaygroundSamplerRequest
    loras: list[GenerationLoraRequest] = Field(default_factory=list)


class PlaygroundGenerationBatchRequest(BaseModel):
    """Carry a bounded set of concrete, reviewed Playground variants."""

    model_config = ConfigDict(extra="forbid")

    variants: list[PlaygroundGenerationRequest] = Field(
        min_length=1,
        max_length=12,
    )


class GenerationReconcileRequest(BaseModel):
    """Supply an optional externally recovered ComfyUI prompt identity."""

    prompt_id: str | None = None


@router.get("/generations")
def list_generations(
    request: Request,
    status: str = "",
    offset: int = 0,
    limit: int = 48,
) -> JSONResponse:
    """Return persisted generation lifecycle entries, not queue jobs."""
    container = get_application_container(request)
    try:
        page = container.generation_queries.list_generations(
            status=status,
            offset=offset,
            limit=limit,
        )
    except GenerationQueryValidationError as error:
        return error_response(400, "invalid_generation_query", str(error))
    return JSONResponse(
        {
            "items": [summary_response(item) for item in page.entries],
            "total": page.total,
            "offset": page.offset,
            "limit": page.limit,
        }
    )


@router.get("/generations/{generation_uid}")
def generation_detail(
    request: Request,
    generation_uid: str,
) -> JSONResponse:
    """Return one reproducible generation and every canonical output."""
    container = get_application_container(request)
    try:
        generation = container.generation_queries.get_generation(
            generation_uid
        )
    except GenerationQueryValidationError as error:
        return error_response(400, "invalid_generation_uid", str(error))
    except GenerationNotFoundError as error:
        return error_response(404, "generation_not_found", str(error))
    return JSONResponse(detail_response(generation, container.image_responses))


@router.post("/generations/{generation_uid}/reconcile")
def reconcile_generation(
    request: Request,
    generation_uid: str,
    payload: GenerationReconcileRequest,
) -> JSONResponse:
    """Reconcile existing lifecycle state without resubmitting work."""
    try:
        result = get_application_container(
            request
        ).generation_reconciliation.reconcile(
            generation_uid,
            prompt_id=payload.prompt_id,
        )
    except (GenerationValidationError, KeyError) as error:
        return error_response(400, "invalid_reconciliation", str(error))
    except GenerationMutationError as error:
        return error_response(500, "reconciliation_failed", str(error))
    return JSONResponse(
        {
            "generation_uid": result.generation_uid,
            "status": result.status,
            "prompt_id": result.prompt_id,
        }
    )


def generation_draft(
    container: Any,
    payload: PlaygroundGenerationRequest,
) -> PlaygroundGenerationDraft:
    """Translate one reviewed HTTP payload into a concrete domain draft."""
    positive_atoms = atom_usages(payload.positive_atoms)
    negative_atoms = atom_usages(payload.negative_atoms)
    prompt_groups = tuple(
        GenerationPromptGroup(
            kind=group.kind,
            component_uid=group.component_uid,
            revision_uid=group.revision_uid,
            candidate_uid=group.candidate_uid,
            position=position,
            positive_atoms=atom_usages(group.positive_atoms),
            negative_atoms=atom_usages(group.negative_atoms),
        )
        for position, group in enumerate(payload.prompt_groups)
    )
    source_loras: tuple[GenerationLoraSelection, ...] | None = None
    if payload.source_image_uid:
        if prompt_groups:
            raise PromptSelectionError(
                "historical image snapshots cannot include prompt_groups"
            )
        handoff = container.image_generator_handoffs.get(
            payload.source_image_uid
        )
        if handoff.prompt_setup.availability != "complete":
            raise PromptSelectionError(
                "historical image snapshot is unavailable; "
                "prepare a catalog-adapted draft"
            )
        confirmed = container.playground_service.prepare_image_snapshot(
            container.image_contexts.get_image(payload.source_image_uid),
            overrides=PromptDraftOverrides(
                positive_atoms=positive_atoms,
                negative_atoms=negative_atoms,
            ),
        )
        source_loras = tuple(
            GenerationLoraSelection(
                name=item.provider_name,
                model_strength_milli=item.model_strength_milli,
                clip_strength_milli=item.clip_strength_milli,
                position=position,
                lora_uid=item.lora_uid,
                revision_uid=item.revision_uid,
                content_level=item.content_level,
                retain_null_revision=item.revision_uid is None,
            )
            for position, item in enumerate(handoff.prompt_setup.loras)
        )
    else:
        expected_groups = tuple(
            (item.kind, item.component_uid, item.revision_uid)
            for item in payload.prompt_selections
        )
        actual_groups = tuple(
            (item.kind, item.component_uid, item.revision_uid)
            for item in prompt_groups
        )
        if actual_groups != expected_groups:
            raise PromptSelectionError(
                "prompt_groups must match prompt_selections exactly"
            )
        for scope, complete in (
            ("positive_atoms", positive_atoms),
            ("negative_atoms", negative_atoms),
        ):
            grouped = tuple(
                atom
                for group in prompt_groups
                for atom in getattr(group, scope)
            )
            if complete[: len(grouped)] != grouped:
                raise PromptSelectionError(
                    "prompt_groups do not match the rendered prompt"
                )
        confirmed = container.playground_service.confirm_draft(
            ConfirmPlaygroundDraftCommand(
                prompt_selections=tuple(
                    PromptRevisionSelection(
                        kind=selection.kind,
                        component_uid=selection.component_uid,
                        revision_uid=selection.revision_uid,
                    )
                    for selection in payload.prompt_selections
                ),
                positive_atoms=positive_atoms,
                negative_atoms=negative_atoms,
                global_policy_revision_uids=tuple(
                    payload.global_policy_revision_uids
                ),
            )
        )
    if tuple(payload.global_policy_revision_uids) != (
        confirmed.prompt.global_policy_revision_uids
    ):
        raise PromptSelectionError("global prompt policy revision changed")
    character = next(
        (
            component
            for component in confirmed.selection.components
            if component.component.kind == "character"
        ),
        None,
    )
    character_name = character.component.name if character else "historical"
    character_key = (
        character.component.component_key
        if character
        else "historical-snapshot"
    )
    return PlaygroundGenerationDraft(
        draft_uid=payload.draft_uid,
        character_name=character_name,
        prompt=confirmed.prompt,
        checkpoint=payload.checkpoint,
        blueprint_uid="default-character",
        blueprint_version=4,
        aspect_format=payload.aspect_format,
        resolution_class=payload.resolution_class,
        sampler=GenerationSamplerSettings(
            role="base_sampler",
            seed=payload.sampler.seed,
            steps=payload.sampler.steps,
            cfg=payload.sampler.cfg,
            sampler=payload.sampler.sampler,
            scheduler=payload.sampler.scheduler,
            denoise=payload.sampler.denoise,
        ),
        output_subdirectory=f"playground/{character_key}",
        loras=(
            source_loras
            if source_loras is not None
            else tuple(
                GenerationLoraSelection(
                    name=item.name,
                    model_strength_milli=round(item.model_strength * 1000),
                    clip_strength_milli=round(item.clip_strength * 1000),
                    position=position,
                    lora_uid=item.lora_uid,
                    revision_uid=item.revision_uid,
                )
                for position, item in enumerate(payload.loras)
            )
        ),
        prompt_groups=prompt_groups,
    )


@router.post("/generations")
def submit_generation(
    request: Request,
    payload: PlaygroundGenerationRequest,
) -> JSONResponse:
    """Submit one reviewed Playground draft through GenerationService."""
    container = get_application_container(request)
    try:
        draft = generation_draft(container, payload)
        drafts = container.playground_generation_sweeps.expand(
            draft,
            PlaygroundGenerationSweep(
                batch_runs=payload.sampler.batch_runs,
                randomize_seed=payload.sampler.randomize_seed,
                steps_max=payload.sampler.steps_max or payload.sampler.steps,
                cfg_max=(
                    payload.sampler.cfg
                    if payload.sampler.cfg_max is None
                    else payload.sampler.cfg_max
                ),
                cfg_step=payload.sampler.cfg_step,
            ),
        )
        batch = container.playground_submission_service.submit(drafts)
    except (
        GenerationValidationError,
        ContentClassificationError,
        ImageContextNotFoundError,
        LookupError,
        PromptSelectionError,
        PromptCatalogValidationError,
        StopIteration,
    ) as error:
        code = (
            "lora_trigger_required"
            if str(error).startswith("lora_trigger_required")
            else "invalid_generation"
        )
        return error_response(400, code, str(error))
    if batch.failures:
        return error_response(
            500,
            "generation_failed",
            batch.failures[0].message,
        )
    submission = batch.submissions[0]
    return JSONResponse(
        {
            "generation_uid": submission.generation_uid,
            "status": submission.status,
            "prompt_id": submission.prompt_id,
            "submissions": [
                {
                    "generation_uid": item.generation_uid,
                    "status": item.status,
                    "prompt_id": item.prompt_id,
                }
                for item in batch.submissions
            ],
        },
        status_code=202,
    )


@router.post("/generations/batch")
def submit_generation_batch(
    request: Request,
    payload: PlaygroundGenerationBatchRequest,
) -> JSONResponse:
    """Submit concrete reviewed variants with ordered partial results."""
    draft_uids = tuple(item.draft_uid for item in payload.variants)
    if len(set(draft_uids)) != len(draft_uids):
        return error_response(
            400,
            "invalid_generation_batch",
            "variant batch draft_uid values must be unique",
        )

    container = get_application_container(request)
    drafts: list[PlaygroundGenerationDraft] = []
    failures: list[dict[str, str]] = []
    for item in payload.variants:
        try:
            require_concrete_variant(item)
            drafts.append(generation_draft(container, item))
        except (
            GenerationValidationError,
            ContentClassificationError,
            ImageContextNotFoundError,
            LookupError,
            PromptSelectionError,
            PromptCatalogValidationError,
            StopIteration,
        ) as error:
            failures.append(
                {"draft_uid": item.draft_uid, "message": str(error)}
            )

    successful: list[dict[str, str | None]] = []
    if drafts:
        result = container.playground_submission_service.submit_variants(
            tuple(drafts)
        )
        successful = [
            {
                "draft_uid": item.draft_uid,
                "generation_uid": item.submission.generation_uid,
                "status": item.submission.status,
                "prompt_id": item.submission.prompt_id,
            }
            for item in result.submissions
        ]
        failures.extend(
            {
                "draft_uid": item.draft_uid,
                "message": item.message,
            }
            for item in result.failures
        )

    positions = {
        draft_uid: index for index, draft_uid in enumerate(draft_uids)
    }
    successful.sort(key=lambda item: positions[str(item["draft_uid"])])
    failures.sort(key=lambda item: positions[item["draft_uid"]])
    return JSONResponse(
        {"submissions": successful, "failures": failures},
        status_code=202,
    )


def require_concrete_variant(payload: PlaygroundGenerationRequest) -> None:
    """Reject legacy sweep settings at the reviewed-variant boundary."""
    sampler = payload.sampler
    if (
        sampler.batch_runs != 1
        or sampler.randomize_seed
        or sampler.steps_max not in (None, sampler.steps)
        or sampler.cfg_max not in (None, sampler.cfg)
    ):
        raise GenerationValidationError(
            "reviewed variants must contain one concrete sampler setup"
        )


def summary_response(generation: GenerationSummary) -> dict[str, object]:
    """Map one canonical lifecycle summary to snake-case JSON."""
    return {
        "generation_uid": generation.generation_uid,
        "status": generation.status,
        "prompt_id": generation.prompt_id,
        "source": generation.source,
        "model": generation.model,
        "checkpoint": generation.checkpoint,
        "blueprint_uid": generation.blueprint_uid,
        "blueprint_version": generation.blueprint_version,
        "graph_hash": generation.graph_hash,
        "created_at": generation.created_at,
        "submitted_at": generation.submitted_at,
        "started_at": generation.started_at,
        "completed_at": generation.completed_at,
        "output_count": generation.output_count,
        "failure_reason": generation.failure_reason,
    }


def detail_response(
    generation: GenerationDetail,
    image_responses: ImageResponseMapper,
) -> dict[str, object]:
    """Map generation provenance and add output URLs at the HTTP boundary."""
    return {
        **summary_response(generation.summary),
        "positive_prompt": generation.positive_prompt,
        "negative_prompt": generation.negative_prompt,
        "revision_uids": generation.revision_uids,
        "global_policy_revision_uids": (
            generation.global_policy_revision_uids
        ),
        "sampler_stages": [
            {
                "role": stage.role,
                "node_id": stage.node_id,
                "order": stage.order,
                "seed": stage.seed,
                "steps": stage.steps,
                "cfg": stage.cfg,
                "sampler": stage.sampler,
                "scheduler": stage.scheduler,
                "denoise": stage.denoise,
            }
            for stage in generation.sampler_stages
        ],
        "outputs": [
            {
                "image_uid": output.image_uid,
                "role": output.role,
                "node_id": output.node_id,
                "output_index": output.output_index,
                "content_hash": output.content_hash,
                "image_url": image_responses.image_url(output.image_uid),
            }
            for output in generation.outputs
        ],
    }

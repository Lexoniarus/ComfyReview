"""Behavior and SQLite integration tests for the canonical prompt catalog."""

from __future__ import annotations

import sqlite3
from dataclasses import replace
from pathlib import Path

import pytest

from comfyreview.application import (
    ContentLevel,
    CreatePromptComponentCommand,
    MaterializePromptCandidateCommand,
    NewPromptComponent,
    PromptCatalogService,
    PromptCatalogValidationError,
    PromptComponent,
    PromptComponentCandidate,
    PromptCompositionMembership,
    PromptRevision,
    PromptRevisionDraft,
    RevisePromptComponentCommand,
    UpdatePromptComponentCommand,
    UpdatePromptComponentMetadataCommand,
    imported_prompt_component_uid,
    prompt_component_key,
    prompt_composition_identity,
    prompt_revision_identity,
)
from comfyreview.domain import PromptAtomUsage, prompt_atom_usages_from_text
from comfyreview.repositories.sqlite import (
    CanonicalSchemaManager,
    SqlitePromptCatalogRepository,
)


class _FixedIdentities:
    def new_component_uid(self) -> str:
        return "prompt-component-fixed"


@pytest.mark.parametrize("update_prompt", (False, True))
def test_catalog_updates_preserve_or_explicitly_replace_content_level(
    tmp_path: Path, update_prompt: bool
) -> None:
    database_path = tmp_path / "canonical.sqlite3"
    CanonicalSchemaManager(database_path).prepare_startup()
    service = PromptCatalogService(
        repository=SqlitePromptCatalogRepository(database_path),
        identities=_FixedIdentities(),
    )
    component = service.create_component(
        CreatePromptComponentCommand(
            kind="scene",
            component_key="scene",
            name="Scene",
            positive_atoms=prompt_atom_usages_from_text("moon"),
            content_level=ContentLevel.SEXY,
        )
    )
    for level in (None, ContentLevel.STANDARD):
        if update_prompt:
            updated = service.update_component(
                UpdatePromptComponentCommand(
                    component_uid=component.component_uid,
                    name="Renamed",
                    tags=("night",),
                    notes="Updated note",
                    positive_atoms=component.standard_revision.positive_atoms,
                    negative_atoms=component.standard_revision.negative_atoms,
                    content_level=level,
                )
            )
        else:
            updated = service.update_metadata(
                UpdatePromptComponentMetadataCommand(
                    component_uid=component.component_uid,
                    name="Renamed",
                    tags=("night",),
                    notes="Updated note",
                    content_level=level,
                )
            )
        assert updated.content_level is (
            ContentLevel.SEXY if level is None else ContentLevel.STANDARD
        )
        assert updated.tags == ("night",)
        assert updated.standard_revision == component.standard_revision


def test_prompt_composition_identity_uses_slots_positions_and_revisions() -> (
    None
):
    memberships = (
        PromptCompositionMembership("scene", 1, "revision-scene"),
        PromptCompositionMembership("character", 0, "revision-character"),
    )

    identity = prompt_composition_identity(memberships)

    assert identity.startswith("prompt-composition-")
    assert identity == prompt_composition_identity(reversed(memberships))
    assert identity != prompt_composition_identity(
        (
            PromptCompositionMembership(
                "character", 0, "revision-character-v2"
            ),
            PromptCompositionMembership("scene", 1, "revision-scene"),
        )
    )
    with pytest.raises(PromptCatalogValidationError, match="memberships"):
        prompt_composition_identity(())
    with pytest.raises(PromptCatalogValidationError, match="positions"):
        prompt_composition_identity(
            (
                PromptCompositionMembership("character", 0, "revision-a"),
                PromptCompositionMembership("scene", 0, "revision-b"),
            )
        )


class _CatalogRepository:
    def __init__(self) -> None:
        self.component: PromptComponent | None = None
        self.include_archived: bool | None = None

    def create(self, component: NewPromptComponent) -> PromptComponent:
        revision = PromptRevision(
            revision_uid=component.revision.revision_uid,
            revision_number=1,
            positive_text=component.revision.positive_text,
            negative_text=component.revision.negative_text,
            content_hash=component.revision.content_hash,
            positive_atoms=component.revision.positive_atoms,
            negative_atoms=component.revision.negative_atoms,
        )
        self.component = PromptComponent(
            component_uid=component.component_uid,
            kind=component.kind,
            component_key=component.component_key,
            name=component.name,
            tags=component.tags,
            notes=component.notes,
            archived=False,
            latest_revision=revision,
        )
        return self.component

    def add_revision(
        self,
        component_uid: str,
        revision: PromptRevisionDraft,
    ) -> PromptRevision:
        assert component_uid == "prompt-component-fixed"
        return PromptRevision(
            revision.revision_uid,
            2,
            revision.positive_text,
            revision.negative_text,
            revision.content_hash,
            revision.positive_atoms,
            revision.negative_atoms,
        )

    def update_metadata(
        self,
        command: UpdatePromptComponentMetadataCommand,
    ) -> PromptComponent:
        assert self.component is not None
        self.component = replace(
            self.component,
            name=command.name,
            tags=command.tags,
            notes=command.notes,
        )
        return self.component

    def set_archived(
        self,
        component_uid: str,
        *,
        archived: bool,
    ) -> PromptComponent:
        assert self.component is not None
        assert component_uid == self.component.component_uid
        self.component = replace(self.component, archived=archived)
        return self.component

    def update_component(self, metadata, revision):
        assert self.component is not None
        self.component = replace(
            self.component,
            name=metadata.name,
            tags=metadata.tags,
            notes=metadata.notes,
            latest_revision=PromptRevision(
                revision.revision_uid,
                self.component.latest_revision.revision_number + 1,
                revision.positive_text,
                revision.negative_text,
                revision.content_hash,
                revision.positive_atoms,
                revision.negative_atoms,
            ),
        )
        return self.component

    def get_component(self, component_uid):
        assert self.component is not None
        assert component_uid == self.component.component_uid
        return self.component

    def list_components(
        self,
        *,
        include_archived: bool,
    ) -> tuple[PromptComponent, ...]:
        self.include_archived = include_archived
        return () if self.component is None else (self.component,)

    def list_revisions(self, component_uid: str) -> tuple[PromptRevision, ...]:
        assert self.component is not None
        assert component_uid == self.component.component_uid
        return (self.component.latest_revision,)

    def list_components_for_revisions(
        self,
        revision_uids: tuple[str, ...],
    ) -> tuple[PromptComponent, ...]:
        if self.component is None:
            return ()
        return (
            (self.component,)
            if self.component.latest_revision.revision_uid in revision_uids
            else ()
        )

    def list_composition_components(
        self,
        composition_uid: str,
    ) -> tuple[PromptComponent, ...]:
        del composition_uid
        return ()

    def materialize_candidate(
        self,
        component_uid: str,
        source_revision_uid: str,
        candidate_type: str,
        revision: PromptRevisionDraft,
    ) -> PromptComponentCandidate:
        return PromptComponentCandidate(
            candidate_uid="candidate-fixed",
            component_uid=component_uid,
            source_revision_uid=source_revision_uid,
            candidate_type=candidate_type,
            content_hash=revision.content_hash,
            positive_atoms=revision.positive_atoms,
            negative_atoms=revision.negative_atoms,
        )

    def get_candidate(self, candidate_uid: str) -> PromptComponentCandidate:
        if candidate_uid != "candidate-fixed":
            raise KeyError(candidate_uid)
        assert self.component is not None
        revision = self.component.latest_revision
        return PromptComponentCandidate(
            candidate_uid=candidate_uid,
            component_uid=self.component.component_uid,
            source_revision_uid=revision.revision_uid,
            candidate_type="manual",
            content_hash=revision.content_hash,
            positive_atoms=revision.positive_atoms,
            negative_atoms=revision.negative_atoms,
        )


def _service() -> tuple[PromptCatalogService, _CatalogRepository]:
    repository = _CatalogRepository()
    return (
        PromptCatalogService(
            repository=repository,
            identities=_FixedIdentities(),
        ),
        repository,
    )


def _create_command() -> CreatePromptComponentCommand:
    return CreatePromptComponentCommand(
        kind=" scene ",
        component_key=" rooftop_scene ",
        name=" Rooftop ",
        tags=(" night ", "", "night", "city"),
        notes=" reusable ",
        positive_atoms=prompt_atom_usages_from_text(" skyline "),
        negative_atoms=prompt_atom_usages_from_text(" blur "),
    )


def test_prompt_revision_identity_is_content_and_component_stable() -> None:
    first = prompt_revision_identity("component", "hero", "blur")
    repeated = prompt_revision_identity("component", "hero", "blur")
    changed_component = prompt_revision_identity("other", "hero", "blur")

    assert first == repeated
    assert first[0].startswith("prompt-revision-")
    assert changed_component[0] != first[0]
    assert changed_component[1] == first[1]


def test_imported_prompt_component_identity_is_stable_and_source_scoped() -> (
    None
):
    first = imported_prompt_component_uid("legacy_playground", "17")

    assert first == imported_prompt_component_uid("legacy_playground", "17")
    assert first != imported_prompt_component_uid("another_source", "17")
    with pytest.raises(
        PromptCatalogValidationError,
        match="requires source and source_key",
    ):
        imported_prompt_component_uid("", "17")


def test_prompt_catalog_service_creates_normalized_component() -> None:
    service, _repository = _service()

    component = service.create_component(_create_command())

    assert component.component_uid == "prompt-component-fixed"
    assert component.kind == "scene"
    assert component.component_key == "rooftop_scene"
    assert component.name == "Rooftop"
    assert component.tags == ("night", "city")
    assert component.notes == "reusable"
    assert component.latest_revision.positive_text == "skyline"

    generated = service.create_component(
        replace(_create_command(), component_key="")
    )
    assert generated.component_key.startswith("rooftop_scene_")


def test_prompt_component_key_is_readable_and_identity_scoped() -> None:
    first = prompt_component_key("scene", " Café Roof! ", "component-1")

    assert first.startswith("cafe_roof_scene_")
    assert first == prompt_component_key(
        "scene", " Café Roof! ", "component-1"
    )
    assert first != prompt_component_key("scene", "Café Roof!", "component-2")
    assert prompt_component_key("pose", "***", "component-1").startswith(
        "item_pose_"
    )


@pytest.mark.parametrize(
    ("field", "command"),
    [
        ("kind", replace(_create_command(), kind="")),
        ("name", replace(_create_command(), name="")),
        (
            "prompt revision",
            replace(_create_command(), positive_atoms=(), negative_atoms=()),
        ),
    ],
)
def test_prompt_catalog_service_rejects_invalid_component(
    field: str,
    command: CreatePromptComponentCommand,
) -> None:
    service, _repository = _service()

    with pytest.raises(PromptCatalogValidationError, match=field):
        service.create_component(command)


def test_prompt_catalog_service_normalizes_renderer_validation_errors() -> (
    None
):
    service, _repository = _service()

    with pytest.raises(PromptCatalogValidationError, match="text"):
        service.create_component(
            replace(
                _create_command(),
                positive_atoms=(PromptAtomUsage("", 1000),),
            )
        )


def test_prompt_catalog_service_appends_immutable_revision() -> None:
    service, _repository = _service()

    revision = service.add_revision(
        RevisePromptComponentCommand(
            component_uid=" prompt-component-fixed ",
            positive_atoms=prompt_atom_usages_from_text(" hero:1.2 "),
            negative_atoms=prompt_atom_usages_from_text(" blur "),
        )
    )

    assert revision.revision_number == 2
    assert revision.positive_text == "hero:1.2"

    with pytest.raises(PromptCatalogValidationError, match="prompt revision"):
        service.add_revision(
            RevisePromptComponentCommand(
                component_uid="prompt-component-fixed",
                positive_atoms=(),
                negative_atoms=(),
            )
        )


def test_prompt_catalog_service_updates_only_mutable_metadata() -> None:
    service, _repository = _service()
    original = service.create_component(_create_command())

    updated = service.update_metadata(
        UpdatePromptComponentMetadataCommand(
            component_uid=original.component_uid,
            name=" Rooftop Night ",
            tags=("night", "night", "urban"),
            notes=" edited ",
        )
    )

    assert updated.name == "Rooftop Night"
    assert updated.tags == ("night", "urban")
    assert updated.notes == "edited"
    assert updated.latest_revision == original.latest_revision

    with pytest.raises(PromptCatalogValidationError, match="name"):
        service.update_metadata(
            UpdatePromptComponentMetadataCommand(
                component_uid=original.component_uid,
                name="",
                tags=(),
                notes="",
            )
        )


def test_prompt_catalog_service_updates_metadata_and_revision_atomically() -> (
    None
):
    service, _repository = _service()
    original = service.create_component(_create_command())

    updated = service.update_component(
        UpdatePromptComponentCommand(
            component_uid=original.component_uid,
            name=" Rainy Rooftop ",
            tags=(" rain ", "rain"),
            notes=" changed ",
            positive_atoms=prompt_atom_usages_from_text(" skyline, rain "),
            negative_atoms=prompt_atom_usages_from_text(" blur "),
        )
    )

    assert updated.name == "Rainy Rooftop"
    assert updated.tags == ("rain",)
    assert updated.latest_revision.revision_number == 2
    assert service.get_component(original.component_uid) == updated

    with pytest.raises(PromptCatalogValidationError, match="prompt revision"):
        service.update_component(
            UpdatePromptComponentCommand(
                original.component_uid,
                "name",
                (),
                "",
                (),
                (),
            )
        )


def test_prompt_catalog_service_archives_restores_and_lists() -> None:
    service, repository = _service()
    component = service.create_component(_create_command())

    archived = service.set_archived(component.component_uid, archived=True)
    restored = service.set_archived(component.component_uid, archived=False)
    listed = service.list_components(include_archived=True)
    revisions = service.list_revisions(component.component_uid)

    assert archived.archived is True
    assert restored.archived is False
    assert listed == (restored,)
    assert revisions == (restored.latest_revision,)
    assert repository.include_archived is True

    with pytest.raises(PromptCatalogValidationError, match="component_uid"):
        service.set_archived("", archived=True)
    with pytest.raises(PromptCatalogValidationError, match="component_uid"):
        service.list_revisions("")

    assert service.list_components_for_revisions(
        (restored.latest_revision.revision_uid,)
    ) == (restored,)
    assert service.list_composition_components("composition-a") == ()
    with pytest.raises(PromptCatalogValidationError, match="revision_uid"):
        service.list_components_for_revisions(("",))
    with pytest.raises(PromptCatalogValidationError, match="composition_uid"):
        service.list_composition_components("")


def test_sqlite_prompt_catalog_preserves_revisions_and_archive_state(
    tmp_path: Path,
) -> None:
    database_path = tmp_path / "comfyreview.sqlite3"
    CanonicalSchemaManager(database_path).prepare_startup()
    service = PromptCatalogService(
        repository=SqlitePromptCatalogRepository(database_path),
        identities=_FixedIdentities(),
    )

    created = service.create_component(_create_command())
    revision = service.add_revision(
        RevisePromptComponentCommand(
            component_uid=created.component_uid,
            positive_atoms=prompt_atom_usages_from_text("skyline, rain"),
            negative_atoms=prompt_atom_usages_from_text("blur"),
        )
    )
    repeated = service.add_revision(
        RevisePromptComponentCommand(
            component_uid=created.component_uid,
            positive_atoms=prompt_atom_usages_from_text("skyline, rain"),
            negative_atoms=prompt_atom_usages_from_text("blur"),
        )
    )
    renamed = service.update_metadata(
        UpdatePromptComponentMetadataCommand(
            component_uid=created.component_uid,
            name="Rainy Rooftop",
            tags=("rain",),
            notes="catalog metadata",
        )
    )
    service.set_archived(created.component_uid, archived=True)

    assert revision == repeated
    assert revision.revision_number == 2
    assert renamed.latest_revision == revision
    assert service.list_components() == ()
    [archived] = service.list_components(include_archived=True)
    assert archived.archived is True
    assert service.list_revisions(created.component_uid) == (
        created.latest_revision,
        revision,
    )
    with pytest.raises(KeyError, match="Unknown prompt component"):
        service.list_revisions("missing")
    assert archived.name == "Rainy Rooftop"
    updated = service.update_component(
        UpdatePromptComponentCommand(
            component_uid=created.component_uid,
            name="Storm Rooftop",
            tags=("storm",),
            notes="atomic",
            positive_atoms=prompt_atom_usages_from_text("skyline, storm"),
            negative_atoms=prompt_atom_usages_from_text("blur"),
        )
    )
    assert updated.latest_revision.revision_number == 2
    assert updated.current_revision == created.latest_revision
    assert updated.latest_manual_variant is not None
    assert updated.latest_manual_variant.source_revision_uid == (
        created.latest_revision.revision_uid
    )
    assert updated.latest_manual_variant.positive_atoms == (
        prompt_atom_usages_from_text("skyline, storm")
    )
    assert service.get_component(created.component_uid) == updated
    with sqlite3.connect(database_path) as connection:
        assert connection.execute(
            "SELECT COUNT(*) FROM prompt_components"
        ).fetchone() == (1,)
        assert connection.execute(
            "SELECT COUNT(*) FROM prompt_revisions"
        ).fetchone() == (2,)
        assert connection.execute(
            "SELECT COUNT(*) FROM prompt_component_candidates"
        ).fetchone() == (1,)


def test_catalog_content_edits_deduplicate_candidates_and_atom_identity(
    tmp_path: Path,
) -> None:
    database_path = tmp_path / "comfyreview.sqlite3"
    CanonicalSchemaManager(database_path).prepare_startup()
    service = PromptCatalogService(
        repository=SqlitePromptCatalogRepository(database_path),
        identities=_FixedIdentities(),
    )
    created = service.create_component(_create_command())
    weight_only = UpdatePromptComponentCommand(
        component_uid=created.component_uid,
        name=created.name,
        tags=created.tags,
        notes=created.notes,
        positive_atoms=(PromptAtomUsage("skyline", 1200),),
        negative_atoms=created.latest_revision.negative_atoms,
    )

    first = service.update_component(weight_only)
    repeated = service.update_component(weight_only)
    changed_text = service.update_component(
        UpdatePromptComponentCommand(
            component_uid=created.component_uid,
            name=created.name,
            tags=created.tags,
            notes=created.notes,
            positive_atoms=(PromptAtomUsage("city skyline", 1200),),
            negative_atoms=created.latest_revision.negative_atoms,
        )
    )
    returned_to_first = service.update_component(weight_only)

    assert first.latest_manual_variant == repeated.latest_manual_variant
    assert changed_text.latest_manual_variant != first.latest_manual_variant
    assert (
        returned_to_first.latest_manual_variant == first.latest_manual_variant
    )
    with sqlite3.connect(database_path) as connection:
        assert connection.execute(
            "SELECT COUNT(*) FROM prompt_component_candidates"
        ).fetchone() == (2,)
        skyline_ids = connection.execute(
            """
            SELECT DISTINCT atom.id
            FROM prompt_atoms AS atom
            LEFT JOIN prompt_revision_atom_usages AS revision_usage
              ON revision_usage.atom_id = atom.id
            LEFT JOIN prompt_candidate_atom_usages AS candidate_usage
              ON candidate_usage.atom_id = atom.id
            WHERE atom.canonical_text = 'skyline'
              AND revision_usage.atom_id IS NOT NULL
              AND candidate_usage.atom_id IS NOT NULL
            """
        ).fetchall()
        assert len(skyline_ids) == 1
        assert connection.execute(
            "SELECT COUNT(*) FROM prompt_atoms "
            "WHERE canonical_text = 'city skyline'"
        ).fetchone() == (1,)
        assert connection.execute(
            "SELECT COUNT(*) FROM prompt_component_manual_variants"
        ).fetchone() == (3,)


def test_prompt_catalog_hides_generation_provenance_components(
    tmp_path: Path,
) -> None:
    database_path = tmp_path / "comfyreview.sqlite3"
    CanonicalSchemaManager(database_path).prepare_startup()
    service = PromptCatalogService(
        repository=SqlitePromptCatalogRepository(database_path),
        identities=_FixedIdentities(),
    )
    created = service.create_component(_create_command())
    with sqlite3.connect(database_path) as connection:
        connection.execute(
            "UPDATE prompt_components "
            "SET catalog_role = 'generation_provenance' "
            "WHERE component_uid = ?",
            (created.component_uid,),
        )

    assert service.list_components(include_archived=True) == ()
    with pytest.raises(KeyError, match="Unknown prompt component"):
        service.get_component(created.component_uid)
    with pytest.raises(KeyError, match="Unknown prompt component"):
        service.add_revision(
            RevisePromptComponentCommand(
                component_uid=created.component_uid,
                positive_atoms=(PromptAtomUsage("changed", 1000),),
                negative_atoms=(),
            )
        )


def test_catalog_records_an_existing_calculated_recipe_as_manual(
    tmp_path: Path,
) -> None:
    database_path = tmp_path / "comfyreview.sqlite3"
    CanonicalSchemaManager(database_path).prepare_startup()
    service = PromptCatalogService(
        repository=SqlitePromptCatalogRepository(database_path),
        identities=_FixedIdentities(),
    )
    created = service.create_component(_create_command())
    calculated = service.materialize_candidate(
        MaterializePromptCandidateCommand(
            component_uid=created.component_uid,
            source_revision_uid=created.standard_revision.revision_uid,
            candidate_type="calculated",
            positive_atoms=(PromptAtomUsage("skyline", 1150),),
            negative_atoms=created.standard_revision.negative_atoms,
        )
    )

    updated = service.update_component(
        UpdatePromptComponentCommand(
            component_uid=created.component_uid,
            name=created.name,
            tags=created.tags,
            notes=created.notes,
            positive_atoms=calculated.positive_atoms,
            negative_atoms=calculated.negative_atoms,
        )
    )

    manual_variant = updated.latest_manual_variant
    assert manual_variant is not None
    assert manual_variant == calculated
    assert manual_variant.candidate_type == "calculated"
    with sqlite3.connect(database_path) as connection:
        assert connection.execute(
            "SELECT COUNT(*) FROM prompt_component_candidates"
        ).fetchone() == (1,)
        assert connection.execute(
            "SELECT COUNT(*) FROM prompt_component_manual_variants"
        ).fetchone() == (1,)


def test_catalog_candidate_failure_rolls_back_metadata(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    database_path = tmp_path / "comfyreview.sqlite3"
    CanonicalSchemaManager(database_path).prepare_startup()
    repository = SqlitePromptCatalogRepository(database_path)
    service = PromptCatalogService(
        repository=repository,
        identities=_FixedIdentities(),
    )
    created = service.create_component(_create_command())

    def fail_candidate(*_args, **_kwargs) -> int:
        raise RuntimeError("candidate write failed")

    monkeypatch.setattr(repository, "_insert_candidate", fail_candidate)
    with pytest.raises(RuntimeError, match="candidate write failed"):
        service.update_component(
            UpdatePromptComponentCommand(
                component_uid=created.component_uid,
                name="Should Roll Back",
                tags=("changed",),
                notes="changed",
                positive_atoms=(PromptAtomUsage("changed", 1000),),
                negative_atoms=(),
            )
        )

    restored = service.get_component(created.component_uid)
    assert restored.name == created.name
    assert restored.tags == created.tags
    assert restored.latest_manual_variant is None


def test_catalog_materializes_only_weight_changes_for_calculated_candidates(
    tmp_path: Path,
) -> None:
    database_path = tmp_path / "comfyreview.sqlite3"
    CanonicalSchemaManager(database_path).prepare_startup()
    service = PromptCatalogService(
        repository=SqlitePromptCatalogRepository(database_path),
        identities=_FixedIdentities(),
    )
    created = service.create_component(_create_command())

    candidate = service.materialize_candidate(
        MaterializePromptCandidateCommand(
            component_uid=created.component_uid,
            source_revision_uid=created.latest_revision.revision_uid,
            candidate_type="calculated",
            positive_atoms=(PromptAtomUsage("skyline", 1150),),
            negative_atoms=created.latest_revision.negative_atoms,
        )
    )
    repeated = service.materialize_candidate(
        MaterializePromptCandidateCommand(
            component_uid=created.component_uid,
            source_revision_uid=created.latest_revision.revision_uid,
            candidate_type="calculated",
            positive_atoms=(PromptAtomUsage("skyline", 1150),),
            negative_atoms=created.latest_revision.negative_atoms,
        )
    )

    assert repeated == candidate
    assert service.get_candidate(candidate.candidate_uid) == candidate
    with pytest.raises(PromptCatalogValidationError, match="only change"):
        service.materialize_candidate(
            MaterializePromptCandidateCommand(
                component_uid=created.component_uid,
                source_revision_uid=created.latest_revision.revision_uid,
                candidate_type="next_test",
                positive_atoms=(PromptAtomUsage("different atom", 1000),),
                negative_atoms=created.latest_revision.negative_atoms,
            )
        )
    for command, message in (
        (
            MaterializePromptCandidateCommand(
                component_uid=created.component_uid,
                source_revision_uid=created.latest_revision.revision_uid,
                candidate_type="unsupported",
                positive_atoms=created.latest_revision.positive_atoms,
                negative_atoms=created.latest_revision.negative_atoms,
            ),
            "invalid candidate_type",
        ),
        (
            MaterializePromptCandidateCommand(
                component_uid=created.component_uid,
                source_revision_uid="revision-missing",
                candidate_type="manual",
                positive_atoms=created.latest_revision.positive_atoms,
                negative_atoms=created.latest_revision.negative_atoms,
            ),
            "unknown source revision",
        ),
        (
            MaterializePromptCandidateCommand(
                component_uid="component-other",
                source_revision_uid=created.latest_revision.revision_uid,
                candidate_type="manual",
                positive_atoms=created.latest_revision.positive_atoms,
                negative_atoms=created.latest_revision.negative_atoms,
            ),
            "does not belong",
        ),
    ):
        with pytest.raises(PromptCatalogValidationError, match=message):
            service.materialize_candidate(command)


def test_sqlite_prompt_catalog_reads_exact_revision_and_composition(
    tmp_path: Path,
) -> None:
    database_path = tmp_path / "comfyreview.sqlite3"
    CanonicalSchemaManager(database_path).prepare_startup()
    repository = SqlitePromptCatalogRepository(database_path)
    service = PromptCatalogService(
        repository=repository,
        identities=_FixedIdentities(),
    )
    created = service.create_component(
        replace(_create_command(), kind="character")
    )
    revised = service.add_revision(
        RevisePromptComponentCommand(
            created.component_uid,
            prompt_atom_usages_from_text("new prompt"),
            prompt_atom_usages_from_text("new negative"),
        )
    )
    with sqlite3.connect(database_path) as connection:
        composition_id = connection.execute(
            "INSERT INTO prompt_compositions(composition_uid) VALUES (?)",
            ("composition-exact",),
        ).lastrowid
        revision_id = connection.execute(
            "SELECT id FROM prompt_revisions WHERE revision_uid = ?",
            (created.latest_revision.revision_uid,),
        ).fetchone()[0]
        revised_id = connection.execute(
            "SELECT id FROM prompt_revisions WHERE revision_uid = ?",
            (revised.revision_uid,),
        ).fetchone()[0]
        connection.execute(
            """
            INSERT INTO prompt_composition_revisions(
                composition_id, slot, position, revision_id
            ) VALUES (?, 'character', 0, ?)
            """,
            (composition_id, revision_id),
        )
        positive_prompt_id = connection.execute(
            "INSERT INTO prompts(scope, prompt_hash, text) "
            "VALUES ('pos', 'positive-hash', 'Aiko') RETURNING id"
        ).fetchone()[0]
        negative_prompt_id = connection.execute(
            "INSERT INTO prompts(scope, prompt_hash, text) "
            "VALUES ('neg', 'negative-hash', '') RETURNING id"
        ).fetchone()[0]
        generation_id = connection.execute(
            """
            INSERT INTO generations(
                generation_uid, model_branch, checkpoint, combo_key,
                positive_prompt_id, negative_prompt_id
            ) VALUES (
                'generation-current-composition', 'anime', 'model.safetensors',
                'combo', ?, ?
            ) RETURNING id
            """,
            (positive_prompt_id, negative_prompt_id),
        ).fetchone()[0]
        image_id = connection.execute(
            """
            INSERT INTO images(
                image_uid, generation_id, output_node_id, output_index,
                png_path, output_role, content_hash
            ) VALUES (
                'image-current-composition', ?, 'save', 0,
                'output/image.png', 'primary', 'image-hash'
            ) RETURNING id
            """,
            (generation_id,),
        ).fetchone()[0]
        current_composition_id = connection.execute(
            """
            INSERT INTO image_catalog_compositions(
                composition_uid, image_id, version, source
            ) VALUES ('image-catalog-current', ?, 1, 'editorial')
            RETURNING id
            """,
            (image_id,),
        ).fetchone()[0]
        connection.execute(
            """
            INSERT INTO image_catalog_composition_revisions(
                composition_id, revision_id, position
            ) VALUES (?, ?, 0), (?, ?, 1)
            """,
            (
                current_composition_id,
                revised_id,
                current_composition_id,
                revision_id,
            ),
        )

    [exact] = repository.list_components_for_revisions(
        (created.latest_revision.revision_uid,)
    )
    [composition] = repository.list_composition_components("composition-exact")
    current_composition = repository.list_composition_components(
        "image-catalog-current"
    )

    assert exact.latest_revision == created.latest_revision
    assert composition == exact
    assert tuple(
        component.latest_revision.revision_uid
        for component in current_composition
    ) == (revised.revision_uid, created.latest_revision.revision_uid)
    assert repository.list_components_for_revisions(("missing",)) == ()
    assert repository.list_components_for_revisions(()) == ()
    assert repository.list_composition_components("missing") == ()

    with sqlite3.connect(database_path) as connection:
        connection.execute(
            "UPDATE prompt_components SET catalog_role = "
            "'generation_provenance' WHERE component_uid = ?",
            (created.component_uid,),
        )

    assert repository.list_composition_components("composition-exact") == ()

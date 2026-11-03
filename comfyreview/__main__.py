"""Command-line entry point for explicit ComfyReview maintenance."""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

from comfyreview.application import (
    CanonicalSchemaReport,
    GenerationMutationError,
    GenerationValidationError,
    ImageGeometryProjectionService,
    LegacySchemaReport,
    LegacySchemaValidationError,
    PromptPromotionCoordinator,
    PromptVariantGuidanceService,
)
from comfyreview.importers import (
    CatalogNormalizationAuditor,
    CatalogNormalizationRebuilder,
    CatalogNormalizationValidationError,
    CatalogRecoveryAuditor,
    CatalogRecoveryRebuilder,
    ContentLevelAuditor,
    ContentLevelRecovery,
    ContentLevelRecoveryValidationError,
    GeneratorStateRepairer,
    LegacyCompositionAuditor,
    LegacyCompositionImporter,
    LegacyCompositionRecoveryError,
    LegacyCompositionValidationError,
    LegacyFeatureImportRecoveryError,
    LegacyFeatureImportValidationError,
    LegacyOutputAuditor,
    LegacyOutputImporter,
    LegacyOutputImportRecoveryError,
    LegacyOutputImportValidationError,
    LegacyPromptAuditor,
    LegacyPromptImporter,
    LegacyPromptImportRecoveryError,
    LegacyPromptImportValidationError,
    LegacyProvenanceAuditor,
    LegacyProvenanceRecovery,
    LegacyProvenanceValidationError,
    SqliteLegacyFeatureMigration,
)
from comfyreview.providers import (
    LocalLegacyOutputImportSource,
    PngHeaderDimensionReader,
)
from comfyreview.repositories.sqlite import (
    CanonicalSchemaManager,
    CanonicalSchemaValidationError,
    LegacySchemaManager,
    SqliteImageGeometryRepository,
    SqlitePromptPromotionRepository,
    SqlitePromptVariantEvidenceRepository,
)
from comfyreview.repositories.sqlite.legacy_output_import import (
    SqliteLegacyOutputImportRepository,
)
from comfyreview.settings import load_legacy_migration_settings, load_settings

_DATABASE_NAMES = (
    "ratings",
    "prompt_tokens",
    "arena",
    "curation",
    "playground",
    "combo_prompts",
    "images",
    "prompt_ratings",
    "mv_queue",
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m comfyreview")
    commands = parser.add_subparsers(dest="command", required=True)

    legacy = commands.add_parser("legacy-db")
    legacy_actions = legacy.add_subparsers(dest="action", required=True)
    for action_name in ("validate", "upgrade"):
        action = legacy_actions.add_parser(action_name)
        action.add_argument(
            "--database",
            action="append",
            choices=_DATABASE_NAMES,
            dest="databases",
        )
        if action_name == "upgrade":
            action.add_argument("--backup-dir", type=Path)

    canonical = commands.add_parser("canonical-db")
    canonical_actions = canonical.add_subparsers(
        dest="action",
        required=True,
    )
    canonical_actions.add_parser("validate")
    canonical_upgrade = canonical_actions.add_parser("upgrade")
    canonical_upgrade.add_argument("--backup-dir", type=Path)
    canonical_upgrade.add_argument("--output", type=Path, required=True)
    canonical_upgrade.add_argument("--generator-state", type=Path)
    canonical_actions.add_parser("rebuild-image-geometry")

    legacy_output = commands.add_parser("legacy-output")
    output_actions = legacy_output.add_subparsers(
        dest="action",
        required=True,
    )
    output_audit = output_actions.add_parser("audit")
    output_audit.add_argument("--output-root", type=Path)
    output_audit.add_argument("--database", type=Path)
    output_audit.add_argument("--report", type=Path)
    output_import = output_actions.add_parser("import")
    output_import.add_argument("--report", type=Path)
    output_import.add_argument("--backup-dir", type=Path)

    legacy_features = commands.add_parser("legacy-features")
    feature_actions = legacy_features.add_subparsers(
        dest="action",
        required=True,
    )
    feature_audit = feature_actions.add_parser("audit")
    feature_audit.add_argument("--report", type=Path)
    feature_import = feature_actions.add_parser("import")
    feature_import.add_argument("--report", type=Path)
    feature_import.add_argument("--backup-dir", type=Path)

    legacy_prompts = commands.add_parser("legacy-prompts")
    prompt_actions = legacy_prompts.add_subparsers(
        dest="action",
        required=True,
    )
    prompt_audit = prompt_actions.add_parser("audit")
    prompt_audit.add_argument("--source", type=Path)
    prompt_audit.add_argument("--database", type=Path)
    prompt_audit.add_argument("--report", type=Path)
    prompt_import = prompt_actions.add_parser("import")
    prompt_import.add_argument("--source", type=Path)
    prompt_import.add_argument("--database", type=Path)
    prompt_import.add_argument("--report", type=Path)
    prompt_import.add_argument("--backup-dir", type=Path)

    legacy_compositions = commands.add_parser("legacy-compositions")
    composition_actions = legacy_compositions.add_subparsers(
        dest="action",
        required=True,
    )
    composition_audit = composition_actions.add_parser("audit")
    composition_audit.add_argument("--source", type=Path)
    composition_audit.add_argument("--database", type=Path)
    composition_audit.add_argument("--report", type=Path)
    composition_import = composition_actions.add_parser("import")
    composition_import.add_argument("--source", type=Path)
    composition_import.add_argument("--database", type=Path)
    composition_import.add_argument("--report", type=Path)
    composition_import.add_argument("--backup-dir", type=Path)

    legacy_provenance = commands.add_parser("legacy-provenance")
    provenance_actions = legacy_provenance.add_subparsers(
        dest="action",
        required=True,
    )
    provenance_audit = provenance_actions.add_parser("audit")
    provenance_audit.add_argument("--database", type=Path)
    provenance_audit.add_argument("--report", type=Path)
    provenance_audit.add_argument("--curation", type=Path)
    provenance_recover = provenance_actions.add_parser("recover")
    provenance_recover.add_argument("--database", type=Path)
    provenance_recover.add_argument("--report", type=Path)
    provenance_recover.add_argument("--output", type=Path, required=True)

    content_levels = commands.add_parser("content-levels")
    content_level_actions = content_levels.add_subparsers(
        dest="action", required=True
    )
    content_level_audit = content_level_actions.add_parser("audit")
    content_level_audit.add_argument("--database", type=Path)
    content_level_audit.add_argument("--curation", type=Path, required=True)
    content_level_audit.add_argument("--report", type=Path)
    content_level_recover = content_level_actions.add_parser("recover")
    content_level_recover.add_argument("--database", type=Path)
    content_level_recover.add_argument("--report", type=Path, required=True)
    content_level_recover.add_argument("--output", type=Path, required=True)

    generation = commands.add_parser("generation")
    generation_actions = generation.add_subparsers(
        dest="action",
        required=True,
    )
    generation_reconcile = generation_actions.add_parser("reconcile")
    generation_reconcile.add_argument("generation_uid")
    generation_reconcile.add_argument("--prompt-id")
    prompt_promotions = commands.add_parser("prompt-promotions")
    promotion_actions = prompt_promotions.add_subparsers(
        dest="action", required=True
    )
    for action_name in ("audit", "reconcile"):
        action = promotion_actions.add_parser(action_name)
        action.add_argument("--database", type=Path)
    catalog_normalization = commands.add_parser("catalog-normalization")
    catalog_actions = catalog_normalization.add_subparsers(
        dest="action", required=True
    )
    catalog_audit = catalog_actions.add_parser("audit")
    catalog_audit.add_argument("--database", type=Path)
    catalog_audit.add_argument("--report", type=Path)
    catalog_audit.add_argument("--mapping", type=Path)
    catalog_rebuild = catalog_actions.add_parser("rebuild")
    catalog_rebuild.add_argument("--database", type=Path)
    catalog_rebuild.add_argument("--audit", type=Path)
    catalog_rebuild.add_argument("--mapping", type=Path)
    catalog_rebuild.add_argument("--output", type=Path, required=True)
    catalog_rebuild.add_argument("--replace", action="store_true")
    recovery_audit = catalog_actions.add_parser("recovery-audit")
    recovery_audit.add_argument("--target", type=Path)
    recovery_audit.add_argument("--evidence", type=Path)
    recovery_audit.add_argument("--compatibility", type=Path)
    recovery_audit.add_argument("--output-root", type=Path)
    recovery_audit.add_argument("--card-runtime", type=Path)
    recovery_audit.add_argument("--report", type=Path)
    recovery_audit.add_argument("--mapping", type=Path)
    recovery_rebuild = catalog_actions.add_parser("recovery-rebuild")
    recovery_rebuild.add_argument("--target", type=Path)
    recovery_rebuild.add_argument("--evidence", type=Path)
    recovery_rebuild.add_argument("--compatibility", type=Path)
    recovery_rebuild.add_argument("--output-root", type=Path)
    recovery_rebuild.add_argument("--audit", type=Path, required=True)
    recovery_rebuild.add_argument("--mapping", type=Path, required=True)
    recovery_rebuild.add_argument("--output", type=Path, required=True)
    generator_state_repair = catalog_actions.add_parser(
        "repair-generator-state"
    )
    generator_state_repair.add_argument("--database", type=Path)
    generator_state_repair.add_argument("--output", type=Path, required=True)
    return parser


def _run_catalog_normalization(options: argparse.Namespace) -> int:
    settings = load_settings()
    if options.action == "repair-generator-state":
        repair_result = GeneratorStateRepairer(
            options.database or settings.canonical_database_path
        ).repair(options.output)
        print(
            json.dumps(
                {
                    "output_path": str(repair_result.output_path),
                    "prompt_kinds": repair_result.prompt_kinds,
                    "source_database_sha256": (
                        repair_result.source_database_sha256
                    ),
                },
                ensure_ascii=False,
                sort_keys=True,
            )
        )
        return 0
    if options.action == "recovery-rebuild":
        result = CatalogRecoveryRebuilder(
            target_database_path=(
                options.target or settings.canonical_database_path
            ),
            evidence_database_path=(
                options.evidence
                or settings.data_directory
                / "migrations"
                / "comfyreview20261013old.sqlite3"
            ),
            compatibility_contract_path=(
                options.compatibility
                or settings.base_directory
                / "data"
                / "policies"
                / "playground-compatibility"
                / "v1.json"
            ),
            output_root=options.output_root or settings.output_root,
        ).rebuild(options.audit, options.mapping, options.output)
        print(
            json.dumps(
                {
                    "output_path": str(result.output_path),
                    "catalog_components": result.catalog_components,
                    "evidence_images": result.evidence_images,
                    "imported_images": result.imported_images,
                    "provenance_components": result.provenance_components,
                },
                ensure_ascii=False,
                sort_keys=True,
            )
        )
        return 0
    if options.action == "recovery-audit":
        report_path = options.report or (
            settings.data_directory / "reports" / "catalog-recovery-audit.json"
        )
        mapping_path = options.mapping or (
            settings.data_directory
            / "rehearsals"
            / "catalog-recovery-mapping.json"
        )
        audit_result = CatalogRecoveryAuditor(
            target_database_path=(
                options.target or settings.canonical_database_path
            ),
            evidence_database_path=(
                options.evidence
                or settings.data_directory
                / "migrations"
                / "comfyreview20261013old.sqlite3"
            ),
            compatibility_contract_path=(
                options.compatibility
                or settings.base_directory
                / "data"
                / "policies"
                / "playground-compatibility"
                / "v1.json"
            ),
            output_root=options.output_root or settings.output_root,
            card_runtime_database_path=options.card_runtime,
        ).audit(report_path, mapping_path)
        print(
            json.dumps(
                {
                    "report_path": str(audit_result.report_path),
                    "mapping_path": str(audit_result.mapping_path),
                    "target_catalog_components": (
                        audit_result.target_catalog_components
                    ),
                    "evidence_images": audit_result.evidence_images,
                    "unregistered_images": audit_result.unregistered_images,
                    "card_exclusions": audit_result.card_exclusions,
                },
                ensure_ascii=False,
                sort_keys=True,
            )
        )
        return 0
    database_path = options.database or settings.canonical_database_path
    report_path = getattr(options, "report", None) or (
        settings.data_directory
        / "reports"
        / "catalog-normalization-audit.json"
    )
    mapping_path = options.mapping or (
        settings.data_directory
        / "rehearsals"
        / "catalog-normalization-mapping.json"
    )
    if options.action == "rebuild":
        rebuild_result = CatalogNormalizationRebuilder(database_path).rebuild(
            options.audit or report_path,
            mapping_path,
            options.output,
            replace_source=bool(options.replace),
        )
        print(
            json.dumps(
                {
                    "output_path": str(rebuild_result.output_path),
                    "replaced_source": rebuild_result.replaced_source,
                    "live_images": rebuild_result.live_images,
                    "removed_images": rebuild_result.removed_images,
                    "atom_baselines": rebuild_result.atom_baselines,
                    "render_baselines": rebuild_result.render_baselines,
                },
                ensure_ascii=False,
                sort_keys=True,
            )
        )
        return 0
    normalization_audit_result = CatalogNormalizationAuditor(
        database_path
    ).audit(
        report_path,
        mapping_path,
    )
    print(
        json.dumps(
            {
                "report_path": str(normalization_audit_result.report_path),
                "mapping_path": str(normalization_audit_result.mapping_path),
                **normalization_audit_result.summary,
            },
            ensure_ascii=False,
            sort_keys=True,
        )
    )
    return 0


def _run_prompt_promotions(options: argparse.Namespace) -> int:
    settings = load_settings()
    database_path = options.database or settings.canonical_database_path
    coordinator = PromptPromotionCoordinator(
        guidance=PromptVariantGuidanceService(
            SqlitePromptVariantEvidenceRepository(database_path)
        ),
        repository=SqlitePromptPromotionRepository(database_path),
    )
    if options.action == "audit":
        decisions = coordinator.audit()
        payload = {
            "database": str(database_path),
            "evaluated": len(decisions),
            "eligible": sum(item.should_promote for item in decisions),
            "decisions": [
                {
                    "component_uid": item.component_uid,
                    "should_promote": item.should_promote,
                    "reason": item.reason,
                    "previous_revision_uid": item.previous_revision_uid,
                }
                for item in decisions
            ],
        }
    else:
        result = coordinator.reconcile_all()
        payload = {
            "database": str(database_path),
            "evaluated": result.evaluated,
            "eligible": result.eligible,
            "promoted": result.promoted,
            "promotion_uids": [item.promotion_uid for item in result.results],
        }
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 0


def _render_legacy(report: LegacySchemaReport) -> str:
    payload = {
        "initialized": list(report.initialized),
        "upgraded": list(report.upgraded),
        "issues": [
            {
                "database": issue.database,
                "code": issue.code,
                "detail": issue.detail,
            }
            for issue in report.issues
        ],
    }
    return json.dumps(payload, sort_keys=True)


def _render_canonical(report: CanonicalSchemaReport) -> str:
    payload = {
        "backup_path": (
            str(report.backup_path) if report.backup_path is not None else None
        ),
        "initialized": report.initialized,
        "schema_version": report.schema_version,
        "upgraded_from": report.upgraded_from,
        "warnings": list(report.warnings),
    }
    return json.dumps(payload, sort_keys=True)


def _run_legacy(options: argparse.Namespace) -> int:
    manager = LegacySchemaManager(load_legacy_migration_settings())
    if options.action == "validate":
        report = manager.validate(options.databases)
    else:
        report = manager.upgrade(
            options.databases,
            options.backup_dir,
        )
    print(_render_legacy(report))
    return 2 if report.issues else 0


def _run_canonical(options: argparse.Namespace) -> int:
    settings = load_settings()
    manager = CanonicalSchemaManager(settings.canonical_database_path)
    if options.action == "validate":
        report = manager.validate()
    elif options.action == "upgrade":
        report = manager.upgrade_to(
            options.output,
            options.backup_dir,
            options.generator_state,
        )
    else:
        manager.validate()
        result = ImageGeometryProjectionService(
            SqliteImageGeometryRepository(settings.canonical_database_path),
            PngHeaderDimensionReader(settings.output_root),
        ).rebuild()
        print(
            json.dumps(
                {
                    "projected": result.projected,
                    "diagnostics": [
                        {
                            "image_uid": item.image_uid,
                            "png_path": str(item.png_path),
                            "message": item.message,
                        }
                        for item in result.diagnostics
                    ],
                },
                sort_keys=True,
            )
        )
        return 2 if result.diagnostics else 0
    print(_render_canonical(report))
    return 0


def _run_legacy_output(options: argparse.Namespace) -> int:
    settings = load_settings()
    if options.action == "import":
        return _run_legacy_output_import(options)
    output_root = (
        options.output_root
        if options.output_root is not None
        else settings.output_root
    )
    database_path = (
        options.database
        if options.database is not None
        else settings.canonical_database_path
    )
    report_path = (
        options.report
        if options.report is not None
        else settings.data_directory / "reports" / "legacy-output-audit.json"
    )
    result = LegacyOutputAuditor(
        output_root=output_root,
        canonical_database_path=database_path,
    ).audit(report_path)
    payload = {
        "report_path": str(result.report_path),
        **result.summary,
        "conflict_fields": result.conflict_fields,
    }
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 0


class _CliImportObserver:
    def backup_created(self, backup_path: Path) -> None:
        payload = {
            "event": "legacy_output_import.backup_created",
            "backup_path": str(backup_path),
        }
        print(json.dumps(payload, sort_keys=True), file=sys.stderr)


class _CliFeatureImportObserver:
    def backup_created(self, backup_path: Path) -> None:
        payload = {
            "event": "legacy_feature_import.backup_created",
            "backup_path": str(backup_path),
        }
        print(json.dumps(payload, sort_keys=True), file=sys.stderr)


def _run_legacy_output_import(options: argparse.Namespace) -> int:
    settings = load_settings()
    report_path = (
        options.report
        if options.report is not None
        else settings.data_directory / "reports" / "legacy-output-audit.json"
    )
    database_path = settings.canonical_database_path
    repository = SqliteLegacyOutputImportRepository(database_path)
    result = LegacyOutputImporter(
        schema=CanonicalSchemaManager(database_path),
        source=LocalLegacyOutputImportSource(database_path),
        repository=repository,
        observer=_CliImportObserver(),
    ).import_audit(
        report_path,
        backup_directory=options.backup_dir,
    )
    geometry = ImageGeometryProjectionService(
        SqliteImageGeometryRepository(database_path),
        PngHeaderDimensionReader(settings.output_root),
    ).rebuild()
    payload = {
        "backup_path": str(result.backup_path),
        "new_images": result.new_images,
        "enriched_images": result.enriched_images,
        "new_generations": result.new_generations,
        "sampler_stages": result.sampler_stages,
        "excluded_without_sidecar": result.excluded_without_sidecar,
        "geometry_projected": geometry.projected,
        "geometry_diagnostics": [
            {
                "image_uid": item.image_uid,
                "png_path": str(item.png_path),
                "message": item.message,
            }
            for item in geometry.diagnostics
        ],
    }
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 0


def _run_legacy_features(options: argparse.Namespace) -> int:
    settings = load_settings()
    legacy = load_legacy_migration_settings()
    report_path = (
        options.report
        if options.report is not None
        else settings.data_directory / "reports" / "legacy-feature-audit.json"
    )
    migration = SqliteLegacyFeatureMigration(
        canonical_database_path=settings.canonical_database_path,
        ratings_database_path=legacy.ratings_database_path,
        arena_database_path=legacy.arena_database_path,
        curation_database_path=legacy.curation_database_path,
        images_projection_database_path=legacy.images_database_path,
        observer=_CliFeatureImportObserver(),
    )
    if options.action == "audit":
        audit_result = migration.audit(report_path)
        print(
            json.dumps(
                {
                    "report_path": str(audit_result.report_path),
                    **audit_result.summary,
                },
                sort_keys=True,
            )
        )
        return 2 if audit_result.summary["conflicts"] else 0
    import_result = migration.import_audit(
        report_path,
        backup_directory=options.backup_dir,
    )
    print(
        json.dumps(
            {
                "backup_path": str(import_result.backup_path),
                "rating_events": import_result.rating_events,
                "deduplicated_ratings": (import_result.deduplicated_ratings),
                "arena_matches": import_result.arena_matches,
                "curation_assignments": import_result.curation_assignments,
                "orphan_ratings": import_result.orphan_ratings,
                "orphan_arena_matches": (import_result.orphan_arena_matches),
                "orphan_curation_assignments": (
                    import_result.orphan_curation_assignments
                ),
            },
            sort_keys=True,
        )
    )
    return 0


def _run_legacy_prompts(options: argparse.Namespace) -> int:
    settings = load_settings()
    legacy = load_legacy_migration_settings()
    source_path = options.source or legacy.playground_database_path
    canonical_path = options.database or settings.canonical_database_path
    report_path = options.report or (
        settings.data_directory / "reports" / "legacy-prompt-audit.json"
    )
    if options.action == "audit":
        audit_result = LegacyPromptAuditor(
            source_database_path=source_path,
            canonical_database_path=canonical_path,
        ).audit(report_path)
        payload = {
            "report_path": str(audit_result.report_path),
            "items": audit_result.item_count,
        }
    else:
        import_result = LegacyPromptImporter(
            source_database_path=source_path,
            canonical_database_path=canonical_path,
        ).import_report(
            report_path,
            backup_directory=options.backup_dir,
        )
        payload = {
            "backup_path": str(import_result.backup_path),
            "created_components": import_result.created_components,
            "created_revisions": import_result.created_revisions,
            "updated_components": import_result.updated_components,
        }
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 0


def _run_legacy_compositions(options: argparse.Namespace) -> int:
    settings = load_settings()
    legacy = load_legacy_migration_settings()
    source_path = options.source or legacy.playground_database_path
    canonical_path = options.database or settings.canonical_database_path
    report_path = options.report or (
        settings.data_directory / "reports" / "legacy-composition-audit.json"
    )
    if options.action == "audit":
        audit_result = LegacyCompositionAuditor(
            source_database_path=source_path,
            canonical_database_path=canonical_path,
        ).audit(report_path)
        payload = {
            "report_path": str(audit_result.report_path),
            **audit_result.summary,
        }
        print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
        return 2 if audit_result.summary["conflict"] else 0
    import_result = LegacyCompositionImporter(
        source_database_path=source_path,
        canonical_database_path=canonical_path,
    ).import_report(
        report_path,
        backup_directory=options.backup_dir,
    )
    print(
        json.dumps(
            {
                "backup_path": str(import_result.backup_path),
                "linked_generations": import_result.linked_generations,
                "already_exact": import_result.already_exact,
            },
            sort_keys=True,
        )
    )
    return 0


def _run_legacy_provenance(options: argparse.Namespace) -> int:
    settings = load_settings()
    database_path = options.database or settings.canonical_database_path
    report_path = options.report or (
        settings.data_directory / "reports" / "legacy-provenance-audit.json"
    )
    if options.action == "audit":
        audit_result = LegacyProvenanceAuditor(
            database_path,
            curation_path=options.curation,
        ).audit(report_path)
        payload = {
            "report_path": str(audit_result.report_path),
            **audit_result.summary,
        }
    else:
        recovery_result = LegacyProvenanceRecovery(database_path).recover(
            report_path,
            options.output,
        )
        payload = {
            "output_path": str(recovery_result.output_path),
            "created_revisions": recovery_result.created_revisions,
            "relinked_generations": recovery_result.relinked_generations,
            "corrected_prompts": recovery_result.corrected_prompts,
            "created_lora_revisions": (recovery_result.created_lora_revisions),
            "bound_lora_usages": recovery_result.bound_lora_usages,
            "removed_lora_usages": recovery_result.removed_lora_usages,
        }
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 0


def _run_generation(options: argparse.Namespace) -> int:
    from comfyreview.bootstrap import build_application_container

    container = build_application_container(load_settings())
    container.canonical_schema.validate()
    result = container.generation_reconciliation.reconcile(
        options.generation_uid,
        prompt_id=options.prompt_id,
    )
    print(
        json.dumps(
            {
                "generation_uid": result.generation_uid,
                "prompt_id": result.prompt_id,
                "status": result.status,
            },
            sort_keys=True,
        )
    )
    return 2 if result.status == "reconciliation_required" else 0


def _run_content_levels(options: argparse.Namespace) -> int:
    settings = load_settings()
    database_path = options.database or settings.canonical_database_path
    if options.action == "audit":
        report_path = options.report or (
            settings.data_directory / "reports" / "content-level-audit.json"
        )
        audit_result = ContentLevelAuditor(
            database_path, options.curation
        ).audit(report_path)
        payload = {
            "report_path": str(audit_result.report_path),
            **audit_result.summary,
        }
    else:
        recovery_result = ContentLevelRecovery(database_path).recover(
            options.report, options.output
        )
        payload = {
            "output_path": str(recovery_result.output_path),
            "updated_components": recovery_result.updated_components,
            "reclassified_generations": (
                recovery_result.reclassified_generations
            ),
            "preserved_overrides": recovery_result.preserved_overrides,
            "removed_inactive_loras": (recovery_result.removed_inactive_loras),
        }
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 0


def main(arguments: list[str] | None = None) -> int:
    """Run a maintenance command and return its stable process exit code."""
    options = _parser().parse_args(arguments)
    try:
        if options.command == "legacy-db":
            return _run_legacy(options)
        if options.command == "canonical-db":
            return _run_canonical(options)
        if options.command == "legacy-features":
            return _run_legacy_features(options)
        if options.command == "legacy-prompts":
            return _run_legacy_prompts(options)
        if options.command == "legacy-compositions":
            return _run_legacy_compositions(options)
        if options.command == "legacy-provenance":
            return _run_legacy_provenance(options)
        if options.command == "generation":
            return _run_generation(options)
        if options.command == "prompt-promotions":
            return _run_prompt_promotions(options)
        if options.command == "catalog-normalization":
            return _run_catalog_normalization(options)
        if options.command == "content-levels":
            return _run_content_levels(options)
        return _run_legacy_output(options)
    except LegacySchemaValidationError as error:
        print(_render_legacy(error.report), file=sys.stderr)
        return 2
    except CanonicalSchemaValidationError as error:
        print(str(error), file=sys.stderr)
        return 2
    except LegacyOutputImportValidationError as error:
        print(str(error), file=sys.stderr)
        return 2
    except LegacyOutputImportRecoveryError as error:
        print(str(error), file=sys.stderr)
        return 1
    except LegacyFeatureImportValidationError as error:
        print(str(error), file=sys.stderr)
        return 2
    except LegacyFeatureImportRecoveryError as error:
        print(str(error), file=sys.stderr)
        return 1
    except LegacyPromptImportValidationError as error:
        print(str(error), file=sys.stderr)
        return 2
    except LegacyPromptImportRecoveryError as error:
        print(str(error), file=sys.stderr)
        return 1
    except LegacyCompositionValidationError as error:
        print(str(error), file=sys.stderr)
        return 2
    except LegacyCompositionRecoveryError as error:
        print(str(error), file=sys.stderr)
        return 1
    except LegacyProvenanceValidationError as error:
        print(str(error), file=sys.stderr)
        return 2
    except ContentLevelRecoveryValidationError as error:
        print(str(error), file=sys.stderr)
        return 2
    except CatalogNormalizationValidationError as error:
        print(str(error), file=sys.stderr)
        return 2
    except GenerationValidationError as error:
        print(str(error), file=sys.stderr)
        return 2
    except GenerationMutationError as error:
        print(str(error), file=sys.stderr)
        return 1
    except (OSError, sqlite3.DatabaseError, ValueError) as error:
        print(f"database operation failed: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

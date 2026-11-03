"""Validated two-source rebuild for canonical catalog recovery."""

from __future__ import annotations

import json
import os
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from comfyreview.importers.catalog_normalization import (
    CatalogNormalizationValidationError,
    logical_database_sha256,
    payload_sha256,
)
from comfyreview.importers.catalog_recovery import (
    _catalog_contract_sha256,
    _file_sha256,
    _open_read_only,
)
from comfyreview.importers.catalog_recovery_embedded import (
    EmbeddedPngRecoveryImporter,
)
from comfyreview.importers.catalog_recovery_sql import (
    CATALOG_KINDS,
    ensure_atom,
    replace_image_composition,
)
from comfyreview.repositories.sqlite import CanonicalSchemaManager


@dataclass(frozen=True, slots=True)
class CatalogRecoveryRebuildResult:
    """Describe one validated recovery output database."""

    output_path: Path
    catalog_components: int
    evidence_images: int
    imported_images: int
    provenance_components: int


class CatalogRecoveryRebuilder:
    """Rebuild canonical data from reviewed target and evidence sources."""

    def __init__(
        self,
        *,
        target_database_path: Path,
        evidence_database_path: Path,
        compatibility_contract_path: Path,
        output_root: Path,
    ) -> None:
        self._target_database_path = Path(target_database_path).resolve()
        self._evidence_database_path = Path(evidence_database_path).resolve()
        self._compatibility_contract_path = Path(
            compatibility_contract_path
        ).resolve()
        self._output_root = Path(output_root).resolve()

    def rebuild(
        self,
        report_path: Path,
        mapping_path: Path,
        output_path: Path,
    ) -> CatalogRecoveryRebuildResult:
        """Create a new v18 database without changing either source."""
        report, mapping = self._load_inputs(report_path, mapping_path)
        destination = Path(output_path).resolve()
        if destination in {
            self._target_database_path,
            self._evidence_database_path,
        }:
            raise CatalogNormalizationValidationError(
                "Catalog recovery output must differ from both sources"
            )
        if destination.exists():
            raise CatalogNormalizationValidationError(
                "Catalog recovery output database already exists"
            )
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_name(f".{destination.name}.tmp")
        temporary.unlink(missing_ok=True)
        source = sqlite3.connect(self._evidence_database_path, timeout=5)
        try:
            target = sqlite3.connect(temporary)
            try:
                source.backup(target)
            finally:
                target.close()
        finally:
            source.close()
        imported_images = 0
        try:
            target_source = _open_read_only(self._target_database_path)
            output = sqlite3.connect(temporary)
            output.row_factory = sqlite3.Row
            output.execute("PRAGMA foreign_keys = ON")
            try:
                output.execute("BEGIN IMMEDIATE")
                self._replace_non_character_catalog(output, target_source)
                self._replace_global_policies(output, target_source)
                self._replace_workspace(output, target_source)
                self._replace_evidence_compositions(output, mapping, report)
                imported_images = EmbeddedPngRecoveryImporter(
                    self._output_root
                ).import_reviewed(
                    output,
                    mapping=mapping,
                    report=report,
                )
                self._bind_generation_policies(output)
                self._clear_active_review_state(output)
                self._prune_unreferenced_provenance(output)
                output.commit()
            except Exception:
                output.rollback()
                raise
            finally:
                output.close()
                target_source.close()
            CanonicalSchemaManager(temporary).validate()
            counts = self._validate_result(temporary, report, imported_images)
            os.replace(temporary, destination)
        except Exception:
            temporary.unlink(missing_ok=True)
            raise
        return CatalogRecoveryRebuildResult(
            output_path=destination,
            catalog_components=counts["catalog_components"],
            evidence_images=counts["evidence_images"],
            imported_images=imported_images,
            provenance_components=counts["provenance_components"],
        )

    def _load_inputs(
        self,
        report_path: Path,
        mapping_path: Path,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        report = _read_object(report_path, "Catalog recovery audit")
        mapping = _read_object(mapping_path, "Catalog recovery mapping")
        if report.get("format_version") != 1:
            raise CatalogNormalizationValidationError(
                "Unsupported catalog recovery audit format"
            )
        if report.get("audit_sha256") != payload_sha256(
            report, "audit_sha256"
        ):
            raise CatalogNormalizationValidationError(
                "Catalog recovery audit checksum mismatch"
            )
        expected_paths = {
            "target_database": self._target_database_path,
            "evidence_database": self._evidence_database_path,
            "compatibility_contract": self._compatibility_contract_path,
        }
        for field, expected in expected_paths.items():
            if Path(str(report.get(field) or "")).resolve() != expected:
                raise CatalogNormalizationValidationError(
                    f"Catalog recovery {field} mismatch"
                )
        actual_hashes = {
            "target_database_sha256": logical_database_sha256(
                self._target_database_path
            ),
            "evidence_database_sha256": logical_database_sha256(
                self._evidence_database_path
            ),
            "compatibility_contract_sha256": _file_sha256(
                self._compatibility_contract_path
            ),
        }
        for field, actual in actual_hashes.items():
            if report.get(field) != actual or mapping.get(field) != actual:
                raise CatalogNormalizationValidationError(
                    f"Catalog recovery input changed: {field}"
                )
        if mapping.get("format_version") != 1:
            raise CatalogNormalizationValidationError(
                "Unsupported catalog recovery mapping format"
            )
        if mapping.get("audit_sha256") != report.get("audit_sha256"):
            raise CatalogNormalizationValidationError(
                "Catalog recovery mapping audit mismatch"
            )
        if mapping.get("mapping_sha256") != payload_sha256(
            mapping, "mapping_sha256"
        ):
            raise CatalogNormalizationValidationError(
                "Catalog recovery mapping checksum mismatch"
            )
        if mapping.get("complete") is not True:
            raise CatalogNormalizationValidationError(
                "Catalog recovery mapping is not marked complete"
            )
        if not bool(report.get("characters", {}).get("identical")):
            raise CatalogNormalizationValidationError(
                "Character histories differ between recovery sources"
            )
        if any(
            bool(item.get("card_provenance"))
            for item in report.get("evidence_images", [])
        ):
            raise CatalogNormalizationValidationError(
                "Canonical evidence contains Card Battler output"
            )
        self._validate_mapping(report, mapping)
        return report, mapping

    def _validate_mapping(
        self,
        report: dict[str, Any],
        mapping: dict[str, Any],
    ) -> None:
        evidence = {
            str(item["image_uid"]): item
            for item in report["evidence_images"]
            if not bool(item["deleted"])
        }
        assignments = _unique_by(
            mapping.get("evidence_image_assignments"),
            "image_uid",
            "evidence image assignment",
        )
        if set(assignments) != set(evidence):
            raise CatalogNormalizationValidationError(
                "Evidence image assignments are incomplete"
            )
        for uid, assignment in assignments.items():
            if assignment.get("reviewed") is not True:
                raise CatalogNormalizationValidationError(
                    f"Evidence image assignment is not reviewed: {uid}"
                )
            if assignment.get("character_revision_uids") != evidence[uid].get(
                "character_revision_uids"
            ):
                raise CatalogNormalizationValidationError(
                    f"Evidence Character assignment changed: {uid}"
                )
            targets = assignment.get("target_revision_uids")
            if not isinstance(targets, list):
                raise CatalogNormalizationValidationError(
                    f"Evidence target revisions are invalid: {uid}"
                )
        findings = {
            str(item["relative_path"]): item
            for item in report["unregistered_images"]
        }
        decisions = _unique_by(
            mapping.get("unregistered_images"),
            "relative_path",
            "unregistered image decision",
        )
        if set(decisions) != set(findings):
            raise CatalogNormalizationValidationError(
                "Unregistered image decisions are incomplete"
            )
        for relative, decision in decisions.items():
            finding = findings[relative]
            if decision.get("content_sha256") != finding.get("content_sha256"):
                raise CatalogNormalizationValidationError(
                    f"Unregistered image hash changed: {relative}"
                )
            action = decision.get("action")
            if finding.get("excluded_as_card_output"):
                if action != "exclude_card_output":
                    raise CatalogNormalizationValidationError(
                        f"Card output cannot be imported: {relative}"
                    )
                continue
            if decision.get("reviewed") is not True:
                raise CatalogNormalizationValidationError(
                    f"Unregistered image is not reviewed: {relative}"
                )
            if action not in {"exclude_unresolved", "import_character_draft"}:
                raise CatalogNormalizationValidationError(
                    f"Invalid unregistered image action: {relative}"
                )
            if (
                action == "import_character_draft"
                and not str(
                    decision.get("character_revision_uid") or ""
                ).strip()
            ):
                raise CatalogNormalizationValidationError(
                    f"Imported draft requires Character revision: {relative}"
                )

    @staticmethod
    def _replace_non_character_catalog(
        output: sqlite3.Connection,
        target: sqlite3.Connection,
    ) -> None:
        output.execute(
            "UPDATE prompt_components SET catalog_role = 'generation_provenance', "
            "archived_at = COALESCE(archived_at, datetime('now')) "
            "WHERE kind != 'character'"
        )
        component_ids: dict[int, int] = {}
        revision_ids: dict[int, int] = {}
        rows = target.execute(
            "SELECT * FROM prompt_components "
            "WHERE kind != 'character' AND catalog_role = 'catalog' "
            "ORDER BY id"
        ).fetchall()
        for row in rows:
            inserted = output.execute(
                "INSERT INTO prompt_components("
                "kind, component_key, name, tags, notes, created_at, updated_at, "
                "component_uid, archived_at, catalog_role"
                ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'catalog')",
                tuple(row[index] for index in range(1, 10)),
            ).lastrowid
            assert inserted is not None
            component_ids[int(row[0])] = int(inserted)
            for revision in target.execute(
                "SELECT * FROM prompt_revisions WHERE component_id = ? "
                "ORDER BY revision_number",
                (int(row[0]),),
            ):
                inserted_revision = output.execute(
                    "INSERT INTO prompt_revisions("
                    "revision_uid, component_id, revision_number, "
                    "positive_text, negative_text, content_hash, created_at"
                    ") VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (
                        revision[1],
                        int(inserted),
                        *tuple(revision[index] for index in range(3, 8)),
                    ),
                ).lastrowid
                assert inserted_revision is not None
                revision_ids[int(revision[0])] = int(inserted_revision)
                for usage in target.execute(
                    "SELECT atom.canonical_text, usage.scope, usage.position, "
                    "usage.weight_milli "
                    "FROM prompt_revision_atom_usages AS usage "
                    "JOIN prompt_atoms AS atom ON atom.id = usage.atom_id "
                    "WHERE usage.revision_id = ? "
                    "ORDER BY CASE usage.scope WHEN 'pos' THEN 0 ELSE 1 END, "
                    "usage.position",
                    (int(revision[0]),),
                ):
                    output.execute(
                        "INSERT INTO prompt_revision_atom_usages("
                        "revision_id, atom_id, scope, position, weight_milli"
                        ") VALUES (?, ?, ?, ?, ?)",
                        (
                            int(inserted_revision),
                            ensure_atom(output, str(usage[0])),
                            usage[1],
                            usage[2],
                            usage[3],
                        ),
                    )
        if component_ids:
            placeholders = ",".join("?" for _ in component_ids)
            output.execute(
                "DELETE FROM prompt_component_promotions "
                f"WHERE component_id IN ({placeholders})",
                tuple(component_ids.values()),
            )
        for promotion in target.execute(
            "SELECT promotion.* FROM prompt_component_promotions AS promotion "
            "JOIN prompt_components AS component "
            "ON component.id = promotion.component_id "
            "WHERE component.kind != 'character' "
            "AND component.catalog_role = 'catalog' ORDER BY promotion.id"
        ):
            output.execute(
                "INSERT INTO prompt_component_promotions("
                "promotion_uid, component_id, revision_id, previous_revision_id, "
                "policy_version, review_frontier, independent_image_count, "
                "review_count, deleted_count, lower_bound_score, expected_score, "
                "average_rating, reason, provisional, created_at"
                ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    promotion[1],
                    component_ids[int(promotion[2])],
                    revision_ids[int(promotion[3])],
                    (
                        revision_ids[int(promotion[4])]
                        if promotion[4] is not None
                        else None
                    ),
                    *tuple(promotion[index] for index in range(5, 16)),
                ),
            )

    @staticmethod
    def _replace_global_policies(
        output: sqlite3.Connection,
        target: sqlite3.Connection,
    ) -> None:
        output.execute("DELETE FROM generation_global_prompt_policies")
        output.execute("DELETE FROM global_prompt_policies")
        for policy in target.execute(
            "SELECT * FROM global_prompt_policies ORDER BY id"
        ):
            policy_id = output.execute(
                "INSERT INTO global_prompt_policies("
                "policy_uid, policy_key, policy_type, revision_number, name, "
                "content_level, active, created_at"
                ") VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                tuple(policy[index] for index in range(1, 9)),
            ).lastrowid
            assert policy_id is not None
            for usage in target.execute(
                "SELECT atom.canonical_text, usage.scope, usage.position, "
                "usage.weight_milli "
                "FROM global_prompt_policy_atom_usages AS usage "
                "JOIN prompt_atoms AS atom ON atom.id = usage.atom_id "
                "WHERE usage.policy_id = ? ORDER BY usage.scope, usage.position",
                (int(policy[0]),),
            ):
                output.execute(
                    "INSERT INTO global_prompt_policy_atom_usages("
                    "policy_id, atom_id, scope, position, weight_milli"
                    ") VALUES (?, ?, ?, ?, ?)",
                    (
                        int(policy_id),
                        ensure_atom(output, str(usage[0])),
                        usage[1],
                        usage[2],
                        usage[3],
                    ),
                )

    @staticmethod
    def _replace_workspace(
        output: sqlite3.Connection,
        target: sqlite3.Connection,
    ) -> None:
        output.execute("DELETE FROM playground_generator_loras")
        output.execute("DELETE FROM playground_generator_prompt_selections")
        output.execute("DELETE FROM playground_generator_state")
        state = target.execute(
            "SELECT * FROM playground_generator_state WHERE singleton_id = 1"
        ).fetchone()
        if state is not None:
            placeholders = ", ".join("?" for _ in state)
            output.execute(
                "INSERT INTO playground_generator_state VALUES ("
                + placeholders
                + ")",
                tuple(state),
            )
            selection = target.execute(
                "SELECT component.component_uid, revision.revision_uid, "
                "candidate.candidate_uid, prompt.kind, prompt.mode "
                "FROM playground_generator_prompt_selections AS prompt "
                "LEFT JOIN prompt_components AS component "
                "ON component.id = prompt.component_id "
                "LEFT JOIN prompt_revisions AS revision "
                "ON revision.id = prompt.revision_id "
                "LEFT JOIN prompt_component_candidates AS candidate "
                "ON candidate.id = prompt.candidate_id "
                "WHERE prompt.singleton_id = 1 AND prompt.kind = 'character'"
            ).fetchone()
            if selection is None:
                raise CatalogNormalizationValidationError(
                    "Target generator state has no Character selection"
                )
            identity = output.execute(
                "SELECT component.id, revision.id, candidate.id "
                "FROM prompt_components AS component "
                "JOIN prompt_revisions AS revision "
                "ON revision.component_id = component.id "
                "LEFT JOIN prompt_component_candidates AS candidate "
                "ON candidate.component_id = component.id "
                "AND candidate.candidate_uid IS ? "
                "WHERE component.component_uid = ? "
                "AND revision.revision_uid = ?",
                (selection[2], selection[0], selection[1]),
            ).fetchone()
            if identity is None:
                raise CatalogNormalizationValidationError(
                    "Target generator Character identity is unavailable"
                )
            output.execute(
                "INSERT INTO playground_generator_prompt_selections("
                "singleton_id, position, kind, mode, component_id, "
                "revision_id, candidate_id"
                ") VALUES (1, 0, 'character', ?, ?, ?, ?)",
                (selection[4], identity[0], identity[1], identity[2]),
            )
            for position, kind in enumerate(CATALOG_KINDS[1:], start=1):
                output.execute(
                    "INSERT INTO playground_generator_prompt_selections("
                    "singleton_id, position, kind, mode"
                    ") VALUES (1, ?, ?, 'random')",
                    (position, kind),
                )
        preferences = target.execute(
            "SELECT * FROM workspace_preferences WHERE singleton_id = 1"
        ).fetchone()
        if preferences is not None:
            output.execute("DELETE FROM workspace_preferences")
            placeholders = ", ".join("?" for _ in preferences)
            output.execute(
                "INSERT INTO workspace_preferences VALUES ("
                + placeholders
                + ")",
                tuple(preferences),
            )
        for table in (
            "workspace_content_levels",
            "workspace_curation_set_order",
        ):
            output.execute(f"DELETE FROM {table}")
            rows = target.execute(f"SELECT * FROM {table}").fetchall()
            for row in rows:
                placeholders = ", ".join("?" for _ in row)
                output.execute(
                    f"INSERT INTO {table} VALUES ({placeholders})",
                    tuple(row),
                )

    @staticmethod
    def _replace_evidence_compositions(
        output: sqlite3.Connection,
        mapping: dict[str, Any],
        report: dict[str, Any],
    ) -> None:
        for assignment in mapping["evidence_image_assignments"]:
            image_uid = str(assignment["image_uid"])
            revision_uids = [
                *assignment["character_revision_uids"],
                *assignment["target_revision_uids"],
            ]
            replace_image_composition(
                output,
                image_uid=image_uid,
                revision_uids=revision_uids,
                identity_seed=str(report["audit_sha256"]),
            )
        output.execute(
            "DELETE FROM image_catalog_compositions WHERE NOT EXISTS ("
            "SELECT 1 FROM current_image_catalog_compositions AS current "
            "WHERE current.composition_id = image_catalog_compositions.id)"
        )

    @staticmethod
    def _bind_generation_policies(output: sqlite3.Connection) -> None:
        output.execute("DELETE FROM generation_global_prompt_policies")
        output.execute(
            "INSERT INTO generation_global_prompt_policies("
            "generation_id, policy_id, position"
            ") SELECT generation.id, policy.id, 0 FROM generations AS generation "
            "JOIN global_prompt_policies AS policy "
            "ON policy.policy_type = 'quality' AND policy.active = 1"
        )
        output.execute(
            "INSERT INTO generation_global_prompt_policies("
            "generation_id, policy_id, position"
            ") SELECT generation.id, policy.id, 1 FROM generations AS generation "
            "JOIN global_prompt_policies AS policy "
            "ON policy.policy_type = 'content_profile' "
            "AND policy.content_level = generation.inferred_content_level "
            "AND policy.active = 1"
        )

    @staticmethod
    def _clear_active_review_state(output: sqlite3.Connection) -> None:
        output.execute("DELETE FROM arena_matches")
        output.execute("DELETE FROM review_events")
        output.execute(
            "UPDATE review_clock SET value = 0 WHERE singleton_id = 1"
        )

    @staticmethod
    def _prune_unreferenced_provenance(output: sqlite3.Connection) -> None:
        output.execute(
            "DELETE FROM prompt_components "
            "WHERE kind != 'character' "
            "AND catalog_role = 'generation_provenance' "
            "AND NOT EXISTS (SELECT 1 FROM generation_prompt_groups AS groups "
            "WHERE groups.component_id = prompt_components.id) "
            "AND NOT EXISTS (SELECT 1 FROM prompt_revisions AS revision "
            "JOIN prompt_composition_revisions AS membership "
            "ON membership.revision_id = revision.id "
            "JOIN generations AS generation "
            "ON generation.prompt_composition_id = membership.composition_id "
            "WHERE revision.component_id = prompt_components.id)"
        )

    @staticmethod
    def _validate_result(
        database_path: Path,
        report: dict[str, Any],
        imported_images: int,
    ) -> dict[str, int]:
        connection = _open_read_only(database_path)
        try:
            catalog_components = int(
                connection.execute(
                    "SELECT COUNT(*) FROM prompt_components "
                    "WHERE catalog_role = 'catalog'"
                ).fetchone()[0]
            )
            expected_catalog = int(
                report["summary"]["target_catalog_components"]
            )
            evidence_images = int(
                connection.execute("SELECT COUNT(*) FROM images").fetchone()[0]
            )
            expected_images = int(report["summary"]["evidence_images"])
            if catalog_components != expected_catalog:
                raise CatalogNormalizationValidationError(
                    "Recovered catalog component count differs from target"
                )
            if _catalog_contract_sha256(connection) != str(
                report["target_catalog"]["contract_sha256"]
            ):
                raise CatalogNormalizationValidationError(
                    "Recovered selectable catalog differs from target"
                )
            if evidence_images != expected_images + imported_images:
                raise CatalogNormalizationValidationError(
                    "Recovered image count differs from reviewed mapping"
                )
            selections = int(
                connection.execute(
                    "SELECT COUNT(*) FROM playground_generator_prompt_selections "
                    "WHERE singleton_id = 1"
                ).fetchone()[0]
            )
            if selections != len(CATALOG_KINDS):
                raise CatalogNormalizationValidationError(
                    "Recovered generator state does not contain eleven groups"
                )
            card_rows = int(
                connection.execute(
                    "SELECT COUNT(*) FROM images AS image "
                    "JOIN generations AS generation "
                    "ON generation.id = image.generation_id "
                    "WHERE lower(image.png_path) LIKE '%card-battler%' "
                    "OR lower(COALESCE(generation.source, '')) LIKE '%card_battler%' "
                    "OR lower(COALESCE(generation.raw_metadata_json, '')) "
                    "LIKE '%card-evolution%'"
                ).fetchone()[0]
            )
            if card_rows:
                raise CatalogNormalizationValidationError(
                    "Recovered canonical database contains Card output"
                )
            provenance = int(
                connection.execute(
                    "SELECT COUNT(*) FROM prompt_components "
                    "WHERE catalog_role = 'generation_provenance'"
                ).fetchone()[0]
            )
            return {
                "catalog_components": catalog_components,
                "evidence_images": evidence_images,
                "provenance_components": provenance,
            }
        finally:
            connection.close()


def _unique_by(
    value: object,
    key: str,
    label: str,
) -> dict[str, dict[str, Any]]:
    if not isinstance(value, list):
        raise CatalogNormalizationValidationError(f"Invalid {label} list")
    result: dict[str, dict[str, Any]] = {}
    for item in value:
        if not isinstance(item, dict) or not str(item.get(key) or ""):
            raise CatalogNormalizationValidationError(f"Invalid {label}")
        identity = str(item[key])
        if identity in result:
            raise CatalogNormalizationValidationError(
                f"Duplicate {label}: {identity}"
            )
        result[identity] = item
    return result


def _read_object(path: Path, label: str) -> dict[str, Any]:
    try:
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise CatalogNormalizationValidationError(
            f"{label} could not be read"
        ) from error
    if not isinstance(payload, dict):
        raise CatalogNormalizationValidationError(f"{label} must be an object")
    return payload

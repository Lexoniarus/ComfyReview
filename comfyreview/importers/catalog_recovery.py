"""Two-source audit for the canonical catalog recovery workflow."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import struct
import zlib
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import quote

from comfyreview.application.prompt_compatibility import (
    PromptCompatibilityContract,
)
from comfyreview.importers.catalog_normalization import (
    CatalogNormalizationValidationError,
    logical_database_sha256,
    payload_sha256,
)
from comfyreview.providers.prompt_compatibility_files import (
    FilePromptCompatibilityContractSource,
)

_RECOVERY_AUDIT_FORMAT = 1
_RECOVERY_MAPPING_FORMAT = 1
_CANONICAL_SCHEMA_VERSION = 18
_CARD_MARKERS = ("card-battler", "card_battler", "card-evolution")


@dataclass(frozen=True, slots=True)
class CatalogRecoveryAuditResult:
    """Describe one immutable two-source recovery audit."""

    report_path: Path
    mapping_path: Path
    target_catalog_components: int
    evidence_images: int
    unregistered_images: int
    card_exclusions: int


class CatalogRecoveryAuditor:
    """Bind target catalog, canonical evidence, files, and policy read-only."""

    def __init__(
        self,
        *,
        target_database_path: Path,
        evidence_database_path: Path,
        compatibility_contract_path: Path,
        output_root: Path,
        card_runtime_database_path: Path | None = None,
    ) -> None:
        self._target_database_path = Path(target_database_path).resolve()
        self._evidence_database_path = Path(evidence_database_path).resolve()
        self._compatibility_contract_path = Path(
            compatibility_contract_path
        ).resolve()
        self._output_root = Path(output_root).resolve()
        self._card_runtime_database_path = (
            Path(card_runtime_database_path).resolve()
            if card_runtime_database_path is not None
            else None
        )

    def audit(
        self,
        report_path: Path,
        mapping_path: Path,
    ) -> CatalogRecoveryAuditResult:
        """Write a hash-bound report and private review mapping draft."""
        report_destination = Path(report_path).resolve()
        mapping_destination = Path(mapping_path).resolve()
        if mapping_destination.exists():
            raise CatalogNormalizationValidationError(
                "Catalog recovery mapping already exists"
            )
        contract = FilePromptCompatibilityContractSource(
            self._compatibility_contract_path
        ).load()
        target_hash = logical_database_sha256(self._target_database_path)
        evidence_hash = logical_database_sha256(self._evidence_database_path)
        policy_hash = _file_sha256(self._compatibility_contract_path)
        target = _open_read_only(self._target_database_path)
        evidence = _open_read_only(self._evidence_database_path)
        try:
            _validate_canonical_source(target, "target")
            _validate_canonical_source(evidence, "evidence")
            target_catalog = _catalog_inventory(target)
            target_characters = _character_inventory(target)
            evidence_characters = _character_inventory(evidence)
            character_comparison = _compare_character_histories(
                target_characters,
                evidence_characters,
            )
            evidence_images = _evidence_image_inventory(evidence)
            registered_paths = {
                _path_key(Path(item["png_path"])) for item in evidence_images
            }
            workspace = _workspace_inventory(target)
        finally:
            target.close()
            evidence.close()
        card_paths, card_hashes = self._card_runtime_evidence()
        unregistered = self._unregistered_images(
            registered_paths,
            card_paths,
            card_hashes,
            target_characters,
        )
        card_exclusions = sum(
            bool(item["excluded_as_card_output"]) for item in unregistered
        )
        report: dict[str, Any] = {
            "format_version": _RECOVERY_AUDIT_FORMAT,
            "target_database": str(self._target_database_path),
            "target_database_sha256": target_hash,
            "evidence_database": str(self._evidence_database_path),
            "evidence_database_sha256": evidence_hash,
            "compatibility_contract": str(self._compatibility_contract_path),
            "compatibility_contract_sha256": policy_hash,
            "compatibility_revision": contract.revision,
            "output_root": str(self._output_root),
            "target_catalog": target_catalog,
            "workspace": workspace,
            "characters": character_comparison,
            "evidence_images": evidence_images,
            "unregistered_images": unregistered,
            "summary": {
                "target_catalog_components": int(
                    target_catalog["component_count"]
                ),
                "target_non_character_components": int(
                    target_catalog["non_character_component_count"]
                ),
                "evidence_images": len(evidence_images),
                "unregistered_images": len(unregistered) - card_exclusions,
                "card_exclusions": card_exclusions,
            },
        }
        report["audit_sha256"] = payload_sha256(report, "audit_sha256")
        mapping = _mapping_draft(report, contract)
        _write_json_atomic(report_destination, report)
        _write_json_atomic(mapping_destination, mapping)
        return CatalogRecoveryAuditResult(
            report_path=report_destination,
            mapping_path=mapping_destination,
            target_catalog_components=int(target_catalog["component_count"]),
            evidence_images=len(evidence_images),
            unregistered_images=len(unregistered) - card_exclusions,
            card_exclusions=card_exclusions,
        )

    def _card_runtime_evidence(self) -> tuple[set[str], set[str]]:
        path = self._card_runtime_database_path
        if path is None or not path.exists():
            return set(), set()
        connection = _open_read_only(path)
        try:
            paths = {
                str(row[0]).replace("\\", "/").casefold()
                for row in connection.execute(
                    "SELECT relative_path FROM card_generation_outputs"
                )
            }
            hashes = {
                str(row[0]).casefold()
                for row in connection.execute(
                    "SELECT content_hash FROM card_generation_outputs "
                    "WHERE content_hash IS NOT NULL "
                    "UNION SELECT output_content_hash FROM card_candidates "
                    "WHERE output_content_hash IS NOT NULL"
                )
            }
            return paths, hashes
        finally:
            connection.close()

    def _unregistered_images(
        self,
        registered_paths: set[str],
        card_paths: set[str],
        card_hashes: set[str],
        characters: dict[str, dict[str, Any]],
    ) -> list[dict[str, Any]]:
        findings: list[dict[str, Any]] = []
        if not self._output_root.is_dir():
            return findings
        character_keys = {
            str(item["component_key"]).casefold(): uid
            for uid, item in characters.items()
        }
        for path in sorted(self._output_root.rglob("*.png")):
            if _path_key(path) in registered_paths:
                continue
            relative = path.relative_to(self._output_root).as_posix()
            content_hash = _file_sha256(path)
            card_reason = _card_output_reason(
                path,
                relative,
                content_hash,
                card_paths,
                card_hashes,
            )
            proposed_character_uid = _proposed_character(
                relative,
                character_keys,
            )
            proposed_revision_uid = (
                characters[proposed_character_uid]["selected_revision_uid"]
                if proposed_character_uid is not None
                else None
            )
            findings.append(
                {
                    "relative_path": relative,
                    "content_sha256": content_hash,
                    "byte_size": path.stat().st_size,
                    "proposed_character_uid": proposed_character_uid,
                    "proposed_character_revision_uid": proposed_revision_uid,
                    "has_embedded_prompt": _has_png_text(path, "prompt"),
                    "has_embedded_workflow": _has_png_text(path, "workflow"),
                    "excluded_as_card_output": card_reason is not None,
                    "card_exclusion_reason": card_reason,
                    "review_status": (
                        "excluded_card_output"
                        if card_reason is not None
                        else "review"
                    ),
                }
            )
        return findings


def _mapping_draft(
    report: dict[str, Any],
    contract: PromptCompatibilityContract,
) -> dict[str, Any]:
    mapping: dict[str, Any] = {
        "format_version": _RECOVERY_MAPPING_FORMAT,
        "audit_sha256": report["audit_sha256"],
        "target_database_sha256": report["target_database_sha256"],
        "evidence_database_sha256": report["evidence_database_sha256"],
        "compatibility_contract_sha256": report[
            "compatibility_contract_sha256"
        ],
        "compatibility_revision": contract.revision,
        "complete": False,
        "evidence_image_assignments": [
            {
                "image_uid": item["image_uid"],
                "character_revision_uids": item["character_revision_uids"],
                "target_revision_uids": [],
                "reviewed": True,
            }
            for item in report["evidence_images"]
        ],
        "unregistered_images": [
            {
                "relative_path": item["relative_path"],
                "content_sha256": item["content_sha256"],
                "action": (
                    "exclude_card_output"
                    if item["excluded_as_card_output"]
                    else "review"
                ),
                "character_revision_uid": None,
                "reviewed": bool(item["excluded_as_card_output"]),
            }
            for item in report["unregistered_images"]
        ],
    }
    mapping["mapping_sha256"] = payload_sha256(mapping, "mapping_sha256")
    return mapping


def _validate_canonical_source(
    connection: sqlite3.Connection,
    label: str,
) -> None:
    version = int(connection.execute("PRAGMA user_version").fetchone()[0])
    if version != _CANONICAL_SCHEMA_VERSION:
        raise CatalogNormalizationValidationError(
            f"Catalog recovery {label} schema must be v18"
        )
    integrity = str(connection.execute("PRAGMA integrity_check").fetchone()[0])
    if integrity != "ok":
        raise CatalogNormalizationValidationError(
            f"Catalog recovery {label} integrity check failed"
        )
    if connection.execute("PRAGMA foreign_key_check").fetchone() is not None:
        raise CatalogNormalizationValidationError(
            f"Catalog recovery {label} foreign keys are invalid"
        )
    required = {
        "prompt_components",
        "prompt_revisions",
        "prompt_revision_atom_usages",
        "prompt_atoms",
        "images",
        "generations",
        "current_image_catalog_compositions",
        "image_catalog_composition_revisions",
    }
    actual = {
        str(row[0])
        for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        )
    }
    missing = sorted(required - actual)
    if missing:
        raise CatalogNormalizationValidationError(
            f"Catalog recovery {label} table is missing: {missing[0]}"
        )


def _catalog_inventory(connection: sqlite3.Connection) -> dict[str, Any]:
    rows = connection.execute(
        "SELECT kind, catalog_role, COUNT(*) AS count "
        "FROM prompt_components GROUP BY kind, catalog_role "
        "ORDER BY catalog_role, kind"
    ).fetchall()
    catalog_by_kind = {
        str(row[0]): int(row[2]) for row in rows if str(row[1]) == "catalog"
    }
    role_counts: Counter[str] = Counter()
    for row in rows:
        role_counts[str(row[1])] += int(row[2])
    return {
        "component_count": role_counts["catalog"],
        "non_character_component_count": (
            role_counts["catalog"] - catalog_by_kind.get("character", 0)
        ),
        "catalog_by_kind": catalog_by_kind,
        "role_counts": dict(sorted(role_counts.items())),
        "contract_sha256": _catalog_contract_sha256(connection),
    }


def _catalog_contract_sha256(connection: sqlite3.Connection) -> str:
    """Hash selectable catalog facts without depending on SQLite row IDs."""
    components: list[dict[str, Any]] = []
    rows = connection.execute(
        "SELECT id, component_uid, kind, component_key, name, tags, notes, "
        "archived_at FROM prompt_components WHERE catalog_role = 'catalog' "
        "ORDER BY component_uid"
    ).fetchall()
    for row in rows:
        revisions: list[dict[str, Any]] = []
        for revision in connection.execute(
            "SELECT id, revision_uid, revision_number, positive_text, "
            "negative_text, content_hash FROM prompt_revisions "
            "WHERE component_id = ? ORDER BY revision_number",
            (int(row[0]),),
        ):
            usages = [
                {
                    "atom": str(usage[0]),
                    "scope": str(usage[1]),
                    "position": int(usage[2]),
                    "weight_milli": int(usage[3]),
                }
                for usage in connection.execute(
                    "SELECT atom.canonical_text, usage.scope, usage.position, "
                    "usage.weight_milli FROM prompt_revision_atom_usages AS usage "
                    "JOIN prompt_atoms AS atom ON atom.id = usage.atom_id "
                    "WHERE usage.revision_id = ? ORDER BY usage.scope, "
                    "usage.position",
                    (int(revision[0]),),
                )
            ]
            revisions.append(
                {
                    "revision_uid": str(revision[1]),
                    "revision_number": int(revision[2]),
                    "positive_text": str(revision[3]),
                    "negative_text": str(revision[4]),
                    "content_hash": str(revision[5]),
                    "atoms": usages,
                }
            )
        components.append(
            {
                "component_uid": str(row[1]),
                "kind": str(row[2]),
                "component_key": str(row[3]),
                "name": str(row[4]),
                "tags": json.loads(str(row[5] or "[]")),
                "notes": str(row[6] or ""),
                "archived_at": row[7],
                "revisions": revisions,
            }
        )
    return _payload_digest(components)


def _character_inventory(
    connection: sqlite3.Connection,
) -> dict[str, dict[str, Any]]:
    characters: dict[str, dict[str, Any]] = {}
    rows = connection.execute(
        "SELECT id, component_uid, component_key, name, tags, notes, "
        "catalog_role FROM prompt_components WHERE kind = 'character' "
        "ORDER BY component_uid"
    ).fetchall()
    for row in rows:
        revisions = [
            {
                "revision_uid": str(revision[0]),
                "revision_number": int(revision[1]),
                "content_hash": str(revision[2]),
            }
            for revision in connection.execute(
                "SELECT revision_uid, revision_number, content_hash "
                "FROM prompt_revisions WHERE component_id = ? "
                "ORDER BY revision_number",
                (int(row[0]),),
            )
        ]
        selected = connection.execute(
            "SELECT revision.revision_uid "
            "FROM prompt_component_promotions AS promotion "
            "JOIN prompt_revisions AS revision "
            "ON revision.id = promotion.revision_id "
            "WHERE promotion.component_id = ? "
            "ORDER BY promotion.id DESC LIMIT 1",
            (int(row[0]),),
        ).fetchone()
        characters[str(row[1])] = {
            "component_key": str(row[2]),
            "name": str(row[3]),
            "tags": json.loads(str(row[4] or "[]")),
            "notes": str(row[5] or ""),
            "catalog_role": str(row[6]),
            "revisions": revisions,
            "selected_revision_uid": (
                str(selected[0]) if selected is not None else None
            ),
        }
    return characters


def _compare_character_histories(
    target: dict[str, dict[str, Any]],
    evidence: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    mismatches = []
    for uid in sorted(set(target) | set(evidence)):
        if target.get(uid) != evidence.get(uid):
            mismatches.append(uid)
    return {
        "target_component_count": len(target),
        "evidence_component_count": len(evidence),
        "identical": not mismatches,
        "mismatched_component_uids": mismatches,
        "fingerprint_sha256": _payload_digest(target),
    }


def _evidence_image_inventory(
    connection: sqlite3.Connection,
) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    rows = connection.execute(
        "SELECT image.id, image.image_uid, image.png_path, "
        "image.content_hash, image.deleted_at, generation.generation_uid, "
        "generation.source, generation.raw_metadata_json, "
        "generation.workflow_json "
        "FROM images AS image JOIN generations AS generation "
        "ON generation.id = image.generation_id ORDER BY image.image_uid"
    ).fetchall()
    for row in rows:
        character_revisions = tuple(
            str(item[0])
            for item in connection.execute(
                "SELECT revision.revision_uid "
                "FROM current_image_catalog_compositions AS current_catalog "
                "JOIN image_catalog_composition_revisions AS membership "
                "ON membership.composition_id = current_catalog.composition_id "
                "JOIN prompt_revisions AS revision "
                "ON revision.id = membership.revision_id "
                "JOIN prompt_components AS component "
                "ON component.id = revision.component_id "
                "WHERE current_catalog.image_id = ? "
                "AND component.kind = 'character' "
                "ORDER BY membership.position",
                (int(row[0]),),
            )
        )
        if row[4] is None and not character_revisions:
            raise CatalogNormalizationValidationError(
                f"Evidence image has no Character revision: {row[1]}"
            )
        provenance = " ".join(
            str(value or "") for value in (row[2], row[6], row[7], row[8])
        ).casefold()
        items.append(
            {
                "image_uid": str(row[1]),
                "generation_uid": str(row[5]),
                "png_path": str(row[2]),
                "content_hash": str(row[3]) if row[3] is not None else None,
                "deleted": row[4] is not None,
                "file_exists": Path(str(row[2])).is_file(),
                "character_revision_uids": list(character_revisions),
                "card_provenance": any(
                    marker in provenance for marker in _CARD_MARKERS
                ),
            }
        )
    return items


def _workspace_inventory(connection: sqlite3.Connection) -> dict[str, Any]:
    preferences = connection.execute(
        "SELECT * FROM workspace_preferences WHERE singleton_id = 1"
    ).fetchone()
    levels = [
        str(row[0])
        for row in connection.execute(
            "SELECT level FROM workspace_content_levels "
            "WHERE singleton_id = 1 ORDER BY position"
        )
    ]
    payload = {
        "preferences": list(preferences) if preferences is not None else None,
        "content_levels": levels,
    }
    return {"sha256": _payload_digest(payload), "content_levels": levels}


def _card_output_reason(
    path: Path,
    relative_path: str,
    content_hash: str,
    card_paths: set[str],
    card_hashes: set[str],
) -> str | None:
    normalized = relative_path.casefold()
    if any(marker in normalized for marker in _CARD_MARKERS):
        return "reserved card path"
    if normalized in card_paths or content_hash.casefold() in card_hashes:
        return "card runtime provenance"
    metadata = _png_text(path)
    flattened = json.dumps(metadata, ensure_ascii=False).casefold()
    if any(marker in flattened for marker in _CARD_MARKERS):
        return "embedded card workflow provenance"
    return None


def _proposed_character(
    relative_path: str,
    character_keys: dict[str, str],
) -> str | None:
    normalized = relative_path.casefold()
    matches = {uid for key, uid in character_keys.items() if key in normalized}
    return next(iter(matches)) if len(matches) == 1 else None


def _png_text(path: Path) -> dict[str, str]:
    try:
        with path.open("rb") as handle:
            if handle.read(8) != b"\x89PNG\r\n\x1a\n":
                return {}
            text: dict[str, str] = {}
            while True:
                header = handle.read(8)
                if len(header) != 8:
                    break
                length, chunk_type = struct.unpack(">I4s", header)
                if length > 16 * 1024 * 1024:
                    return {}
                if chunk_type in {b"tEXt", b"zTXt", b"iTXt"}:
                    chunk = handle.read(length)
                    _read_png_text_chunk(text, chunk_type, chunk)
                else:
                    handle.seek(length, 1)
                if len(handle.read(4)) != 4 or chunk_type == b"IEND":
                    break
            return text
    except (OSError, ValueError, struct.error, zlib.error):
        return {}


def _read_png_text_chunk(
    target: dict[str, str],
    chunk_type: bytes,
    chunk: bytes,
) -> None:
    key_bytes, separator, remainder = chunk.partition(b"\0")
    if not separator:
        return
    key = key_bytes.decode("latin-1")
    if chunk_type == b"tEXt":
        target[key] = _decode_png_text(remainder)
        return
    if chunk_type == b"zTXt":
        if len(remainder) < 2 or remainder[0] != 0:
            return
        target[key] = _decode_png_text(zlib.decompress(remainder[1:]))
        return
    if len(remainder) < 2:
        return
    compression_flag = remainder[0]
    compression_method = remainder[1]
    language, separator, translated_and_text = remainder[2:].partition(b"\0")
    del language
    if not separator:
        return
    _translated, separator, text = translated_and_text.partition(b"\0")
    if not separator:
        return
    if compression_flag == 1:
        if compression_method != 0:
            return
        text = zlib.decompress(text)
    elif compression_flag != 0:
        return
    target[key] = text.decode("utf-8")


def _decode_png_text(value: bytes) -> str:
    try:
        return value.decode("utf-8")
    except UnicodeDecodeError:
        return value.decode("latin-1")


def _has_png_text(path: Path, key: str) -> bool:
    return bool(_png_text(path).get(key))


def _payload_digest(payload: object) -> str:
    encoded = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _path_key(path: Path) -> str:
    return str(path.resolve()).casefold()


def _open_read_only(path: Path) -> sqlite3.Connection:
    uri = f"file:{quote(str(path.resolve()), safe='/:')}?mode=ro"
    connection = sqlite3.connect(uri, uri=True, timeout=5)
    connection.execute("PRAGMA query_only = ON")
    return connection


def _write_json_atomic(path: Path, payload: dict[str, Any]) -> None:
    destination = Path(path).resolve()
    if destination.exists():
        raise CatalogNormalizationValidationError(
            f"Catalog recovery output already exists: {destination}"
        )
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(f".{destination.name}.tmp")
    temporary.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True)
        + "\n",
        encoding="utf-8",
    )
    temporary.replace(destination)

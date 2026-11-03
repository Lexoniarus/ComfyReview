"""Shared SQL helpers for explicit canonical catalog recovery."""

from __future__ import annotations

import hashlib
import sqlite3

from comfyreview.importers.catalog_normalization import (
    CatalogNormalizationValidationError,
)

CATALOG_KINDS = (
    "character",
    "scene",
    "atmosphere",
    "lighting",
    "outfit",
    "accessory",
    "pose",
    "expression",
    "framing",
    "camera_angle",
    "optical_effect",
)


def replace_image_composition(
    connection: sqlite3.Connection,
    *,
    image_uid: str,
    revision_uids: list[str],
    identity_seed: str,
) -> None:
    """Install one reviewed current composition for an existing image."""
    image = connection.execute(
        "SELECT id FROM images WHERE image_uid = ? AND deleted_at IS NULL",
        (image_uid,),
    ).fetchone()
    if image is None:
        raise CatalogNormalizationValidationError(
            f"Recovery image is unavailable: {image_uid}"
        )
    revisions = []
    for uid in revision_uids:
        row = connection.execute(
            "SELECT revision.id, component.kind "
            "FROM prompt_revisions AS revision "
            "JOIN prompt_components AS component "
            "ON component.id = revision.component_id "
            "WHERE revision.revision_uid = ? "
            "AND component.catalog_role = 'catalog'",
            (str(uid),),
        ).fetchone()
        if row is None:
            raise CatalogNormalizationValidationError(
                f"Recovery revision is not selectable: {uid}"
            )
        revisions.append((int(row[0]), str(row[1])))
    kinds = [kind for _revision, kind in revisions]
    if kinds.count("character") != 1 or len(kinds) != len(set(kinds)):
        raise CatalogNormalizationValidationError(
            f"Recovery composition is invalid: {image_uid}"
        )
    order = {kind: position for position, kind in enumerate(CATALOG_KINDS)}
    revisions.sort(key=lambda item: order[item[1]])
    version = int(
        connection.execute(
            "SELECT COALESCE(MAX(version), 0) + 1 "
            "FROM image_catalog_compositions WHERE image_id = ?",
            (int(image[0]),),
        ).fetchone()[0]
    )
    composition_uid = (
        "catalog-recovery-"
        + hashlib.sha256(f"{identity_seed}\0{image_uid}".encode()).hexdigest()
    )
    composition_id = connection.execute(
        "INSERT INTO image_catalog_compositions("
        "composition_uid, image_id, version, source"
        ") VALUES (?, ?, ?, 'editorial') RETURNING id",
        (composition_uid, int(image[0]), version),
    ).fetchone()[0]
    for position, (revision_id, _kind) in enumerate(revisions):
        connection.execute(
            "INSERT INTO image_catalog_composition_revisions("
            "composition_id, revision_id, position) VALUES (?, ?, ?)",
            (composition_id, revision_id, position),
        )
    connection.execute(
        "INSERT INTO current_image_catalog_compositions(image_id, composition_id) "
        "VALUES (?, ?) ON CONFLICT(image_id) DO UPDATE SET "
        "composition_id = excluded.composition_id, selected_at = datetime('now')",
        (int(image[0]), composition_id),
    )


def ensure_atom(connection: sqlite3.Connection, text: str) -> int:
    """Resolve a canonical atom identity inside the output database."""
    connection.execute(
        "INSERT OR IGNORE INTO prompt_atoms(canonical_text) VALUES (?)",
        (text,),
    )
    row = connection.execute(
        "SELECT id FROM prompt_atoms WHERE canonical_text = ?",
        (text,),
    ).fetchone()
    if row is None:
        raise CatalogNormalizationValidationError(
            "Prompt atom could not be persisted"
        )
    return int(row[0])

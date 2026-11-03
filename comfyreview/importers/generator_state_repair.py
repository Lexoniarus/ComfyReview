"""Repair one incomplete normalized Playground generator state offline."""

from __future__ import annotations

import os
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from comfyreview.importers.catalog_normalization import (
    CatalogNormalizationValidationError,
    logical_database_sha256,
)
from comfyreview.importers.catalog_recovery_sql import CATALOG_KINDS
from comfyreview.repositories.sqlite import CanonicalSchemaManager


@dataclass(frozen=True, slots=True)
class GeneratorStateRepairResult:
    """Describe one validated output produced without changing its source."""

    output_path: Path
    source_database_sha256: str
    prompt_kinds: tuple[str, ...]


class GeneratorStateRepairer:
    """Complete a Character-only generator state in a new database copy."""

    def __init__(self, database_path: Path) -> None:
        self._database_path = Path(database_path).resolve()

    def repair(self, output_path: Path) -> GeneratorStateRepairResult:
        """Copy, narrowly repair, and validate the canonical database."""
        destination = Path(output_path).resolve()
        self._validate_paths(destination)
        source_hash = logical_database_sha256(self._database_path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_name(f".{destination.name}.tmp")
        temporary.unlink(missing_ok=True)
        try:
            self._copy_source(temporary)
            self._complete_generator_state(temporary)
            CanonicalSchemaManager(temporary).validate()
            if logical_database_sha256(self._database_path) != source_hash:
                raise CatalogNormalizationValidationError(
                    "Generator-state repair source changed during repair"
                )
            os.replace(temporary, destination)
        except Exception:
            temporary.unlink(missing_ok=True)
            raise
        return GeneratorStateRepairResult(
            output_path=destination,
            source_database_sha256=source_hash,
            prompt_kinds=CATALOG_KINDS,
        )

    def _validate_paths(self, destination: Path) -> None:
        if not self._database_path.is_file():
            raise CatalogNormalizationValidationError(
                f"Canonical database does not exist: {self._database_path}"
            )
        if destination == self._database_path:
            raise CatalogNormalizationValidationError(
                "Generator-state repair output must differ from the source"
            )
        if destination.exists():
            raise CatalogNormalizationValidationError(
                "Generator-state repair output already exists"
            )

    def _copy_source(self, destination: Path) -> None:
        source = sqlite3.connect(
            f"{self._database_path.as_uri()}?mode=ro", uri=True, timeout=5
        )
        target = sqlite3.connect(destination)
        try:
            source.execute("PRAGMA query_only = ON")
            source.backup(target)
        finally:
            target.close()
            source.close()

    @staticmethod
    def _complete_generator_state(database_path: Path) -> None:
        connection = sqlite3.connect(database_path)
        try:
            state = connection.execute(
                "SELECT 1 FROM playground_generator_state "
                "WHERE singleton_id = 1"
            ).fetchone()
            if state is None:
                raise CatalogNormalizationValidationError(
                    "Generator-state repair requires existing render settings"
                )
            rows = connection.execute(
                "SELECT position, kind, mode, component_id, revision_id, "
                "candidate_id FROM playground_generator_prompt_selections "
                "WHERE singleton_id = 1 ORDER BY position"
            ).fetchall()
            if len(rows) != 1 or tuple(rows[0][:3]) != (
                0,
                "character",
                "fixed",
            ):
                raise CatalogNormalizationValidationError(
                    "Generator-state repair requires one fixed Character"
                )
            if rows[0][3] is None or rows[0][4] is None:
                raise CatalogNormalizationValidationError(
                    "Generator-state repair Character reference is incomplete"
                )
            connection.executemany(
                "INSERT INTO playground_generator_prompt_selections("
                "singleton_id, position, kind, mode, component_id, "
                "revision_id, candidate_id) "
                "VALUES (1, ?, ?, 'random', NULL, NULL, NULL)",
                tuple(enumerate(CATALOG_KINDS[1:], start=1)),
            )
            connection.commit()
        finally:
            connection.close()


__all__ = ["GeneratorStateRepairResult", "GeneratorStateRepairer"]

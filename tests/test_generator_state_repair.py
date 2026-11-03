"""Behavior tests for the narrow offline generator-state repair."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from comfyreview.__main__ import main
from comfyreview.importers import (
    CatalogNormalizationValidationError,
    GeneratorStateRepairer,
)
from comfyreview.importers.catalog_normalization import (
    logical_database_sha256,
)
from comfyreview.importers.catalog_recovery_sql import CATALOG_KINDS
from comfyreview.repositories.sqlite import CanonicalSchemaManager


def _character_only_database(path: Path) -> None:
    CanonicalSchemaManager(path).prepare_startup()
    with sqlite3.connect(path) as connection:
        component_id = connection.execute(
            "INSERT INTO prompt_components("
            "component_uid, kind, component_key, name, tags, catalog_role"
            ") VALUES ('character-a', 'character', 'character-a', "
            "'Character A', '[]', 'catalog') RETURNING id"
        ).fetchone()[0]
        revision_id = connection.execute(
            "INSERT INTO prompt_revisions("
            "revision_uid, component_id, revision_number, positive_text, "
            "negative_text, content_hash) "
            "VALUES ('revision-a', ?, 1, 'character a', '', 'hash-a') "
            "RETURNING id",
            (component_id,),
        ).fetchone()[0]
        atom_id = connection.execute(
            "INSERT INTO prompt_atoms(canonical_text) "
            "VALUES ('character a') RETURNING id"
        ).fetchone()[0]
        connection.execute(
            "INSERT INTO prompt_revision_atom_usages("
            "revision_id, atom_id, scope, position, weight_milli) "
            "VALUES (?, ?, 'pos', 0, 1000)",
            (revision_id, atom_id),
        )
        connection.execute(
            "INSERT INTO playground_generator_state("
            "singleton_id, checkpoint, sampler, scheduler, seed_mode, seed, "
            "steps_min, steps_max, cfg_min_milli, cfg_max_milli, "
            "cfg_step_milli, denoise_milli, batch_runs, aspect_format, "
            "resolution_class) VALUES (1, 'model', 'euler', 'normal', "
            "'random', 1, 20, 20, 6000, 6000, 100, 1000, 1, '1:1', '1080')"
        )
        connection.execute(
            "INSERT INTO playground_generator_prompt_selections("
            "singleton_id, position, kind, mode, component_id, revision_id, "
            "candidate_id) VALUES (1, 0, 'character', 'fixed', ?, ?, NULL)",
            (component_id, revision_id),
        )


def test_generator_state_repair_preserves_source_and_completes_output(
    tmp_path: Path,
) -> None:
    source = tmp_path / "source.sqlite3"
    output = tmp_path / "output.sqlite3"
    _character_only_database(source)
    source_bytes = source.read_bytes()
    source_hash = logical_database_sha256(source)

    result = GeneratorStateRepairer(source).repair(output)

    assert result.output_path == output.resolve()
    assert result.source_database_sha256 == source_hash
    assert result.prompt_kinds == CATALOG_KINDS
    assert source.read_bytes() == source_bytes
    CanonicalSchemaManager(output).validate()
    with sqlite3.connect(output) as connection:
        assert connection.execute(
            "SELECT kind, mode FROM playground_generator_prompt_selections "
            "ORDER BY position"
        ).fetchall() == [
            ("character", "fixed"),
            *((kind, "random") for kind in CATALOG_KINDS[1:]),
        ]


def test_generator_state_repair_rejects_unsafe_inputs(tmp_path: Path) -> None:
    source = tmp_path / "source.sqlite3"
    _character_only_database(source)
    existing = tmp_path / "existing.sqlite3"
    existing.touch()

    with pytest.raises(
        CatalogNormalizationValidationError, match="must differ"
    ):
        GeneratorStateRepairer(source).repair(source)
    with pytest.raises(
        CatalogNormalizationValidationError, match="already exists"
    ):
        GeneratorStateRepairer(source).repair(existing)
    with sqlite3.connect(source) as connection:
        connection.execute(
            "DELETE FROM playground_generator_prompt_selections "
            "WHERE singleton_id = 1"
        )
    with pytest.raises(
        CatalogNormalizationValidationError, match="one fixed Character"
    ):
        GeneratorStateRepairer(source).repair(tmp_path / "invalid.sqlite3")


def test_generator_state_repair_is_available_through_cli(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    source = tmp_path / "source.sqlite3"
    output = tmp_path / "output.sqlite3"
    _character_only_database(source)

    result = main(
        [
            "catalog-normalization",
            "repair-generator-state",
            "--database",
            str(source),
            "--output",
            str(output),
        ]
    )

    assert result == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["output_path"] == str(output.resolve())
    assert payload["prompt_kinds"] == list(CATALOG_KINDS)

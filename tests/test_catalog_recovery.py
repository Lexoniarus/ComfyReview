"""Behavior tests for two-source canonical catalog recovery audits."""

from __future__ import annotations

import json
import os
import socket
import sqlite3
import struct
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zlib
from pathlib import Path

from comfyreview.__main__ import main
from comfyreview.importers import (
    CatalogRecoveryAuditor,
    CatalogRecoveryRebuilder,
)
from comfyreview.importers.catalog_normalization import (
    logical_database_sha256,
    payload_sha256,
)
from comfyreview.repositories.sqlite import CanonicalSchemaManager


def _insert_component(
    connection: sqlite3.Connection,
    *,
    uid: str,
    kind: str,
) -> int:
    component_id = connection.execute(
        "INSERT INTO prompt_components("
        "component_uid, kind, component_key, name, tags, catalog_role"
        ") VALUES (?, ?, ?, ?, '[]', 'catalog') RETURNING id",
        (uid, kind, uid, uid.title()),
    ).fetchone()[0]
    revision_id = connection.execute(
        "INSERT INTO prompt_revisions("
        "revision_uid, component_id, revision_number, positive_text, "
        "negative_text, content_hash"
        ") VALUES (?, ?, 1, ?, '', ?) RETURNING id",
        (f"revision-{uid}", component_id, uid, f"hash-{uid}"),
    ).fetchone()[0]
    connection.execute(
        "INSERT OR IGNORE INTO prompt_atoms(canonical_text) VALUES (?)",
        (uid,),
    )
    atom_id = connection.execute(
        "SELECT id FROM prompt_atoms WHERE canonical_text = ?",
        (uid,),
    ).fetchone()[0]
    connection.execute(
        "INSERT INTO prompt_revision_atom_usages("
        "revision_id, atom_id, scope, position, weight_milli) "
        "VALUES (?, ?, 'pos', 0, 1000)",
        (revision_id, atom_id),
    )
    return int(revision_id)


def _seed_sources(
    target: Path,
    evidence: Path,
    registered_image: Path,
) -> None:
    CanonicalSchemaManager(target).prepare_startup()
    CanonicalSchemaManager(evidence).prepare_startup()
    with sqlite3.connect(target) as connection:
        character_revision_id = _insert_component(
            connection,
            uid="hina_character",
            kind="character",
        )
        _insert_component(connection, uid="new-scene", kind="scene")
        character_id = connection.execute(
            "SELECT component_id FROM prompt_revisions WHERE id = ?",
            (character_revision_id,),
        ).fetchone()[0]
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
            "singleton_id, position, kind, mode, component_id, revision_id) "
            "VALUES (1, 0, 'character', 'fixed', ?, ?)",
            (character_id, character_revision_id),
        )
    with sqlite3.connect(evidence) as connection:
        character_revision_id = _insert_component(
            connection,
            uid="hina_character",
            kind="character",
        )
        positive_id = connection.execute(
            "INSERT INTO prompts(scope, prompt_hash, text) "
            "VALUES ('pos', 'pos-hash', 'hina') RETURNING id"
        ).fetchone()[0]
        negative_id = connection.execute(
            "INSERT INTO prompts(scope, prompt_hash, text) "
            "VALUES ('neg', 'neg-hash', 'blur') RETURNING id"
        ).fetchone()[0]
        generation_id = connection.execute(
            "INSERT INTO generations("
            "generation_uid, model_branch, checkpoint, combo_key, steps, "
            "cfg, sampler, scheduler, denoise, loras_json, "
            "positive_prompt_id, negative_prompt_id"
            ") VALUES ('generation-1', 'sdxl', 'model', 'combo', 20, 6, "
            "'euler', 'normal', 1, '[]', ?, ?) RETURNING id",
            (positive_id, negative_id),
        ).fetchone()[0]
        image_id = connection.execute(
            "INSERT INTO images("
            "image_uid, generation_id, output_node_id, output_index, "
            "png_path, json_path"
            ") VALUES ('image-1', ?, 'save', 0, ?, '') RETURNING id",
            (generation_id, str(registered_image)),
        ).fetchone()[0]
        composition_id = connection.execute(
            "INSERT INTO image_catalog_compositions("
            "composition_uid, image_id, version, source"
            ") VALUES ('composition-1', ?, 1, 'generation') RETURNING id",
            (image_id,),
        ).fetchone()[0]
        connection.execute(
            "INSERT INTO image_catalog_composition_revisions("
            "composition_id, revision_id, position) VALUES (?, ?, 0)",
            (composition_id, character_revision_id),
        )
        connection.execute(
            "INSERT INTO current_image_catalog_compositions("
            "image_id, composition_id) VALUES (?, ?)",
            (image_id, composition_id),
        )


def _png(
    path: Path,
    *,
    card: bool = False,
    graph: dict[str, object] | None = None,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    raw_scanline = b"\x00\xff\xff\xff"
    workflow = '{"blueprint":"card-evolution/v1"}' if card else "{}"
    prompt = json.dumps(graph or {}, separators=(",", ":"))
    payload = b"".join(
        (
            b"\x89PNG\r\n\x1a\n",
            _png_chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)),
            _png_chunk(b"tEXt", b"prompt\0" + prompt.encode("utf-8")),
            _png_chunk(b"tEXt", b"workflow\0" + workflow.encode("utf-8")),
            _png_chunk(b"IDAT", zlib.compress(raw_scanline)),
            _png_chunk(b"IEND", b""),
        )
    )
    path.write_bytes(payload)


def _png_chunk(chunk_type: bytes, payload: bytes) -> bytes:
    return (
        struct.pack(">I", len(payload))
        + chunk_type
        + payload
        + struct.pack(">I", zlib.crc32(chunk_type + payload) & 0xFFFFFFFF)
    )


def _compatibility_path() -> Path:
    return (
        Path(__file__).resolve().parents[1]
        / "data"
        / "policies"
        / "playground-compatibility"
        / "v1.json"
    )


def _complete_mapping(path: Path) -> None:
    mapping = json.loads(path.read_text(encoding="utf-8"))
    mapping["complete"] = True
    for decision in mapping["unregistered_images"]:
        if decision["action"] == "review":
            decision["action"] = "exclude_unresolved"
            decision["reviewed"] = True
    mapping["mapping_sha256"] = payload_sha256(mapping, "mapping_sha256")
    path.write_text(
        json.dumps(mapping, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def _generation_graph() -> dict[str, object]:
    return {
        "1": {
            "class_type": "CheckpointLoaderSimple",
            "inputs": {"ckpt_name": "model.safetensors"},
        },
        "2": {
            "class_type": "PrimitiveString",
            "inputs": {"value": "hina, city"},
        },
        "3": {
            "class_type": "CLIPTextEncode",
            "inputs": {"text": ["2", 0]},
        },
        "4": {
            "class_type": "PrimitiveStringMultiline",
            "inputs": {"value": "blur"},
        },
        "5": {
            "class_type": "CLIPTextEncode",
            "inputs": {"text": ["4", 0]},
        },
        "6": {
            "class_type": "EmptySD3LatentImage",
            "inputs": {"width": 1024, "height": 1024},
        },
        "7": {
            "class_type": "KSampler",
            "inputs": {
                "positive": ["3", 0],
                "negative": ["5", 0],
                "seed": 7,
                "steps": 20,
                "cfg": 6.0,
                "sampler_name": "euler",
                "scheduler": "normal",
                "denoise": 1.0,
            },
        },
        "8": {
            "class_type": "ImageScale",
            "inputs": {"width": 1080, "height": 1080},
        },
        "9": {"class_type": "SaveImage", "inputs": {}},
    }


def test_catalog_recovery_audit_binds_sources_and_excludes_card_outputs(
    tmp_path: Path,
) -> None:
    target = tmp_path / "target.sqlite3"
    evidence = tmp_path / "evidence.sqlite3"
    output_root = tmp_path / "output"
    registered = output_root / "Hina" / "registered.png"
    _png(registered)
    _seed_sources(target, evidence, registered)
    draft = output_root / "playground" / "hina_character" / "draft.png"
    generic = output_root / "generic.png"
    card = output_root / "elsewhere" / "card.png"
    _png(draft)
    _png(generic)
    _png(card, card=True)
    target_before = target.read_bytes()
    evidence_before = evidence.read_bytes()
    report_path = tmp_path / "report.json"
    mapping_path = tmp_path / "mapping.json"

    result = CatalogRecoveryAuditor(
        target_database_path=target,
        evidence_database_path=evidence,
        compatibility_contract_path=_compatibility_path(),
        output_root=output_root,
    ).audit(report_path, mapping_path)

    report = json.loads(report_path.read_text(encoding="utf-8"))
    mapping = json.loads(mapping_path.read_text(encoding="utf-8"))
    assert result.target_catalog_components == 2
    assert result.evidence_images == 1
    assert result.unregistered_images == 2
    assert result.card_exclusions == 1
    assert report["characters"]["identical"] is True
    assert report["compatibility_revision"] == ("playground-compatibility-v1")
    findings = {
        item["relative_path"]: item for item in report["unregistered_images"]
    }
    assert (
        findings["playground/hina_character/draft.png"][
            "proposed_character_uid"
        ]
        == "hina_character"
    )
    assert findings["generic.png"]["proposed_character_uid"] is None
    assert findings["elsewhere/card.png"]["excluded_as_card_output"] is True
    assert mapping["audit_sha256"] == report["audit_sha256"]
    assert mapping["mapping_sha256"] == payload_sha256(
        mapping, "mapping_sha256"
    )
    assert mapping["complete"] is False
    assert target.read_bytes() == target_before
    assert evidence.read_bytes() == evidence_before


def test_catalog_recovery_audit_is_available_through_existing_cli(
    tmp_path: Path,
    capsys,
) -> None:
    target = tmp_path / "target.sqlite3"
    evidence = tmp_path / "evidence.sqlite3"
    output_root = tmp_path / "output"
    registered = output_root / "registered.png"
    _png(registered)
    _seed_sources(target, evidence, registered)
    report = tmp_path / "report.json"
    mapping = tmp_path / "mapping.json"

    result = main(
        [
            "catalog-normalization",
            "recovery-audit",
            "--target",
            str(target),
            "--evidence",
            str(evidence),
            "--compatibility",
            str(_compatibility_path()),
            "--output-root",
            str(output_root),
            "--card-runtime",
            str(tmp_path / "missing-card-runtime.sqlite3"),
            "--report",
            str(report),
            "--mapping",
            str(mapping),
        ]
    )

    assert result == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["target_catalog_components"] == 2
    assert payload["evidence_images"] == 1


def test_catalog_recovery_rebuild_combines_reviewed_sources_without_mutation(
    tmp_path: Path,
) -> None:
    target = tmp_path / "target.sqlite3"
    evidence = tmp_path / "evidence.sqlite3"
    output_root = tmp_path / "output"
    registered = output_root / "registered.png"
    _png(registered)
    _seed_sources(target, evidence, registered)
    _png(output_root / "unresolved.png")
    report = tmp_path / "report.json"
    mapping = tmp_path / "mapping.json"
    CatalogRecoveryAuditor(
        target_database_path=target,
        evidence_database_path=evidence,
        compatibility_contract_path=_compatibility_path(),
        output_root=output_root,
    ).audit(report, mapping)
    _complete_mapping(mapping)
    target_before = target.read_bytes()
    evidence_before = evidence.read_bytes()
    output = tmp_path / "recovered.sqlite3"

    result = CatalogRecoveryRebuilder(
        target_database_path=target,
        evidence_database_path=evidence,
        compatibility_contract_path=_compatibility_path(),
        output_root=output_root,
    ).rebuild(report, mapping, output)

    assert result.catalog_components == 2
    assert result.evidence_images == 1
    assert result.imported_images == 0
    assert target.read_bytes() == target_before
    assert evidence.read_bytes() == evidence_before
    CanonicalSchemaManager(output).validate()
    with sqlite3.connect(output) as connection:
        assert connection.execute(
            "SELECT component_uid FROM prompt_components "
            "WHERE kind != 'character' AND catalog_role = 'catalog'"
        ).fetchall() == [("new-scene",)]
        assert connection.execute(
            "SELECT kind, mode FROM playground_generator_prompt_selections "
            "ORDER BY position"
        ).fetchall() == [
            ("character", "fixed"),
            ("scene", "random"),
            ("atmosphere", "random"),
            ("lighting", "random"),
            ("outfit", "random"),
            ("accessory", "random"),
            ("pose", "random"),
            ("expression", "random"),
            ("framing", "random"),
            ("camera_angle", "random"),
            ("optical_effect", "random"),
        ]
        assert (
            connection.execute(
                "SELECT COUNT(*) FROM review_events"
            ).fetchone()[0]
            == 0
        )


def test_catalog_recovery_rebuild_rejects_unreviewed_mapping(
    tmp_path: Path,
) -> None:
    target = tmp_path / "target.sqlite3"
    evidence = tmp_path / "evidence.sqlite3"
    output_root = tmp_path / "output"
    registered = output_root / "registered.png"
    _png(registered)
    _seed_sources(target, evidence, registered)
    report = tmp_path / "report.json"
    mapping = tmp_path / "mapping.json"
    CatalogRecoveryAuditor(
        target_database_path=target,
        evidence_database_path=evidence,
        compatibility_contract_path=_compatibility_path(),
        output_root=output_root,
    ).audit(report, mapping)
    output = tmp_path / "recovered.sqlite3"

    try:
        CatalogRecoveryRebuilder(
            target_database_path=target,
            evidence_database_path=evidence,
            compatibility_contract_path=_compatibility_path(),
            output_root=output_root,
        ).rebuild(report, mapping, output)
    except ValueError as error:
        assert "not marked complete" in str(error)
    else:
        raise AssertionError("Incomplete recovery mapping was accepted")

    assert not output.exists()


def test_catalog_recovery_rebuild_is_available_through_existing_cli(
    tmp_path: Path,
    capsys,
) -> None:
    target = tmp_path / "target.sqlite3"
    evidence = tmp_path / "evidence.sqlite3"
    output_root = tmp_path / "output"
    registered = output_root / "registered.png"
    _png(registered)
    _seed_sources(target, evidence, registered)
    report = tmp_path / "report.json"
    mapping = tmp_path / "mapping.json"
    CatalogRecoveryAuditor(
        target_database_path=target,
        evidence_database_path=evidence,
        compatibility_contract_path=_compatibility_path(),
        output_root=output_root,
    ).audit(report, mapping)
    _complete_mapping(mapping)
    output = tmp_path / "recovered.sqlite3"

    result = main(
        [
            "catalog-normalization",
            "recovery-rebuild",
            "--target",
            str(target),
            "--evidence",
            str(evidence),
            "--compatibility",
            str(_compatibility_path()),
            "--output-root",
            str(output_root),
            "--audit",
            str(report),
            "--mapping",
            str(mapping),
            "--output",
            str(output),
        ]
    )

    assert result == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["catalog_components"] == 2
    assert payload["evidence_images"] == 1
    assert payload["output_path"] == str(output.resolve())


def test_catalog_recovery_rebuild_imports_only_reviewed_character_drafts(
    tmp_path: Path,
) -> None:
    target = tmp_path / "target.sqlite3"
    evidence = tmp_path / "evidence.sqlite3"
    output_root = tmp_path / "output"
    registered = output_root / "registered.png"
    _png(registered)
    _seed_sources(target, evidence, registered)
    draft = output_root / "playground" / "hina_character" / "draft.png"
    _png(draft, graph=_generation_graph())
    report = tmp_path / "report.json"
    mapping = tmp_path / "mapping.json"
    CatalogRecoveryAuditor(
        target_database_path=target,
        evidence_database_path=evidence,
        compatibility_contract_path=_compatibility_path(),
        output_root=output_root,
    ).audit(report, mapping)
    payload = json.loads(mapping.read_text(encoding="utf-8"))
    payload["complete"] = True
    decision = payload["unregistered_images"][0]
    decision["action"] = "import_character_draft"
    decision["character_revision_uid"] = "revision-hina_character"
    decision["reviewed"] = True
    payload["mapping_sha256"] = payload_sha256(payload, "mapping_sha256")
    mapping.write_text(json.dumps(payload), encoding="utf-8")
    output = tmp_path / "recovered.sqlite3"

    result = CatalogRecoveryRebuilder(
        target_database_path=target,
        evidence_database_path=evidence,
        compatibility_contract_path=_compatibility_path(),
        output_root=output_root,
    ).rebuild(report, mapping, output)

    assert result.imported_images == 1
    assert result.evidence_images == 2
    with sqlite3.connect(output) as connection:
        assert connection.execute(
            "SELECT source, status FROM generations "
            "WHERE source = 'catalog_recovery_embedded_png'"
        ).fetchall() == [("catalog_recovery_embedded_png", "completed")]
        assert connection.execute(
            "SELECT component.kind FROM images AS image "
            "JOIN current_image_catalog_compositions AS current "
            "ON current.image_id = image.id "
            "JOIN image_catalog_composition_revisions AS membership "
            "ON membership.composition_id = current.composition_id "
            "JOIN prompt_revisions AS revision "
            "ON revision.id = membership.revision_id "
            "JOIN prompt_components AS component "
            "ON component.id = revision.component_id "
            "WHERE image.png_path = ?",
            (str(draft.resolve()),),
        ).fetchall() == [("character",)]


def test_main_starts_with_recovered_database_without_touching_sources(
    tmp_path: Path,
) -> None:
    target = tmp_path / "target.sqlite3"
    evidence = tmp_path / "evidence.sqlite3"
    output_root = tmp_path / "output"
    registered = output_root / "registered.png"
    _png(registered)
    _seed_sources(target, evidence, registered)
    report = tmp_path / "report.json"
    mapping = tmp_path / "mapping.json"
    CatalogRecoveryAuditor(
        target_database_path=target,
        evidence_database_path=evidence,
        compatibility_contract_path=_compatibility_path(),
        output_root=output_root,
    ).audit(report, mapping)
    _complete_mapping(mapping)
    recovered = tmp_path / "recovered.sqlite3"
    CatalogRecoveryRebuilder(
        target_database_path=target,
        evidence_database_path=evidence,
        compatibility_contract_path=_compatibility_path(),
        output_root=output_root,
    ).rebuild(report, mapping, recovered)
    source_hashes = (
        logical_database_sha256(target),
        logical_database_sha256(evidence),
    )
    port = _available_port()
    environment = os.environ.copy()
    environment.update(
        {
            "COMFYREVIEW_DATABASE": str(recovered),
            "COMFYREVIEW_OUTPUT_ROOT": str(output_root),
            "COMFYREVIEW_PORT": str(port),
            "COMFYREVIEW_SSL_ENABLED": "false",
        }
    )
    process = subprocess.Popen(
        [sys.executable, "main.py"],
        cwd=Path(__file__).resolve().parents[1],
        env=environment,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    try:
        payload = _wait_for_json(
            f"http://127.0.0.1:{port}/api/v2/settings",
            process,
        )
        runtime = payload["runtime"]
        assert isinstance(runtime, dict)
        configuration = runtime["configuration"]
        assert isinstance(configuration, dict)
        assert configuration["schema_version"] == 18
    finally:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=10)

    assert source_hashes == (
        logical_database_sha256(target),
        logical_database_sha256(evidence),
    )
    with sqlite3.connect(recovered) as connection:
        assert (
            connection.execute(
                "SELECT COUNT(*) FROM images AS image "
                "JOIN generations AS generation "
                "ON generation.id = image.generation_id "
                "WHERE lower(image.png_path) LIKE '%card-battler%' "
                "OR lower(COALESCE(generation.source, '')) LIKE '%card_battler%'"
            ).fetchone()[0]
            == 0
        )


def _available_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def _wait_for_json(
    url: str,
    process: subprocess.Popen[str],
) -> dict[str, object]:
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        if process.poll() is not None:
            output = (
                process.stdout.read() if process.stdout is not None else ""
            )
            raise AssertionError(f"main.py stopped before startup:\n{output}")
        try:
            with urllib.request.urlopen(url, timeout=1) as response:
                assert response.status == 200
                payload = json.loads(response.read())
                assert isinstance(payload, dict)
                return payload
        except (OSError, urllib.error.URLError):
            time.sleep(0.1)
    raise AssertionError("main.py did not become ready within 15 seconds")

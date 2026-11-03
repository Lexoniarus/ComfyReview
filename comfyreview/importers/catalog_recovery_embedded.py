"""Reviewed import of unregistered ComfyUI PNG evidence."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path
from typing import Any

from comfyreview.domain import parse_prompt_atoms
from comfyreview.importers.catalog_normalization import (
    CatalogNormalizationValidationError,
)
from comfyreview.importers.catalog_recovery import (
    _CARD_MARKERS,
    _file_sha256,
    _png_text,
)
from comfyreview.importers.catalog_recovery_sql import (
    ensure_atom,
    replace_image_composition,
)


class EmbeddedPngRecoveryImporter:
    """Import only explicitly reviewed PNGs with self-contained provenance."""

    def __init__(self, output_root: Path) -> None:
        self._output_root = Path(output_root).resolve()

    def import_reviewed(
        self,
        connection: sqlite3.Connection,
        *,
        mapping: dict[str, Any],
        report: dict[str, Any],
    ) -> int:
        """Import every reviewed draft decision into the open transaction."""
        findings = {
            str(item["relative_path"]): item
            for item in report["unregistered_images"]
        }
        imported = 0
        for decision in mapping["unregistered_images"]:
            if decision["action"] != "import_character_draft":
                continue
            self._import_one(
                connection,
                finding=findings[str(decision["relative_path"])],
                character_revision_uid=str(decision["character_revision_uid"]),
                audit_sha256=str(report["audit_sha256"]),
                compatibility_revision=str(report["compatibility_revision"]),
            )
            imported += 1
        return imported

    def _import_one(
        self,
        connection: sqlite3.Connection,
        *,
        finding: dict[str, Any],
        character_revision_uid: str,
        audit_sha256: str,
        compatibility_revision: str,
    ) -> None:
        path = (self._output_root / str(finding["relative_path"])).resolve()
        try:
            path.relative_to(self._output_root)
        except ValueError as error:
            raise CatalogNormalizationValidationError(
                "Reviewed PNG escapes the configured output root"
            ) from error
        content_hash = _file_sha256(path)
        if content_hash != finding["content_sha256"]:
            raise CatalogNormalizationValidationError(
                f"Unregistered image changed: {finding['relative_path']}"
            )
        graph = _decode_graph(
            _png_text(path),
            str(finding["relative_path"]),
        )
        facts = _embedded_graph_facts(graph)
        positive_id = _ensure_prompt(connection, "pos", facts["positive"])
        negative_id = _ensure_prompt(connection, "neg", facts["negative"])
        graph_json = json.dumps(
            graph,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        graph_hash = hashlib.sha256(graph_json.encode("utf-8")).hexdigest()
        generation_uid = (
            "generation-recovery-"
            + hashlib.sha256(
                f"{content_hash}\0{graph_hash}".encode()
            ).hexdigest()
        )
        image_uid = (
            "image-recovery-"
            + hashlib.sha256(content_hash.encode()).hexdigest()
        )
        sampler = facts["sampler"]
        generation_id = int(
            connection.execute(
                "INSERT INTO generations("
                "generation_uid, model_branch, checkpoint, combo_key, seed, steps, "
                "cfg, sampler, scheduler, denoise, loras_json, positive_prompt_id, "
                "negative_prompt_id, source, raw_metadata_json, workflow_json, "
                "workflow_hash, status, completed_at, image_width, image_height, "
                "output_width, output_height, inferred_content_level"
                ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, "
                "'catalog_recovery_embedded_png', ?, ?, ?, 'completed', "
                "datetime('now'), ?, ?, ?, ?, 'standard') RETURNING id",
                (
                    generation_uid,
                    Path(str(facts["checkpoint"])).stem,
                    facts["checkpoint"],
                    f"catalog-recovery:{graph_hash}",
                    sampler["seed"],
                    sampler["steps"],
                    sampler["cfg"],
                    sampler["sampler"],
                    sampler["scheduler"],
                    sampler["denoise"],
                    json.dumps(facts["loras"], separators=(",", ":")),
                    positive_id,
                    negative_id,
                    json.dumps(
                        {
                            "catalog_recovery_audit_sha256": audit_sha256,
                            "embedded_prompt_sha256": graph_hash,
                            "selection_policy_revision": compatibility_revision,
                        },
                        separators=(",", ":"),
                    ),
                    graph_json,
                    graph_hash,
                    facts["width"],
                    facts["height"],
                    facts["output_width"],
                    facts["output_height"],
                ),
            ).fetchone()[0]
        )
        _insert_sampler(connection, generation_id, sampler)
        _insert_loras(connection, generation_id, facts["loras"])
        width, height = _png_dimensions(path)
        connection.execute(
            "INSERT INTO images("
            "image_uid, generation_id, output_node_id, output_index, png_path, "
            "json_path, output_role, content_hash"
            ") VALUES (?, ?, ?, 0, ?, NULL, 'primary', ?)",
            (
                image_uid,
                generation_id,
                facts["output_node_id"],
                str(path),
                content_hash,
            ),
        )
        connection.execute(
            "UPDATE generations SET output_width = ?, output_height = ? "
            "WHERE id = ?",
            (width, height, generation_id),
        )
        replace_image_composition(
            connection,
            image_uid=image_uid,
            revision_uids=[character_revision_uid],
            identity_seed=audit_sha256,
        )


def _decode_graph(
    metadata: dict[str, str], relative_path: str
) -> dict[str, Any]:
    try:
        graph = json.loads(metadata["prompt"])
    except (KeyError, json.JSONDecodeError) as error:
        raise CatalogNormalizationValidationError(
            f"Embedded prompt is invalid: {relative_path}"
        ) from error
    if not isinstance(graph, dict):
        raise CatalogNormalizationValidationError(
            f"Embedded prompt is not a graph: {relative_path}"
        )
    flattened = json.dumps(graph, ensure_ascii=False).casefold()
    if any(marker in flattened for marker in _CARD_MARKERS):
        raise CatalogNormalizationValidationError(
            f"Embedded Card graph cannot be imported: {relative_path}"
        )
    return graph


def _embedded_graph_facts(graph: dict[str, Any]) -> dict[str, Any]:
    samplers = [
        (str(node_id), node)
        for node_id, node in graph.items()
        if isinstance(node, dict) and node.get("class_type") == "KSampler"
    ]
    if len(samplers) != 1:
        raise CatalogNormalizationValidationError(
            "Embedded prompt must contain exactly one KSampler"
        )
    sampler_id, sampler_node = samplers[0]
    sampler_inputs = _node_inputs(sampler_node)
    checkpoints = [
        _node_inputs(node).get("ckpt_name")
        for node in graph.values()
        if isinstance(node, dict)
        and node.get("class_type") == "CheckpointLoaderSimple"
    ]
    if len(checkpoints) != 1 or not isinstance(checkpoints[0], str):
        raise CatalogNormalizationValidationError(
            "Embedded prompt checkpoint is ambiguous"
        )
    save_nodes = [
        str(node_id)
        for node_id, node in graph.items()
        if isinstance(node, dict) and node.get("class_type") == "SaveImage"
    ]
    if len(save_nodes) != 1:
        raise CatalogNormalizationValidationError(
            "Embedded prompt output is ambiguous"
        )
    latent_nodes = _nodes_by_type(
        graph,
        {"EmptyLatentImage", "EmptySD3LatentImage"},
    )
    output_nodes = _nodes_by_type(graph, {"ImageScale"})
    latent = latent_nodes[0] if len(latent_nodes) == 1 else {}
    output = output_nodes[-1] if output_nodes else {}
    return {
        "positive": _conditioning_text(graph, sampler_inputs.get("positive")),
        "negative": _conditioning_text(graph, sampler_inputs.get("negative")),
        "checkpoint": checkpoints[0],
        "sampler": {
            "node_id": sampler_id,
            "seed": int(sampler_inputs["seed"]),
            "steps": int(sampler_inputs["steps"]),
            "cfg": float(sampler_inputs["cfg"]),
            "sampler": str(sampler_inputs["sampler_name"]),
            "scheduler": str(sampler_inputs["scheduler"]),
            "denoise": float(sampler_inputs["denoise"]),
        },
        "loras": _lora_facts(graph),
        "width": int(latent.get("width") or 0) or None,
        "height": int(latent.get("height") or 0) or None,
        "output_width": int(output.get("width") or 0) or None,
        "output_height": int(output.get("height") or 0) or None,
        "output_node_id": save_nodes[0],
    }


def _nodes_by_type(
    graph: dict[str, Any],
    class_types: set[str],
) -> list[dict[str, Any]]:
    return [
        _node_inputs(node)
        for node in graph.values()
        if isinstance(node, dict) and node.get("class_type") in class_types
    ]


def _lora_facts(graph: dict[str, Any]) -> list[dict[str, Any]]:
    return sorted(
        (
            {
                "name": str(inputs.get("lora_name") or ""),
                "strength_model": float(inputs.get("strength_model") or 0),
                "strength_clip": float(inputs.get("strength_clip") or 0),
            }
            for node in graph.values()
            if isinstance(node, dict)
            and node.get("class_type") == "LoraLoader"
            and (inputs := _node_inputs(node))
        ),
        key=lambda item: str(item["name"]),
    )


def _conditioning_text(graph: dict[str, Any], link: object) -> str:
    node = _linked_node(graph, link)
    if node.get("class_type") != "CLIPTextEncode":
        raise CatalogNormalizationValidationError(
            "Embedded conditioning does not resolve to CLIPTextEncode"
        )
    return _resolve_text(graph, _node_inputs(node).get("text"), set())


def _resolve_text(
    graph: dict[str, Any],
    value: object,
    visited: set[str],
) -> str:
    if isinstance(value, str):
        return value
    node_id = _link_node_id(value)
    if node_id is None or node_id in visited:
        raise CatalogNormalizationValidationError(
            "Embedded prompt text graph is invalid"
        )
    visited.add(node_id)
    node = graph.get(node_id)
    if not isinstance(node, dict):
        raise CatalogNormalizationValidationError(
            "Embedded prompt text node is missing"
        )
    inputs = _node_inputs(node)
    class_type = str(node.get("class_type") or "")
    if class_type in {"PrimitiveString", "PrimitiveStringMultiline"}:
        return str(inputs.get("value") or "")
    if class_type == "StringConcatenate":
        return (
            _resolve_text(graph, inputs.get("string_a"), set(visited))
            + str(inputs.get("delimiter") or "")
            + _resolve_text(graph, inputs.get("string_b"), set(visited))
        )
    raise CatalogNormalizationValidationError(
        f"Unsupported embedded prompt text node: {class_type}"
    )


def _linked_node(graph: dict[str, Any], value: object) -> dict[str, Any]:
    node_id = _link_node_id(value)
    node = graph.get(node_id) if node_id is not None else None
    if not isinstance(node, dict):
        raise CatalogNormalizationValidationError(
            "Embedded prompt link is invalid"
        )
    return node


def _link_node_id(value: object) -> str | None:
    if (
        isinstance(value, list)
        and len(value) == 2
        and isinstance(value[0], (str, int))
    ):
        return str(value[0])
    return None


def _node_inputs(node: dict[str, Any]) -> dict[str, Any]:
    inputs = node.get("inputs")
    if not isinstance(inputs, dict):
        raise CatalogNormalizationValidationError(
            "Embedded prompt node inputs are invalid"
        )
    return inputs


def _ensure_prompt(
    connection: sqlite3.Connection,
    scope: str,
    text: str,
) -> int:
    prompt_hash = hashlib.sha256(f"{scope}\0{text}".encode()).hexdigest()
    connection.execute(
        "INSERT OR IGNORE INTO prompts(scope, prompt_hash, text) VALUES (?, ?, ?)",
        (scope, prompt_hash, text),
    )
    row = connection.execute(
        "SELECT id, text FROM prompts WHERE scope = ? AND prompt_hash = ?",
        (scope, prompt_hash),
    ).fetchone()
    if row is None or str(row[1]) != text:
        raise CatalogNormalizationValidationError("Prompt identity collision")
    prompt_id = int(row[0])
    existing = connection.execute(
        "SELECT 1 FROM prompt_memberships WHERE prompt_id = ? LIMIT 1",
        (prompt_id,),
    ).fetchone()
    if existing is None:
        for position, atom in enumerate(parse_prompt_atoms(text)):
            connection.execute(
                "INSERT INTO prompt_memberships("
                "prompt_id, atom_id, position, weight_milli, raw_text"
                ") VALUES (?, ?, ?, ?, ?)",
                (
                    prompt_id,
                    ensure_atom(connection, atom.text),
                    position,
                    atom.weight_milli,
                    atom.raw_text,
                ),
            )
    return prompt_id


def _insert_sampler(
    connection: sqlite3.Connection,
    generation_id: int,
    sampler: dict[str, Any],
) -> None:
    connection.execute(
        "INSERT INTO generation_sampler_stages("
        "generation_id, node_id, stage_order, role, seed, steps, cfg, "
        "sampler, scheduler, denoise, source"
        ") VALUES (?, ?, 0, 'base_sampler', ?, ?, ?, ?, ?, ?, 'workflow_graph')",
        (
            generation_id,
            sampler["node_id"],
            sampler["seed"],
            sampler["steps"],
            sampler["cfg"],
            sampler["sampler"],
            sampler["scheduler"],
            sampler["denoise"],
        ),
    )


def _insert_loras(
    connection: sqlite3.Connection,
    generation_id: int,
    loras: list[dict[str, Any]],
) -> None:
    for position, lora in enumerate(loras):
        connection.execute(
            "INSERT INTO generation_loras("
            "generation_id, position, lora_name, model_strength_milli, "
            "clip_strength_milli, content_level_snapshot"
            ") VALUES (?, ?, ?, ?, ?, 'standard')",
            (
                generation_id,
                position,
                lora["name"],
                round(float(lora["strength_model"]) * 1000),
                round(float(lora["strength_clip"]) * 1000),
            ),
        )


def _png_dimensions(path: Path) -> tuple[int, int]:
    with path.open("rb") as handle:
        if handle.read(8) != b"\x89PNG\r\n\x1a\n":
            raise CatalogNormalizationValidationError("Invalid PNG signature")
        length = int.from_bytes(handle.read(4), "big")
        if handle.read(4) != b"IHDR" or length != 13:
            raise CatalogNormalizationValidationError("Invalid PNG header")
        payload = handle.read(13)
    return int.from_bytes(payload[:4], "big"), int.from_bytes(
        payload[4:8], "big"
    )

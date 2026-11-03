"""Protect the standalone product boundary through the real composition root."""

from __future__ import annotations

import shutil
import urllib.request
from dataclasses import fields
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from comfyreview.bootstrap import build_application_container, create_app
from comfyreview.settings import Settings, load_settings


def test_standalone_runtime_needs_no_experiment_resources_or_network(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def forbid_connect(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("Standalone startup must not connect externally")

    monkeypatch.setattr(urllib.request, "urlopen", forbid_connect)
    shutil.copytree(
        Path(__file__).resolve().parents[1] / "templates",
        tmp_path / "templates",
    )
    data = tmp_path / "data"
    data.mkdir()
    retired_files = (
        data / "card_battler.sqlite3",
        data / "card_battler_runtime.sqlite3",
    )
    for path in retired_files:
        path.write_bytes(b"preserved experiment file, not a SQLite database")
    settings = load_settings(
        base_directory=tmp_path,
        environ={
            "COMFYREVIEW_CARD_BATTLER_MODEL_DATABASE": str(retired_files[0]),
            "COMFYREVIEW_CARD_BATTLER_RUNTIME_DATABASE": str(retired_files[1]),
            "COMFYREVIEW_LM_STUDIO_BASE_URL": "invalid retired setting",
        },
    )
    container = build_application_container(settings)
    assert not settings.canonical_database_path.exists()

    with TestClient(create_app(container)) as client:
        for route_path in ("/", "/arena", "/playground/generator", "/stats"):
            response = client.get(route_path)
            assert response.status_code == 200
            assert "/card-factory" not in response.text
        response = client.get("/api/v2/settings")
        assert response.status_code == 200
        assert (
            response.json()["runtime"]["configuration"]["schema_version"] == 18
        )
        for route_path in (
            "/card-factory",
            "/card-candidate-groups",
            "/card-deck",
            "/api/v2/card-factory/candidate-groups",
        ):
            assert client.get(route_path).status_code == 404

    for path in retired_files:
        assert path.read_bytes() == (
            b"preserved experiment file, not a SQLite database"
        )
    assert settings.canonical_database_path.is_file()
    assert not any(
        field.name.startswith(("card_", "lm_studio", "character_"))
        for field in fields(Settings)
    )

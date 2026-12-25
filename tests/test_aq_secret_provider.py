"""Phase AQ-2 tests: SecretProvider protocol, FileSecretProvider, and conditional NEO4J_PASSWORD validation."""

from __future__ import annotations

import pytest

from backend_api.shared.secret_manager import (
    EnvSecretProvider,
    FileSecretProvider,
    get_active_secret_provider,
    get_required_secret_keys,
    validate_secrets,
)


def test_env_and_file_secret_providers(tmp_path, monkeypatch):
    monkeypatch.setenv("SAMPLE_ENV_KEY", "dummy-env-val")
    env_p = EnvSecretProvider()
    assert env_p.get("SAMPLE_ENV_KEY") == "dummy-env-val"
    assert env_p.metadata("SAMPLE_ENV_KEY")["present"] is True

    secret_file = tmp_path / "DB_PASSWORD"
    secret_file.write_text("dummy-file-pass\n", encoding="utf-8")
    file_p = FileSecretProvider(tmp_path)
    assert file_p.get("DB_PASSWORD") == "dummy-file-pass"
    meta = file_p.metadata("DB_PASSWORD")
    assert meta["present"] is True and meta["source"] == "file"
    assert "dummy-file-pass" not in str(meta)

    monkeypatch.setenv("PHANTOMNET_SECRET_PROVIDER", "file")
    monkeypatch.setenv("PHANTOMNET_SECRET_DIR", str(tmp_path))
    assert isinstance(get_active_secret_provider(), FileSecretProvider)


def test_conditional_neo4j_validation_in_production(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("JWT_SECRET_KEY", "a" * 40)
    monkeypatch.setenv("DB_PASSWORD", "strongpass123")
    monkeypatch.delenv("NEO4J_PASSWORD", raising=False)
    monkeypatch.setenv("PHANTOMNET_SECRET_PROVIDER", "env")

    # Postgres graph backend must NOT require NEO4J_PASSWORD
    monkeypatch.setenv("PHANTOMNET_GRAPH_BACKEND", "postgres")
    assert "NEO4J_PASSWORD" not in get_required_secret_keys()
    validate_secrets()

    # Neo4j graph backend MUST fail closed when NEO4J_PASSWORD is missing
    monkeypatch.setenv("PHANTOMNET_GRAPH_BACKEND", "neo4j")
    assert "NEO4J_PASSWORD" in get_required_secret_keys()
    with pytest.raises(ValueError, match="NEO4J_PASSWORD"):
        validate_secrets()

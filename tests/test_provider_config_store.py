"""Tests for encrypted write-only LLM provider config store."""
from __future__ import annotations

import os
from pathlib import Path

import pytest

from backend_api.gateway_service import provider_config_store as store


def test_save_masks_key_and_encrypts_at_rest(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cfg_file = tmp_path / "providers.enc"
    monkeypatch.setenv("PHANTOMNET_PROVIDER_CONFIG_FILE", str(cfg_file))
    monkeypatch.setenv("PHANTOMNET_CONFIG_KEY", "test-secret-seed-123456")
    monkeypatch.delenv("PHANTOMNET_AI_PROVIDER", raising=False)
    monkeypatch.delenv("PHANTOMNET_AI_API_KEY", raising=False)
    monkeypatch.delenv("PHANTOMNET_AI_MODEL", raising=False)

    raw_key = "sk-test-secret-value-9876"
    status = store.save_provider_config(
        "openai",
        api_key=raw_key,
        model="gpt-4o",
        set_active=True,
        priority=10,
        updated_by="admin@local",
    )

    assert status["active_provider"] == "openai"
    openai_item = next(i for i in status["items"] if i["provider_key"] == "openai")
    assert openai_item["configured"] is True
    assert openai_item["active"] is True
    assert openai_item["default_model"] == "gpt-4o"
    assert openai_item["source"] == "dashboard"
    assert openai_item["key_hint"] == "••••9876"
    assert raw_key not in str(status)

    # On-disk file must not contain plaintext key.
    disk_bytes = cfg_file.read_bytes()
    assert raw_key.encode("utf-8") not in disk_bytes

    # Updating model without passing api_key preserves existing encrypted key.
    status2 = store.save_provider_config("openai", model="gpt-4o-mini", set_active=True)
    openai_item2 = next(i for i in status2["items"] if i["provider_key"] == "openai")
    assert openai_item2["default_model"] == "gpt-4o-mini"
    assert openai_item2["key_hint"] == "••••9876"

    # Runtime helper returns decrypted key strictly for backend use.
    rt = store.get_runtime_provider_config("openai")
    assert rt["api_key"] == raw_key

    # Env vars synced immediately for active provider.
    assert os.getenv("PHANTOMNET_AI_PROVIDER") == "openai"
    assert os.getenv("PHANTOMNET_AI_MODEL") == "gpt-4o-mini"

    # Delete removes dashboard record.
    after_delete = store.delete_provider_config("openai")
    deleted_item = next(i for i in after_delete["items"] if i["provider_key"] == "openai")
    assert deleted_item["source"] is None
    assert deleted_item["key_hint"] is None


def test_openai_compatible_and_validation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PHANTOMNET_PROVIDER_CONFIG_FILE", str(tmp_path / "p2.enc"))
    monkeypatch.setenv("PHANTOMNET_CONFIG_KEY", "another-test-seed")

    with pytest.raises(ValueError, match="Unsupported provider"):
        store.save_provider_config("unknown_llm", api_key="abc")

    with pytest.raises(ValueError, match="API key is required"):
        store.save_provider_config("gemini", model="gemini-2.5-flash")

    status = store.save_provider_config(
        "openai_compatible",
        api_key="or-key-abcd1234",
        model="deepseek/deepseek-chat",
        base_url="https://openrouter.ai/api/v1/",
        set_active=True,
    )
    item = next(i for i in status["items"] if i["provider_key"] == "openai_compatible")
    assert item["configured"] is True
    assert item["base_url"] == "https://openrouter.ai/api/v1"
    assert item["key_hint"] == "••••1234"


def test_custom_provider_slot_coexists(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PHANTOMNET_PROVIDER_CONFIG_FILE", str(tmp_path / "p3.enc"))
    monkeypatch.setenv("PHANTOMNET_CONFIG_KEY", "custom-slot-seed")

    assert store.is_valid_provider_key("custom_freeai") is True
    assert store.is_valid_provider_key("invalid_key") is False

    status = store.save_provider_config(
        "custom_freeai",
        name="FreeAI",
        api_key="fai-mock-test-key-4321",
        model="auto/coding:free",
        base_url="https://www.freeai.com/api/v1",
        set_active=True,
        priority=50,
    )
    assert status["active_provider"] == "custom_freeai"
    custom = next(i for i in status["items"] if i["provider_key"] == "custom_freeai")
    assert custom["name"] == "FreeAI"
    assert custom["is_custom"] is True
    assert custom["key_hint"] == "••••4321"
    assert "fai-mock-test-key-4321" not in str(status)
    rt = store.get_runtime_provider_config("custom_freeai")
    assert rt["runtime_provider"] == "openai_compatible"
    assert rt["base_url"] == "https://www.freeai.com/api/v1"

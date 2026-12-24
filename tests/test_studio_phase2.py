"""Phase 2 tests: Advanced Agent Studio, LLM error normalization, usage, idempotent messages & retry."""

from __future__ import annotations

import io
import json
import urllib.error
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from backend_api.gateway_service.llm_client import LlmCallResult, LlmProviderClient, scrub_sensitive_text
from backend_api.gateway_service.studio_routes import router as studio_router
from backend_api.iam_service.auth_methods import get_current_user
from backend_api.shared.database import Base, Tenant, get_db


def _enable_sqlite_fk(dbapi_connection, _connection_record) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


def test_llm_client_configuration_status_and_secret_scrubbing(monkeypatch):
    monkeypatch.delenv("PHANTOMNET_AI_PROVIDER", raising=False)
    monkeypatch.delenv("PHANTOMNET_AI_API_KEY", raising=False)

    unconfigured = LlmProviderClient()
    assert unconfigured.configuration_status()[0] == "not_configured"
    res = unconfigured.complete_chat(system_prompt="hi", messages=[{"role": "user", "content": "hello"}])
    assert not res.ok and res.error_code == "not_configured"

    missing_key = LlmProviderClient(provider="openai", api_key="")
    assert missing_key.configuration_status()[0] == "missing_api_key"

    unsupported = LlmProviderClient(provider="unknown_vendor", api_key="abc")
    assert unsupported.configuration_status()[0] == "unsupported_provider"

    scrubbed = scrub_sensitive_text("url?key=ABCDEFGHIJKLMNO sk-1234567890abcdef Bearer tok.abc.def")
    assert "ABCDEFGHIJKLMNO" not in scrubbed
    assert "sk-1234567890abcdef" not in scrubbed
    assert "tok.abc.def" not in scrubbed


@pytest.mark.parametrize(
    "http_code,expected_code",
    [(401, "invalid_credentials"), (403, "invalid_credentials"), (404, "model_unavailable"), (429, "rate_limited"), (500, "provider_error")],
)
def test_llm_client_normalizes_http_errors_without_leaking_keys(http_code, expected_code):
    client = LlmProviderClient(provider="openai", api_key="sk-secret-value-12345", model="gpt-4o-mini")
    err = urllib.error.HTTPError("https://api.openai.com/v1/chat/completions", http_code, "err", {}, io.BytesIO(b""))
    with patch.object(client, "_post", side_effect=err):
        res = client.complete_chat(system_prompt="sys", messages=[{"role": "user", "content": "hi"}])
    assert not res.ok
    assert res.error_code == expected_code
    assert "sk-secret-value-12345" not in (res.error_message or "")


def test_llm_client_timeout_and_network_error_classification():
    client = LlmProviderClient(provider="openai", api_key="sk-test-key-123456", model="gpt-4o-mini", timeout=5.0)
    with patch.object(client, "_post", side_effect=TimeoutError("timed out")):
        res = client.complete_chat(system_prompt="sys", messages=[{"role": "user", "content": "hi"}])
    assert not res.ok and res.error_code == "timeout"

    with patch.object(client, "_post", side_effect=urllib.error.URLError("connection refused")):
        res2 = client.complete_chat(system_prompt="sys", messages=[{"role": "user", "content": "hi"}])
    assert not res2.ok and res2.error_code == "network_error"


def test_llm_client_parses_real_openai_usage_metadata():
    client = LlmProviderClient(provider="openai", api_key="sk-test-key-123456", model="gpt-4o-mini")
    fake_body = json.dumps({
        "choices": [{"message": {"content": "Hello back!"}}],
        "usage": {"prompt_tokens": 12, "completion_tokens": 8, "total_tokens": 20},
    })
    with patch.object(client, "_post", return_value=fake_body):
        res = client.complete_chat(system_prompt="sys", messages=[{"role": "user", "content": "hi"}], temperature=0.5, max_tokens=64)
    assert res.ok
    assert res.text == "Hello back!"
    assert res.usage == {"prompt_tokens": 12, "completion_tokens": 8, "total_tokens": 20}


@pytest.mark.asyncio
async def test_studio_phase2_config_validation_usage_idempotency_retry_and_isolation(tmp_path):
    db_path = tmp_path / "studio_phase2.db"
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_path}", echo=False)
    event.listen(engine.sync_engine, "connect", _enable_sqlite_fk)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    t1, t2 = uuid4(), uuid4()
    async with factory() as session:
        session.add(Tenant(id=t1, name=f"t1-{t1.hex[:6]}"))
        session.add(Tenant(id=t2, name=f"t2-{t2.hex[:6]}"))
        await session.commit()

    app = FastAPI()
    app.include_router(studio_router)

    async def override_get_db():
        async with factory() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    current = {"user": SimpleNamespace(id=None, tenant_id=t1, role="analyst", username="op-1")}
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = lambda: current["user"]

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # 1. Invalid temperature rejected by validation
        bad = await client.post(
            "/api/platform/agents",
            json={"name": "Bad Agent", "configuration": {"temperature": 5.0}},
        )
        assert bad.status_code == 422

        # 2. Valid agent with temperature & max_tokens
        created = await client.post(
            "/api/platform/agents",
            json={
                "name": "Phase2 Helper",
                "system_instructions": "Be terse.",
                "model_provider": "openai",
                "model_name": "gpt-4o-mini",
                "configuration": {"temperature": 0.4, "max_tokens": 256},
            },
        )
        assert created.status_code == 201
        agent_id = created.json()["data"]["id"]

        # 3. Create conversation
        conv = await client.post("/api/platform/conversations", json={"agent_id": agent_id, "title": "Main Chat"})
        assert conv.status_code == 201
        conv_id = conv.json()["data"]["id"]

        # 4. Duplicate submission with same client_message_id returns existing message
        m1 = await client.post(
            f"/api/platform/conversations/{conv_id}/messages",
            json={"content": "First message", "client_message_id": "idem-001", "generate_reply": False},
        )
        m2 = await client.post(
            f"/api/platform/conversations/{conv_id}/messages",
            json={"content": "First message", "client_message_id": "idem-001", "generate_reply": False},
        )
        assert m1.status_code == 201 and m2.status_code == 201
        assert m1.json()["data"]["id"] == m2.json()["data"]["id"]

        # 5. Unconfigured provider records honest failed assistant reply without losing history
        m3 = await client.post(
            f"/api/platform/conversations/{conv_id}/messages",
            json={"content": "Need a reply", "client_message_id": "idem-002", "generate_reply": True},
        )
        assert m3.status_code == 201
        reply_meta = m3.json()["data"]["assistant_message"]["metadata"]
        assert reply_meta["status"] == "failed"
        assert reply_meta["error_code"] == "missing_api_key"
        failed_msg_id = m3.json()["data"]["assistant_message"]["id"]

        # 6. Retry with mocked provider succeeds and persists real usage
        mock_ok = LlmCallResult(
            ok=True,
            provider="openai",
            model="gpt-4o-mini",
            text="Recovered answer.",
            usage={"prompt_tokens": 15, "completion_tokens": 5, "total_tokens": 20},
            latency_ms=42,
        )
        with patch("backend_api.gateway_service.studio_routes.LlmProviderClient.complete_chat", return_value=mock_ok):
            retried = await client.post(f"/api/platform/conversations/{conv_id}/messages/{failed_msg_id}/retry")
        assert retried.status_code == 200
        assert retried.json()["data"]["content"] == "Recovered answer."
        assert retried.json()["data"]["metadata"]["status"] == "ok"
        assert retried.json()["data"]["metadata"]["usage"]["total_tokens"] == 20

        # 7. Pagination & usage summary
        page1 = await client.get(f"/api/platform/conversations/{conv_id}/messages?limit=2&offset=0")
        assert page1.status_code == 200
        assert len(page1.json()["data"]["items"]) == 2
        assert page1.json()["data"]["total"] == 4

        usage = await client.get(f"/api/platform/agents/{agent_id}/usage")
        assert usage.status_code == 200
        assert usage.json()["data"]["conversations"] == 1
        assert usage.json()["data"]["messages"] == 4

        # 8. Cross-tenant isolation
        current["user"] = SimpleNamespace(id=None, tenant_id=t2, role="analyst", username="op-2")
        assert (await client.get(f"/api/platform/agents/{agent_id}/usage")).status_code == 404
        assert (await client.post(f"/api/platform/conversations/{conv_id}/messages/{failed_msg_id}/retry")).status_code == 404

    await engine.dispose()

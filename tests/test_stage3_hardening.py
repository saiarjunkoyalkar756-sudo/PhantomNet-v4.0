"""Stage 3 hardening tests: pinned audit checkpoints, tail-truncation detection,
LLM failure/cost guardrails, and tenant/approval isolation.
"""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from backend_api.audit_log_collector.checkpoint import FileAuditCheckpointStore
from backend_api.audit_log_collector.integrity import (
    GENESIS_HASH,
    append_record,
    create_audit_checkpoint,
    verify_audit_checkpoint,
    verify_chain,
)
from backend_api.runtime.ai_defence_engine import run_ai_defence_cycle
from backend_api.shared.database import Base

SIGNING_KEY = "stage3-hardening-hmac-key-0123456789abcdef"
KEY_ID = "stage3-key"


def _build_chain(n: int = 4) -> list[dict]:
    records: list[dict] = []
    prev = GENESIS_HASH
    for i in range(n):
        rec = append_record(
            record_id=f"rec-{i+1}",
            actor_id="operator-1",
            action=f"event.{i+1}",
            payload={"seq": i + 1, "is_simulated": True},
            previous_hash=prev,
            signing_key=SIGNING_KEY,
            signature_key_id=KEY_ID,
        )
        records.append(rec.as_dict())
        prev = rec.record_hash
    return records


def test_pinned_checkpoint_detects_tail_truncation_and_tampering(tmp_path: Path) -> None:
    records = _build_chain(4)
    cp = create_audit_checkpoint(records, signing_key=SIGNING_KEY, signature_key_id=KEY_ID)
    assert verify_audit_checkpoint(cp, signing_key=SIGNING_KEY, expected_key_id=KEY_ID) is True

    # Full chain passes against pinned checkpoint
    assert (
        verify_chain(
            records,
            signing_key=SIGNING_KEY,
            require_signature=True,
            expected_key_id=KEY_ID,
            expected_count=cp["record_count"],
            expected_tail_hash=cp["tail_hash"],
        )
        is True
    )

    # Deleting the LAST row (tail truncation) is NOW DETECTED
    truncated = records[:-1]
    assert (
        verify_chain(
            truncated,
            signing_key=SIGNING_KEY,
            require_signature=True,
            expected_key_id=KEY_ID,
            expected_count=cp["record_count"],
            expected_tail_hash=cp["tail_hash"],
        )
        is False
    )

    # Tampered checkpoint rejected
    bad_cp = {**cp, "record_count": 3}
    assert verify_audit_checkpoint(bad_cp, signing_key=SIGNING_KEY, expected_key_id=KEY_ID) is False

    # External file store round-trip, scope separation, and tamper rejection
    cp_file = tmp_path / "checkpoints.json"
    store = FileAuditCheckpointStore(cp_file)
    assert store.configured is True
    store.save(records, scope="tenant-a:ssh-1", signing_key=SIGNING_KEY, signature_key_id=KEY_ID)
    loaded = store.load(scope="tenant-a:ssh-1", signing_key=SIGNING_KEY, expected_key_id=KEY_ID)
    assert loaded["record_count"] == 4
    assert store.load(scope="tenant-b:ssh-1", signing_key=SIGNING_KEY, expected_key_id=KEY_ID) is None

    raw = json.loads(cp_file.read_text(encoding="utf-8"))
    raw["tenant-a:ssh-1"]["tail_hash"] = "f" * 64
    cp_file.write_text(json.dumps(raw), encoding="utf-8")
    with pytest.raises(ValueError, match="verification failed"):
        store.load(scope="tenant-a:ssh-1", signing_key=SIGNING_KEY, expected_key_id=KEY_ID)


@pytest.mark.asyncio
async def test_llm_exception_falls_back_gracefully_and_enforces_token_cap(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("PHANTOMNET_LLM_MAX_TOKENS_PER_CALL", "99999")  # must clamp to 512
    captured: dict = {}

    def _raising_chat(self, **kwargs):
        captured.update(kwargs)
        raise TimeoutError("simulated provider timeout")

    engine = create_async_engine("sqlite+aiosqlite:///:memory:", future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    sessions = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    try:
        with (
            patch(
                "backend_api.runtime.ai_defence_engine.get_public_provider_status",
                return_value={"active_provider": "custom_mock", "items": []},
            ),
            patch(
                "backend_api.runtime.ai_defence_engine.get_runtime_provider_config",
                return_value={
                    "runtime_provider": "openai_compatible",
                    "api_key": "fake-key",
                    "model": "mock-model",
                    "base_url": "https://mock.invalid/v1",
                },
            ),
            patch(
                "backend_api.runtime.ai_defence_engine.LlmProviderClient.complete_chat",
                _raising_chat,
            ),
        ):
            async with sessions() as db:
                res = await run_ai_defence_cycle(
                    db,
                    tenant_id=uuid4(),
                    traffic_scenario="mixed_activity",
                    use_llm=True,
                )
                await db.commit()

        assert captured["max_tokens"] == 512
        assert res["reasoning"]["mode"] == "deterministic_fallback"
        assert res["reasoning"]["fallback_reason"] == "llm_exception"
        assert res["approval"]["requires_human_approval"] is True
        assert res["enforcement_enabled"] is False
        assert res["enforcement_executed"] is False
    finally:
        await engine.dispose()

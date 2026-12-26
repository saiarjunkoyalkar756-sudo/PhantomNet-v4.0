"""Tests for scripts/benchmark_llm_vs_deterministic.py honesty & secret-redaction guarantees."""

from __future__ import annotations

import json
import pytest

from scripts.benchmark_llm_vs_deterministic import _check_citations, run_benchmark


@pytest.mark.asyncio
async def test_unconfigured_reports_not_operationally_verified(monkeypatch: pytest.MonkeyPatch) -> None:
    for var in (
        "PHANTOMNET_AI_PROVIDER",
        "PHANTOMNET_AI_MODEL",
        "PHANTOMNET_AI_BASE_URL",
        "PHANTOMNET_AI_API_KEY",
    ):
        monkeypatch.delenv(var, raising=False)

    report, exit_code = await run_benchmark(max_scenarios=2, require_llm=False)
    assert exit_code == 0
    assert report["status"] == "NOT_OPERATIONALLY_VERIFIED"
    assert report["synthetic_only"] is True
    assert report["enforcement_enabled"] is False
    assert report["enforcement_executed"] is False
    assert report["deterministic_baseline"]["scenarios_passed"] == 14
    assert report["provider_status"]["api_key_configured"] is False

    report_req, exit_code_req = await run_benchmark(max_scenarios=2, require_llm=True)
    assert exit_code_req == 1
    assert report_req["status"] == "NOT_OPERATIONALLY_VERIFIED"


def test_secret_never_serialized_in_provider_status(monkeypatch: pytest.MonkeyPatch) -> None:
    secret_marker = "sk-test-never-emit-1234567890"
    monkeypatch.setenv("PHANTOMNET_AI_PROVIDER", "gemini")
    monkeypatch.setenv("PHANTOMNET_AI_MODEL", "gemini-2.0-flash")
    monkeypatch.setenv("PHANTOMNET_AI_API_KEY", secret_marker)

    import asyncio

    report, _ = asyncio.run(run_benchmark(max_scenarios=1, require_llm=False))
    serialized = json.dumps(report)
    assert secret_marker not in serialized


def test_citation_checker_flags_invalid_refs() -> None:
    res = _check_citations(
        '{"summary":"ok","cited_event_ids":["ev-1","ev-fake"],"outcome":"consensus"}',
        {"ev-1", "ev-2"},
    )
    assert res == {"cited_total": 2, "invalid_refs": 1, "parse_ok": 1}

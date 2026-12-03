from datetime import datetime, timedelta, timezone

from backend_api.soar_engine.auto_response_tier import (
    AutoResponseTierEngine,
    DEFAULT_AUTO_RESPONSE_MODE,
    TenantAutoPolicy,
)


def test_default_auto_response_mode_is_off():
    assert DEFAULT_AUTO_RESPONSE_MODE == "off"
    engine = AutoResponseTierEngine()
    assert engine.get_policy("tenant-1").mode == "off"


def test_kill_switch_stops_automatic_action():
    engine = AutoResponseTierEngine()
    engine.set_policy(TenantAutoPolicy(tenant_id="tenant-1", mode="auto-execute"))
    engine.trigger_kill_switch("tenant-1")
    rec = engine.evaluate_and_act(
        tenant_id="tenant-1",
        policy_id="pol-1",
        action="block_indicator",
        target="203.0.113.50",
        confidence=0.95,
        evidence_count=3,
    )
    assert rec.status == "blocked"
    assert engine.get_policy("tenant-1").mode == "off"


def test_protected_ips_and_critical_assets_are_never_auto_blocked():
    engine = AutoResponseTierEngine()
    engine.set_policy(TenantAutoPolicy(tenant_id="tenant-1", mode="auto-execute"))

    dns_rec = engine.evaluate_and_act(
        tenant_id="tenant-1",
        policy_id="pol-1",
        action="block_indicator",
        target="8.8.8.8",
        confidence=0.99,
        evidence_count=5,
    )
    assert dns_rec.status == "blocked"

    crit_rec = engine.evaluate_and_act(
        tenant_id="tenant-1",
        policy_id="pol-1",
        action="isolate_endpoint",
        target="dc-01",
        confidence=0.99,
        evidence_count=5,
        critical_asset=True,
    )
    assert crit_rec.status == "recommended"


def test_human_only_actions_and_ttl_expiry_and_circuit_breaker():
    engine = AutoResponseTierEngine()
    engine.set_policy(
        TenantAutoPolicy(
            tenant_id="tenant-1",
            mode="auto-execute",
            default_block_ttl_seconds=60,
            circuit_breaker_threshold=2,
        )
    )

    term_rec = engine.evaluate_and_act(
        tenant_id="tenant-1",
        policy_id="pol-1",
        action="terminate",
        target="host-9",
        confidence=0.99,
        evidence_count=4,
    )
    assert term_rec.status == "recommended"

    now = datetime.now(timezone.utc)
    exec_rec = engine.evaluate_and_act(
        tenant_id="tenant-1",
        policy_id="pol-1",
        action="block_indicator",
        target="203.0.113.77",
        confidence=0.95,
        evidence_count=3,
        now=now,
    )
    assert exec_rec.status == "executed"
    assert exec_rec.actor == "policy:pol-1"
    assert exec_rec.signature

    expired = engine.expire_ttl_blocks(now=now + timedelta(seconds=61))
    assert len(expired) == 1
    assert expired[0].status == "rolled_back"

    assert engine.record_failure_or_rollback("tenant-1") is False
    assert engine.record_failure_or_rollback("tenant-1") is True
    assert engine.get_policy("tenant-1").mode == "off"


def test_dry_run_and_separation_of_duties():
    engine = AutoResponseTierEngine()
    engine.set_policy(TenantAutoPolicy(tenant_id="tenant-1", mode="auto-execute", dry_run=True))

    dry_rec = engine.evaluate_and_act(
        tenant_id="tenant-1",
        policy_id="pol-2",
        action="block_indicator",
        target="203.0.113.88",
        confidence=0.95,
        evidence_count=3,
    )
    assert dry_rec.status == "dry_run"
    report = engine.dry_run_comparison_report({"203.0.113.88": "block_indicator"})
    assert report == {"dry_run_count": 1, "matched_analyst_decisions": 1}

    assert engine.can_policy_approve("policy:pol-2", "policy:pol-3") is False
    assert engine.can_policy_approve("policy:pol-2", "analyst-bob") is True


def test_auto_response_api_endpoints():
    import asyncio
    from types import SimpleNamespace
    from backend_api.soar_engine.governed_api import (
        AutoResponsePolicyUpdate,
        get_auto_response_policy,
        update_auto_response_policy,
        trigger_auto_response_kill_switch,
    )

    user = SimpleNamespace(tenant_id="tenant-api-1", username="admin-1", role="admin")
    res = asyncio.run(get_auto_response_policy(current_user=user))
    assert res["data"]["mode"] == "off"

    updated = asyncio.run(
        update_auto_response_policy(
            AutoResponsePolicyUpdate(mode="auto-execute", dry_run=True),
            current_user=user,
        )
    )
    assert updated["data"]["mode"] == "auto-execute"
    assert updated["data"]["dry_run"] is True

    killed = asyncio.run(trigger_auto_response_kill_switch(current_user=user))
    assert killed["data"]["mode"] == "off"
    assert killed["data"]["kill_switch_active"] is True

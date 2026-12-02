import asyncio
import json
from pathlib import Path
from types import SimpleNamespace
import pytest
from fastapi.testclient import TestClient

from backend_api.gateway_service import main as gateway_main
from backend_api.iam_service.policy import authorize
from backend_api.soar_engine.governed_api import ContainmentRequestCreate
from backend_api.soar_engine.governed_containment import GovernedContainmentService, derive_audit_signed


class _FakeQuery:
    def __init__(self, items):
        self._items = items

    def filter(self, *args, **kwargs):
        return self

    def order_by(self, *args, **kwargs):
        return self

    def limit(self, n):
        return self

    def all(self):
        return self._items

    def count(self):
        return len(self._items)

    def first(self):
        return self._items[0] if self._items else None


class _FakeSession:
    def __init__(self, alerts):
        self._alerts = alerts

    def query(self, model):
        if model is gateway_main.Alert:
            return _FakeQuery(self._alerts)
        return _FakeQuery([])

    def add(self, row):
        self._alerts.append(row)

    def commit(self):
        pass

    def rollback(self):
        pass

    def close(self):
        pass


def test_alerts_and_summary_require_alerts_read_capability():
    decision_guest = authorize("guest", "alerts:read")
    assert decision_guest.allowed is False
    decision_analyst = authorize("analyst", "alerts:read")
    assert decision_analyst.allowed is True


def test_gateway_alerts_tenant_isolation_and_contract_fields(monkeypatch):
    tenant_a_user = SimpleNamespace(id=1, tenant_id="tenant-a", username="alice", role="analyst")
    fake_alerts = [
        SimpleNamespace(
            alert_id="ALT-1",
            alert_name="SQLi",
            severity="HIGH",
            timestamp=None,
            event_data={"source_ip": "1.2.3.4"},
            tenant_id="tenant-a",
        )
    ]
    monkeypatch.setattr(gateway_main, "SessionLocal", lambda: _FakeSession(fake_alerts))
    body = asyncio.run(gateway_main.list_gateway_alerts(current_user=tenant_a_user))
    assert body["success"] is True
    assert len(body["data"]) == 1
    assert body["data"][0]["tenant_id"] == "tenant-a"
    assert "status" in body["data"][0]
    assert "decision_trace" in body["data"][0]


def test_dashboard_summary_contract_fields(monkeypatch):
    tenant_a_user = SimpleNamespace(id=1, tenant_id="tenant-a", username="alice", role="analyst")
    monkeypatch.setattr(gateway_main, "SessionLocal", lambda: _FakeSession([]))
    body = asyncio.run(gateway_main.gateway_dashboard_summary(time_range="1W", current_user=tenant_a_user))
    data = body["data"]
    for key in (
        "total_alerts",
        "severity_counts",
        "mean_response_time",
        "volume_trend",
        "weekly_heatmap",
        "platform_health",
        "mitre_coverage",
    ):
        assert key in data
    assert data["mean_response_time"] is None


def test_containment_request_create_accepts_alert_id():
    req = ContainmentRequestCreate(
        action="isolate_endpoint",
        target="host-1",
        alert_id="ALT-123",
        idempotency_key="idem-key-1234567890",
    )
    assert req.alert_id == "ALT-123"


def test_self_approval_blocked_and_audited():
    req_row = SimpleNamespace(
        request_id="req-1",
        tenant_id="00000000-0000-0000-0000-000000000001",
        requested_by="alice",
        status="requested",
    )
    audits = []

    class _AsyncSess:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def scalar(self, *args, **kwargs):
            return req_row

        def add(self, obj):
            pass

        async def commit(self):
            pass

        async def refresh(self, obj):
            pass

    svc = GovernedContainmentService(session_factory=lambda: _AsyncSess())

    async def _fake_audit(tenant_id, actor, event_type, payload):
        audits.append((tenant_id, actor, event_type, payload))

    svc._audit = _fake_audit

    self_approval = SimpleNamespace(
        approval_id="app-1",
        request_id="req-1",
        tenant_id="00000000-0000-0000-0000-000000000001",
        decision="approved",
        decided_by="alice",
        decided_at="2026-12-02T00:00:00Z",
        reason="self",
    )
    with pytest.raises(PermissionError, match="SELF_APPROVAL_BLOCKED"):
        asyncio.run(svc.approve(self_approval))

    assert len(audits) == 1
    assert audits[0][2] == "containment.approval_blocked"

    other_approval = SimpleNamespace(
        approval_id="app-2",
        request_id="req-1",
        tenant_id="00000000-0000-0000-0000-000000000001",
        decision="approved",
        decided_by="bob",
        decided_at="2026-12-02T00:00:00Z",
        reason="peer review",
    )
    result = asyncio.run(svc.approve(other_approval))
    assert result.decided_by == "bob"
    assert audits[-1][2] == "containment.approved"


def test_derive_audit_signed_states():
    assert derive_audit_signed([]) is None
    assert derive_audit_signed([SimpleNamespace(signature=None, record_hash="abc")]) is False
    assert derive_audit_signed([SimpleNamespace(signature="sig-1", record_hash="abc")]) is True


def test_dashboard_summary_tenant_isolation(monkeypatch):
    tenant_a_user = SimpleNamespace(id=1, tenant_id="tenant-a", username="alice", role="analyst")
    seeded_a = [
        SimpleNamespace(
            alert_id="ALT-A1",
            alert_name="SQLi",
            severity="CRITICAL",
            timestamp=None,
            event_data={"source_ip": "10.0.0.5", "mitre_id": "T1190"},
            tenant_id="tenant-a",
        )
    ]
    monkeypatch.setattr(gateway_main, "SessionLocal", lambda: _FakeSession(seeded_a))
    body = asyncio.run(gateway_main.gateway_dashboard_summary(time_range="1W", current_user=tenant_a_user))
    assert body["data"]["total_alerts"] == 1
    assert body["data"]["severity_counts"]["critical"] == 1


def test_dashboard_summary_writes_contract_fixture(monkeypatch):
    import os
    tenant_a_user = SimpleNamespace(id=1, tenant_id="tenant-a", username="alice", role="analyst")
    seeded = [
        SimpleNamespace(
            alert_id="ALT-10",
            alert_name="SQLi",
            severity="CRITICAL",
            timestamp=None,
            event_data={"source_ip": "10.0.0.5", "mitre_id": "T1190"},
            tenant_id="tenant-a",
        )
    ]
    monkeypatch.setattr(gateway_main, "SessionLocal", lambda: _FakeSession(seeded))
    body = asyncio.run(gateway_main.gateway_dashboard_summary(time_range="1W", current_user=tenant_a_user))
    fixture_path = Path("dashboard_frontend/src/test/fixtures/dashboard-summary.json")
    if os.getenv("UPDATE_FIXTURE") == "1" or not fixture_path.exists():
        fixture_path.parent.mkdir(parents=True, exist_ok=True)
        fixture_path.write_text(json.dumps(body["data"], indent=2), encoding="utf-8")
    committed = json.loads(fixture_path.read_text(encoding="utf-8"))
    assert set(body["data"].keys()) == set(committed.keys()), (
        "Summary contract keys drifted; run UPDATE_FIXTURE=1 pytest backend_api/tests/test_soc_phase6_contracts.py"
    )


def test_ws_alerts_route_first_message_auth(monkeypatch):
    import jwt
    from datetime import datetime, timedelta, timezone
    from backend_api.iam_service.auth_methods import ALGORITHM, SECRET_KEY

    client = TestClient(gateway_main.app)
    with client.websocket_connect("/ws/alerts") as ws:
        ws.send_json({"type": "auth", "token": "invalid.jwt.token"})
        with pytest.raises(Exception):
            ws.receive_text()

    expired = jwt.encode(
        {"sub": "alice", "tenant_id": "tenant-a", "exp": datetime.now(timezone.utc) - timedelta(minutes=5)},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )
    with client.websocket_connect("/ws/alerts") as ws:
        ws.send_json({"type": "auth", "token": expired})
        with pytest.raises(Exception):
            ws.receive_text()

    no_tenant = jwt.encode(
        {"sub": "alice", "exp": datetime.now(timezone.utc) + timedelta(minutes=5)},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )
    with client.websocket_connect("/ws/alerts") as ws:
        ws.send_json({"type": "auth", "token": no_tenant})
        with pytest.raises(Exception):
            ws.receive_text()

    valid = jwt.encode(
        {"sub": "alice", "tenant_id": "tenant-a", "exp": datetime.now(timezone.utc) + timedelta(minutes=5)},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )
    with client.websocket_connect("/ws/alerts") as ws:
        import time
        ws.send_json({"type": "auth", "token": valid})
        time.sleep(0.05)
        assert gateway_main._ws_alert_clients


def test_ws_pending_connection_cap_returns_1013(monkeypatch):
    monkeypatch.setattr(gateway_main, "WS_MAX_PENDING", 0)
    client = TestClient(gateway_main.app)
    with pytest.raises(Exception):
        with client.websocket_connect("/ws/alerts"):
            pass


def test_block_alert_source_ip_requires_response_request_capability():
    from backend_api.iam_service.policy import authorize
    assert authorize("viewer", "response:request").allowed is False
    assert authorize("analyst", "response:request").allowed is True


def test_block_alert_source_ip_creates_governed_request_without_blacklisting(monkeypatch):
    tenant_a_user = SimpleNamespace(id=1, tenant_id="tenant-a", username="alice", role="analyst")
    alert_a = SimpleNamespace(
        alert_id="ALT-A1",
        alert_name="SQLi",
        severity="HIGH",
        timestamp=None,
        event_data={"source_ip": "10.0.0.99"},
        tenant_id="tenant-a",
    )
    fake_sess = _FakeSession([alert_a])
    monkeypatch.setattr(gateway_main, "SessionLocal", lambda: fake_sess)

    created_reqs = []

    class _FakeSvc:
        async def create_request(self, req):
            created_reqs.append(req)
            return req, True

    import backend_api.soar_engine.governed_containment as gc
    monkeypatch.setattr(gc, "GovernedContainmentService", lambda: _FakeSvc())

    res = asyncio.run(gateway_main.block_alert_source_ip("ALT-A1", current_user=tenant_a_user))
    assert res["success"] is True
    assert res["data"]["status"] == "requested"
    assert res["data"]["target"] == "10.0.0.99"
    assert len(created_reqs) == 1
    assert created_reqs[0].action == "block_indicator"
    assert created_reqs[0].parameters["alert_id"] == "ALT-A1"


def test_block_alert_source_ip_tenant_isolation_404(monkeypatch):
    from fastapi import HTTPException
    tenant_a_user = SimpleNamespace(id=1, tenant_id="tenant-a", username="alice", role="analyst")
    monkeypatch.setattr(gateway_main, "SessionLocal", lambda: _FakeSession([]))
    with pytest.raises(HTTPException) as exc:
        asyncio.run(gateway_main.block_alert_source_ip("ALT-B1", current_user=tenant_a_user))
    assert exc.value.status_code == 404


def test_ws_broadcast_tenant_isolation_and_record_alert(monkeypatch):
    sent_default = []
    sent_b = []

    class _FakeWs:
        def __init__(self, sink):
            self._sink = sink

        async def send_json(self, payload):
            self._sink.append(payload)

    ws_default = _FakeWs(sent_default)
    ws_b = _FakeWs(sent_b)
    gateway_main._ws_alert_clients.clear()
    gateway_main._ws_alert_clients[ws_default] = "default"
    gateway_main._ws_alert_clients[ws_b] = "tenant-b"
    monkeypatch.setattr(gateway_main, "SessionLocal", lambda: _FakeSession([]))

    async def _run():
        gateway_main._record_alert("SQLi", "HIGH", "T1190", "1.2.3.4", "/login", "GET", "UNION SELECT", "BLOCKED")
        await asyncio.sleep(0.01)

    try:
        asyncio.run(_run())
        assert len(sent_default) == 1
        assert sent_default[0]["event"] == "alert"
        assert set(sent_default[0]["data"].keys()) == {
            "id",
            "alert_name",
            "severity",
            "timestamp",
            "event_data",
            "tenant_id",
            "status",
            "decision_trace",
        }
        assert len(sent_b) == 0
    finally:
        gateway_main._ws_alert_clients.clear()

import asyncio
from types import SimpleNamespace

from backend_api.gateway_service import main as gateway_main
from backend_api.soar_engine.governed_api import ContainmentRequestCreate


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

    def close(self):
        pass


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


def test_ws_broadcast_tenant_isolation():
    sent_a = []
    sent_b = []

    class _FakeWs:
        def __init__(self, sink):
            self._sink = sink

        async def send_json(self, payload):
            self._sink.append(payload)

    ws_a = _FakeWs(sent_a)
    ws_b = _FakeWs(sent_b)
    gateway_main._ws_alert_clients.clear()
    gateway_main._ws_alert_clients[ws_a] = "tenant-a"
    gateway_main._ws_alert_clients[ws_b] = "tenant-b"
    try:
        asyncio.run(gateway_main.broadcast_tenant_alert("tenant-a", {"id": "ALT-1"}))
        assert len(sent_a) == 1
        assert sent_a[0]["event"] == "alert"
        assert len(sent_b) == 0
    finally:
        gateway_main._ws_alert_clients.clear()

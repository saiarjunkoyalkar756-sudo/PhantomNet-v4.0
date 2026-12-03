"""Tests for tenant ingestion API keys and usage metering."""
from __future__ import annotations

from backend_api.shared.tenant_metering import TenantMeteringStore


def test_ingestion_key_issue_verify_and_revoke_without_plaintext_storage():
    store = TenantMeteringStore()
    rec, token = store.issue_key(tenant_id="tenant-1", name="prod-syslog-shipper")

    assert token.startswith(rec.key_prefix)
    assert rec.key_digest != token
    assert store.verify_key(tenant_id="tenant-1", raw_token=token) == rec
    assert store.verify_key(tenant_id="tenant-2", raw_token=token) is None

    assert store.revoke_key(tenant_id="tenant-1", key_id=rec.key_id) is True
    assert store.verify_key(tenant_id="tenant-1", raw_token=token) is None


def test_usage_metering_tracks_per_tenant_metrics():
    store = TenantMeteringStore()
    store.record_usage(tenant_id="tenant-1", metric="siem_events_ingested", amount=25)
    store.record_usage(tenant_id="tenant-1", metric="network_flows_analyzed", amount=10)
    store.record_usage(tenant_id="tenant-2", metric="siem_events_ingested", amount=3)

    assert store.get_usage(tenant_id="tenant-1") == {"siem_events_ingested": 25, "network_flows_analyzed": 10}
    assert store.get_usage(tenant_id="tenant-2") == {"siem_events_ingested": 3}

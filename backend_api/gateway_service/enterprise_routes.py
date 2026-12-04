"""Enterprise SIEM, Networking, AppSec, and Optional AI Triage routes."""
from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import os
from threading import Lock
import time
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from pydantic import BaseModel, Field

from backend_api.bas_engine.baseline_scenarios import BASELINE_SCENARIOS
from backend_api.ai_agent_orchestrator.triage_copilot import TriageCopilot
from backend_api.attack_graph_engine.enterprise_path_analyzer import GraphEdge, analyze_attack_graph
from backend_api.cloud_security_service.posture_engine import CloudPostureEngine, CloudResourceSpec
from backend_api.compliance_service.framework_evaluator import evaluate_compliance_framework
from backend_api.forensics_engine.custody_verifier import verify_forensic_artifact
from backend_api.honeypot_service.event_normalizer import normalize_event as normalize_honeypot_event
from backend_api.networking.telemetry_analyzer import (
    DnsQueryRecord,
    FlowRecord,
    NetworkTelemetryAnalyzer,
    SegmentationRule,
)
from backend_api.networking.tls_pcap_inspector import (
    PortProbeRecord,
    TlsSessionRecord,
    detect_port_scans,
    inspect_tls_sessions,
)
from backend_api.sandbox_service.static_analyzer import inspect_artifact_statically
from backend_api.security.appsec_posture import ApiEndpointSpec, AppSecPostureEngine
from backend_api.security.webhook_guard import (
    deliver_signed_webhook,
    sign_webhook_payload,
    validate_outbound_webhook_url,
    verify_webhook_signature,
)
from backend_api.iam_service.policy import require_capability
from backend_api.shared.database import (
    AgentInventoryRow,
    AuditChainBlockRow,
    IngestionApiKeyRow,
    NetworkTrafficSnapshotRow,
    RemediationActionRow,
    SegmentationPolicyRow,
    ServerIntegrationRow,
    SessionLocal,
    SiemLogRow,
    SiemRuleRow,
    TenantUsageRow,
    WebhookConnectorRow,
    sync_engine,
)
from backend_api.shared.tenant_metering import IngestionApiKeyRecord, TenantMeteringStore
from backend_api.siem_ingest_service.clickhouse_sink import CLICKHOUSE_SCHEMA_SQL, ClickHouseEventSink
from backend_api.soar_engine.playbooks import DEFAULT_SOAR_PLAYBOOKS, build_soar_ticket_payload
from backend_api.siem_ingest_service.rule_engine import (
    CorrelatedIncident,
    DEFAULT_ENTERPRISE_RULES,
    NormalizedSiemEvent,
    SiemCorrelationEngine,
    SiemRule,
    SiemRuleEngine,
    normalize_log_record,
)
from backend_api.threat_intelligence_service.ioc_analyzer import (
    ThreatIntelStore,
    assess_ioc,
    parse_misp_event_attributes,
    parse_stix2_bundle,
)
from backend_api.vulnerability_scanner_service.package_auditor import PackageDependency, audit_dependencies

router = APIRouter(prefix="/api/enterprise", tags=["enterprise-soc"])
_enterprise_read_auth = require_capability("alerts:read")

_SIEM_LOG_LOCK = Lock()
_SIEM_LOG_STORE: dict[str, deque[NormalizedSiemEvent]] = defaultdict(lambda: deque(maxlen=5000))
_CUSTOM_SIEM_RULES: dict[str, dict[str, SiemRule]] = defaultdict(dict)
_AGENT_INVENTORY: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
_WEBHOOK_CONNECTORS: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
_AUDIT_CHAIN_BLOCKS: dict[str, list[dict[str, Any]]] = defaultdict(list)
_SEGMENTATION_POLICIES: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
_REMEDIATION_ACTIONS: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
_NETWORK_TRAFFIC_SNAPSHOTS: dict[str, deque[dict[str, Any]]] = defaultdict(lambda: deque(maxlen=200))
_SERVER_INTEGRATIONS: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
_TENANT_METERING = TenantMeteringStore()
_THREAT_INTEL_STORE = ThreatIntelStore()
_CLICKHOUSE_SINK = ClickHouseEventSink()
_SOAR_EXECUTIONS: dict[str, list[dict[str, Any]]] = defaultdict(list)
_SIEM_TABLE_READY = False
_INGEST_REPLAY_CACHE: dict[str, float] = {}
_CORRELATION_EVENT_BUFFER: dict[str, deque[NormalizedSiemEvent]] = defaultdict(lambda: deque(maxlen=500))
_CORRELATED_INCIDENTS: dict[str, list[dict[str, Any]]] = defaultdict(list)


def _run_correlation_for_tenant(tenant_id: str, new_events: list[NormalizedSiemEvent]) -> list[dict[str, Any]]:
    with _SIEM_LOG_LOCK:
        buf = _CORRELATION_EVENT_BUFFER[tenant_id]
        for ev in new_events:
            buf.append(ev)
        snapshot = list(buf)
    incidents = SiemCorrelationEngine().correlate(snapshot)
    serialized = [
        {
            "correlation_id": inc.correlation_id,
            "title": inc.title,
            "severity": inc.severity,
            "mitre_tactics": list(inc.mitre_tactics),
            "matched_event_count": inc.matched_event_count,
            "src_ip": inc.src_ip,
            "evidence_summary": inc.evidence_summary,
        }
        for inc in incidents
    ]
    with _SIEM_LOG_LOCK:
        _CORRELATED_INCIDENTS[tenant_id] = serialized
    return serialized


def _enrich_events_with_threat_intel(tenant_id: str, events: list[NormalizedSiemEvent]) -> list[dict[str, Any]]:
    hits: list[dict[str, Any]] = []
    for ev in events:
        attrs = ev.attributes or {}
        candidates = [
            ev.src_ip,
            attrs.get("dest_ip"),
            attrs.get("sni"),
            attrs.get("dns_query"),
            attrs.get("ja3_hash"),
            attrs.get("sha256_after"),
        ]
        for ind in _THREAT_INTEL_STORE.match_candidates(tenant_id, candidates):
            hits.append(
                {
                    "indicator": ind.indicator,
                    "ioc_type": ind.ioc_type,
                    "source": ind.source,
                    "confidence": ind.confidence,
                    "tags": list(ind.tags),
                    "mitre_technique": ind.mitre_technique,
                    "event_type": ev.event_type,
                    "source_format": ev.source_format,
                }
            )
    return hits


def _claim_ephemeral_token(namespace: str, token_key: str, ttl_seconds: int) -> bool:
    """Return True if token_key was not yet seen within ttl_seconds; False if replayed."""
    now = time.time()
    full_key = f"{namespace}:{token_key}"
    with _SIEM_LOG_LOCK:
        if len(_INGEST_REPLAY_CACHE) > 10000:
            expired = [k for k, exp in _INGEST_REPLAY_CACHE.items() if exp <= now]
            for k in expired:
                _INGEST_REPLAY_CACHE.pop(k, None)
        exp = _INGEST_REPLAY_CACHE.get(full_key)
        if exp is not None and exp > now:
            return False
        _INGEST_REPLAY_CACHE[full_key] = now + ttl_seconds
        return True


def _verify_ingest_hmac_and_replay(
    *,
    tenant_id: str,
    key_id: str,
    key_digest: str,
    raw_body: bytes,
    x_timestamp: str | None,
    x_nonce: str | None,
    x_signature: str | None,
) -> None:
    """Verify optional/required HMAC-SHA256 request signature, timestamp window, and nonce."""
    require_signed = os.environ.get("PHANTOMNET_REQUIRE_SIGNED_INGEST", "false").lower() == "true"
    any_signed_header = any(v is not None for v in (x_timestamp, x_nonce, x_signature))
    if not require_signed and not any_signed_header:
        return
    if not (x_timestamp and x_nonce and x_signature):
        raise HTTPException(
            status_code=401,
            detail="Signed ingestion requires X-PhantomNet-Timestamp, X-PhantomNet-Nonce, and X-PhantomNet-Signature",
        )
    try:
        ts_val = float(x_timestamp.strip())
    except ValueError as exc:
        raise HTTPException(status_code=401, detail="Invalid X-PhantomNet-Timestamp") from exc
    if abs(time.time() - ts_val) > 300:
        raise HTTPException(status_code=401, detail="Ingestion timestamp outside 300s replay window")
    nonce_val = x_nonce.strip()
    if len(nonce_val) < 8 or not _claim_ephemeral_token(f"nonce:{tenant_id}:{key_id}", nonce_val, 600):
        raise HTTPException(status_code=401, detail="Ingestion nonce replay detected")
    signing_msg = f"{x_timestamp.strip()}.{nonce_val}.".encode("utf-8") + raw_body
    expected_sig = hmac.new(key_digest.encode("utf-8"), signing_msg, hashlib.sha256).hexdigest()
    provided_sig = x_signature.strip().removeprefix("sha256=")
    if not hmac.compare_digest(expected_sig, provided_sig):
        raise HTTPException(status_code=401, detail="Invalid ingestion HMAC signature")


def _ensure_siem_tables() -> None:
    global _SIEM_TABLE_READY
    if not _SIEM_TABLE_READY:
        SiemLogRow.__table__.create(bind=sync_engine, checkfirst=True)
        SiemRuleRow.__table__.create(bind=sync_engine, checkfirst=True)
        AgentInventoryRow.__table__.create(bind=sync_engine, checkfirst=True)
        IngestionApiKeyRow.__table__.create(bind=sync_engine, checkfirst=True)
        TenantUsageRow.__table__.create(bind=sync_engine, checkfirst=True)
        WebhookConnectorRow.__table__.create(bind=sync_engine, checkfirst=True)
        AuditChainBlockRow.__table__.create(bind=sync_engine, checkfirst=True)
        SegmentationPolicyRow.__table__.create(bind=sync_engine, checkfirst=True)
        RemediationActionRow.__table__.create(bind=sync_engine, checkfirst=True)
        NetworkTrafficSnapshotRow.__table__.create(bind=sync_engine, checkfirst=True)
        ServerIntegrationRow.__table__.create(bind=sync_engine, checkfirst=True)
        try:
            from sqlalchemy import text

            with sync_engine.begin() as conn:
                conn.execute(
                    text("ALTER TABLE agent_inventory ADD COLUMN IF NOT EXISTS listening_ports_json TEXT DEFAULT '[]'")
                )
                conn.execute(
                    text("ALTER TABLE network_traffic_snapshots ALTER COLUMN rx_bytes TYPE BIGINT")
                )
                conn.execute(
                    text("ALTER TABLE network_traffic_snapshots ALTER COLUMN tx_bytes TYPE BIGINT")
                )
        except Exception:
            pass
        _SIEM_TABLE_READY = True


def _upsert_agent_heartbeat(
    *,
    tenant_id: str,
    agent_id: str,
    hostname: str,
    os_family: str,
    agent_version: str,
    ip_address: str,
    status: str,
    listening_ports: list[int] | None = None,
    inbound_connections: int = 0,
    outbound_connections: int = 0,
    rx_bytes: int = 0,
    tx_bytes: int = 0,
    top_remote_ips: list[str] | None = None,
) -> dict[str, Any]:
    import json

    now = datetime.now(timezone.utc)
    ports = sorted({int(p) for p in (listening_ports or []) if 1 <= int(p) <= 65535})
    remote_ips = [str(ip).strip() for ip in (top_remote_ips or []) if str(ip).strip()][:10]
    record = {
        "tenant_id": tenant_id,
        "agent_id": agent_id.strip(),
        "hostname": hostname.strip(),
        "os_family": os_family.strip().lower(),
        "agent_version": agent_version.strip(),
        "ip_address": ip_address.strip(),
        "status": status.strip().lower(),
        "listening_ports": ports,
        "inbound_connections": int(inbound_connections or 0),
        "outbound_connections": int(outbound_connections or 0),
        "rx_bytes": int(rx_bytes or 0),
        "tx_bytes": int(tx_bytes or 0),
        "top_remote_ips": remote_ips,
        "last_seen": now.isoformat(),
    }
    snap = {
        "tenant_id": tenant_id,
        "agent_id": record["agent_id"],
        "hostname": record["hostname"],
        "inbound_connections": record["inbound_connections"],
        "outbound_connections": record["outbound_connections"],
        "rx_bytes": record["rx_bytes"],
        "tx_bytes": record["tx_bytes"],
        "top_remote_ips": remote_ips,
        "recorded_at": now.isoformat(),
    }
    with _SIEM_LOG_LOCK:
        _AGENT_INVENTORY[tenant_id][record["agent_id"]] = record
        _NETWORK_TRAFFIC_SNAPSHOTS[tenant_id].append(snap)
    try:
        _ensure_siem_tables()
        db = SessionLocal()
        try:
            existing = (
                db.query(AgentInventoryRow)
                .filter(AgentInventoryRow.tenant_id == tenant_id, AgentInventoryRow.agent_id == record["agent_id"])
                .first()
            )
            if existing:
                existing.hostname = record["hostname"]
                existing.os_family = record["os_family"]
                existing.agent_version = record["agent_version"]
                existing.ip_address = record["ip_address"]
                existing.status = record["status"]
                existing.listening_ports_json = json.dumps(ports)
                existing.last_seen = now
            else:
                db.add(
                    AgentInventoryRow(
                        tenant_id=tenant_id,
                        agent_id=record["agent_id"],
                        hostname=record["hostname"],
                        os_family=record["os_family"],
                        agent_version=record["agent_version"],
                        ip_address=record["ip_address"],
                        status=record["status"],
                        listening_ports_json=json.dumps(ports),
                        last_seen=now,
                    )
                )
            db.add(
                NetworkTrafficSnapshotRow(
                    tenant_id=tenant_id,
                    agent_id=record["agent_id"],
                    hostname=record["hostname"],
                    inbound_connections=record["inbound_connections"],
                    outbound_connections=record["outbound_connections"],
                    rx_bytes=record["rx_bytes"],
                    tx_bytes=record["tx_bytes"],
                    top_remote_ips_json=json.dumps(remote_ips),
                    recorded_at=now,
                )
            )
            db.commit()
        finally:
            db.close()
    except Exception:
        pass
    return record


def _get_tenant_rules(tenant_id: str) -> list[SiemRule]:
    custom: list[SiemRule] = []
    try:
        _ensure_siem_tables()
        db = SessionLocal()
        try:
            rows = (
                db.query(SiemRuleRow)
                .filter(SiemRuleRow.tenant_id == tenant_id, SiemRuleRow.enabled.is_(True))
                .all()
            )
            for r in rows:
                custom.append(
                    SiemRule(
                        rule_id=r.rule_id,
                        title=r.title,
                        severity=r.severity,
                        mitre_technique=r.mitre_technique,
                        field_equals=dict(r.field_equals or {}),
                        field_contains=dict(r.field_contains or {}),
                    )
                )
        finally:
            db.close()
    except Exception:
        custom = list(_CUSTOM_SIEM_RULES.get(tenant_id, {}).values())

    if not custom:
        custom = list(_CUSTOM_SIEM_RULES.get(tenant_id, {}).values())
    return list(DEFAULT_ENTERPRISE_RULES) + custom


def _persist_siem_events(events: list[NormalizedSiemEvent]) -> None:
    global _SIEM_TABLE_READY
    with _SIEM_LOG_LOCK:
        for ev in events:
            _SIEM_LOG_STORE[ev.tenant_id].appendleft(ev)
    try:
        if not _SIEM_TABLE_READY:
            SiemLogRow.__table__.create(bind=engine, checkfirst=True)
            _SIEM_TABLE_READY = True
        db = SessionLocal()
        try:
            for ev in events:
                db.add(
                    SiemLogRow(
                        tenant_id=ev.tenant_id,
                        source_format=ev.source_format,
                        event_type=ev.event_type,
                        severity=ev.severity,
                        timestamp=ev.timestamp,
                        src_ip=ev.src_ip,
                        actor=ev.actor,
                        action=ev.action,
                        message=ev.message,
                        attributes=ev.attributes,
                    )
                )
            db.commit()
        finally:
            db.close()
    except Exception:
        # In-memory store retains events when DB is unavailable (e.g., isolated unit tests).
        pass
    try:
        if _CLICKHOUSE_SINK.enabled and events:
            _CLICKHOUSE_SINK.write_events(events)
    except Exception:
        pass


def _query_siem_events(tenant_id: str, fmt_filter: str, sev_filter: str, needle: str, limit: int) -> list[dict[str, Any]]:
    global _SIEM_TABLE_READY
    try:
        if not _SIEM_TABLE_READY:
            SiemLogRow.__table__.create(bind=engine, checkfirst=True)
            _SIEM_TABLE_READY = True
        db = SessionLocal()
        try:
            query = db.query(SiemLogRow).filter(SiemLogRow.tenant_id == tenant_id)
            if fmt_filter != "all":
                query = query.filter(SiemLogRow.source_format == fmt_filter)
            if sev_filter != "all":
                query = query.filter(SiemLogRow.severity == sev_filter)
            rows = query.order_by(SiemLogRow.timestamp.desc(), SiemLogRow.id.desc()).limit(limit * 3).all()
            items = []
            for row in rows:
                if needle:
                    haystack = f"{row.event_type} {row.src_ip or ''} {row.actor or ''} {row.action or ''} {row.message}".lower()
                    if needle not in haystack:
                        continue
                items.append(
                    {
                        "source_format": row.source_format,
                        "event_type": row.event_type,
                        "severity": row.severity,
                        "timestamp": row.timestamp.isoformat(),
                        "src_ip": row.src_ip,
                        "actor": row.actor,
                        "action": row.action,
                        "message": row.message,
                    }
                )
                if len(items) >= limit:
                    break
            if items or not _SIEM_LOG_STORE.get(tenant_id):
                return items
        finally:
            db.close()
    except Exception:
        pass

    with _SIEM_LOG_LOCK:
        snapshot = list(_SIEM_LOG_STORE.get(tenant_id, ()))
    items = []
    for ev in snapshot:
        if fmt_filter != "all" and ev.source_format.lower() != fmt_filter:
            continue
        if sev_filter != "all" and ev.severity.lower() != sev_filter:
            continue
        if needle:
            haystack = f"{ev.event_type} {ev.src_ip or ''} {ev.actor or ''} {ev.action or ''} {ev.message}".lower()
            if needle not in haystack:
                continue
        items.append(
            {
                "source_format": ev.source_format,
                "event_type": ev.event_type,
                "severity": ev.severity,
                "timestamp": ev.timestamp.isoformat(),
                "src_ip": ev.src_ip,
                "actor": ev.actor,
                "action": ev.action,
                "message": ev.message,
            }
        )
        if len(items) >= limit:
            break
    return items


class FlowInput(BaseModel):
    src_ip: str
    dst_ip: str
    dst_port: int
    protocol: str = "TCP"
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    src_zone: str = "internal"
    dst_zone: str = "external"


class DnsInput(BaseModel):
    src_ip: str
    query_name: str
    record_type: str = "A"
    rcode: str = "NOERROR"


class SegmentationRuleInput(BaseModel):
    src_zone: str
    dst_zone: str
    allowed_ports: list[int] = Field(default_factory=list)


class NetworkAnalyzeRequest(BaseModel):
    flows: list[FlowInput] = Field(default_factory=list)
    dns_queries: list[DnsInput] = Field(default_factory=list)
    segmentation_rules: list[SegmentationRuleInput] = Field(default_factory=list)


class EndpointSpecInput(BaseModel):
    method: str
    path: str
    requires_auth: bool
    tenant_scoped: bool
    rate_limited: bool = True
    documented: bool = True


class AppSecAuditRequest(BaseModel):
    endpoints: list[EndpointSpecInput] = Field(default_factory=list)
    sample_target: str | None = None
    sample_payload: str | None = None
    sample_headers: dict[str, str] | None = None


class SiemEvaluateRequest(BaseModel):
    records: list[str | dict[str, Any]] = Field(default_factory=list)
    source_format: str = "auto"
    persist: bool = True


class TriageRequest(BaseModel):
    title: str
    severity: str = "high"
    mitre_technique: str = "T1071.001"
    src_ip: str | None = None
    ai_enabled: bool | None = None


class CloudResourceInput(BaseModel):
    provider: str = "aws"
    resource_type: str = "s3_bucket"
    resource_id: str
    public_access: bool = False
    encrypted: bool = True
    imdsv2_required: bool = True
    wildcard_admin: bool = False
    privileged_container: bool = False


class CloudPostureRequest(BaseModel):
    resources: list[CloudResourceInput] = Field(default_factory=list)


class ComplianceEvaluateRequest(BaseModel):
    framework: str = "soc2"
    mfa_enforced: bool = True
    hmac_audit_enabled: bool = True
    siem_retention_days: int = 90
    encryption_at_rest: bool = True
    tenant_isolation_verified: bool = True


class ThreatIocLookupRequest(BaseModel):
    indicator: str = Field(min_length=1, max_length=256)


class ForensicsVerifyRequest(BaseModel):
    artifact_name: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1, max_length=50000)
    expected_sha256: str | None = None


class AgentHeartbeatRequest(BaseModel):
    agent_id: str = Field(min_length=2, max_length=120)
    hostname: str = Field(min_length=1, max_length=200)
    os_family: str = "linux"
    agent_version: str = "4.0.0"
    ip_address: str = "127.0.0.1"
    status: str = "online"


class GraphEdgeInput(BaseModel):
    source: str = Field(min_length=1, max_length=120)
    target: str = Field(min_length=1, max_length=120)
    relation: str = "reachable"


class AttackGraphPathsRequest(BaseModel):
    source_node: str = Field(min_length=1, max_length=120)
    target_node: str = Field(min_length=1, max_length=120)
    edges: list[GraphEdgeInput] = Field(default_factory=list)


class SandboxAnalyzeRequest(BaseModel):
    artifact_name: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1, max_length=50000)


class IssueIngestionKeyRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)


class DependencyInput(BaseModel):
    ecosystem: str = "npm"
    name: str
    version: str = ""


class DependencyAuditRequest(BaseModel):
    dependencies: list[DependencyInput] = Field(default_factory=list)


class TlsSessionInput(BaseModel):
    src_ip: str
    dst_ip: str
    dst_port: int = 443
    ja3_hash: str = ""
    tls_version: str = "TLSv1.3"
    sni: str = ""
    self_signed: bool = False


class PortProbeInput(BaseModel):
    src_ip: str
    dst_ip: str
    dst_port: int


class TlsScanRequest(BaseModel):
    tls_sessions: list[TlsSessionInput] = Field(default_factory=list)
    port_probes: list[PortProbeInput] = Field(default_factory=list)


class WebhookVerifyRequest(BaseModel):
    secret: str = Field(min_length=4, max_length=256)
    payload: str
    timestamp: int
    signature: str


class WebhookRegisterRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    provider: str = "slack"  # slack | pagerduty | teams | custom_webhook
    url: str = Field(min_length=10, max_length=500)
    signing_secret: str = Field(min_length=8, max_length=256)


class BlockchainAnchorRequest(BaseModel):
    artifact_id: str = Field(min_length=1, max_length=120)
    payload_sha256: str = Field(min_length=64, max_length=64)
    category: str = "forensic_evidence"


class BasSimulateRequest(BaseModel):
    scenario_id: str = Field(min_length=3, max_length=64)
    target_scope: str = Field(default="lab-endpoint-01", min_length=3, max_length=120)
    authorized: bool = False


class RemediationProposeRequest(BaseModel):
    agent_id: str = Field(min_length=2, max_length=120)
    action_type: str = "flush_dns_cache"  # restart_shipper | rotate_ingest_key | quarantine_host | flush_dns_cache
    reason: str = Field(min_length=5, max_length=500)


class DeceptionEventInput(BaseModel):
    honeypot_id: str = Field(default="decoy-ssh-01", min_length=2, max_length=80)
    honeypot_type: str = Field(default="ssh", min_length=2, max_length=40)
    src_ip: str = Field(min_length=3, max_length=64)
    dst_port: int = Field(default=22, ge=1, le=65535)
    protocol: str = "TCP"
    event_type: str = "honeypot_interaction"
    payload: str = ""
    session_id: str = ""


def _load_tenant_segmentation_policies(tenant_id: str) -> list[dict[str, Any]]:
    import json

    items: list[dict[str, Any]] = []
    try:
        _ensure_siem_tables()
        db = SessionLocal()
        try:
            rows = (
                db.query(SegmentationPolicyRow)
                .filter(SegmentationPolicyRow.tenant_id == tenant_id)
                .order_by(SegmentationPolicyRow.id.asc())
                .all()
            )
            items = [
                {
                    "policy_id": r.policy_id,
                    "src_zone": r.src_zone,
                    "dst_zone": r.dst_zone,
                    "allowed_ports": json.loads(r.allowed_ports_json or "[]"),
                    "created_at": r.created_at.isoformat() if r.created_at else "",
                }
                for r in rows
            ]
        finally:
            db.close()
    except Exception:
        items = []
    if not items:
        with _SIEM_LOG_LOCK:
            items = list(_SEGMENTATION_POLICIES.get(tenant_id, {}).values())
    return items


class ServerIntegrationRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    hostname: str = Field(min_length=2, max_length=120)
    ip_address: str = Field(min_length=3, max_length=64)
    os_family: str = "linux"
    environment: str = "production"


@router.get("/network/traffic")
async def get_network_traffic_summary(
    limit: int = Query(default=30, ge=1, le=200),
    current_user=Depends(_enterprise_read_auth),
):
    """Return live inbound/outbound TCP connections and RX/TX byte telemetry across servers."""
    import json

    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    snapshots: list[dict[str, Any]] = []
    try:
        _ensure_siem_tables()
        db = SessionLocal()
        try:
            rows = (
                db.query(NetworkTrafficSnapshotRow)
                .filter(NetworkTrafficSnapshotRow.tenant_id == tenant_id)
                .order_by(NetworkTrafficSnapshotRow.recorded_at.desc(), NetworkTrafficSnapshotRow.id.desc())
                .limit(limit)
                .all()
            )
            snapshots = [
                {
                    "agent_id": r.agent_id,
                    "hostname": r.hostname,
                    "inbound_connections": r.inbound_connections,
                    "outbound_connections": r.outbound_connections,
                    "rx_bytes": r.rx_bytes,
                    "tx_bytes": r.tx_bytes,
                    "top_remote_ips": json.loads(r.top_remote_ips_json or "[]"),
                    "recorded_at": r.recorded_at.isoformat() if r.recorded_at else "",
                }
                for r in reversed(rows)
            ]
        finally:
            db.close()
    except Exception:
        snapshots = []
    if not snapshots:
        with _SIEM_LOG_LOCK:
            snapshots = list(_NETWORK_TRAFFIC_SNAPSHOTS.get(tenant_id, ()))[-limit:]

    latest_by_agent: dict[str, dict[str, Any]] = {}
    for s in snapshots:
        latest_by_agent[s["agent_id"]] = s
    latest_list = list(latest_by_agent.values())

    series = [
        {
            "label": (s["recorded_at"][11:19] if len(s.get("recorded_at", "")) >= 19 else f"T{idx+1}"),
            "inbound": s["inbound_connections"],
            "outbound": s["outbound_connections"],
            "rx_mb": round(s["rx_bytes"] / (1024 * 1024), 2),
            "tx_mb": round(s["tx_bytes"] / (1024 * 1024), 2),
        }
        for idx, s in enumerate(snapshots)
    ]
    return {
        "tenant_id": tenant_id,
        "totals": {
            "inbound_connections": sum(s["inbound_connections"] for s in latest_list),
            "outbound_connections": sum(s["outbound_connections"] for s in latest_list),
            "rx_bytes": sum(s["rx_bytes"] for s in latest_list),
            "tx_bytes": sum(s["tx_bytes"] for s in latest_list),
            "reporting_servers": len(latest_list),
        },
        "series": series,
        "servers": latest_list,
    }


@router.get("/integrations/servers")
async def list_server_integrations(current_user=Depends(_enterprise_read_auth)):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    servers: list[dict[str, Any]] = []
    try:
        _ensure_siem_tables()
        db = SessionLocal()
        try:
            rows = (
                db.query(ServerIntegrationRow)
                .filter(ServerIntegrationRow.tenant_id == tenant_id)
                .order_by(ServerIntegrationRow.id.desc())
                .all()
            )
            servers = [
                {
                    "server_id": r.server_id,
                    "name": r.name,
                    "hostname": r.hostname,
                    "ip_address": r.ip_address,
                    "os_family": r.os_family,
                    "environment": r.environment,
                    "ingest_key_id": r.ingest_key_id,
                    "status": r.status,
                    "created_at": r.created_at.isoformat() if r.created_at else "",
                }
                for r in rows
            ]
        finally:
            db.close()
    except Exception:
        servers = []
    if not servers:
        with _SIEM_LOG_LOCK:
            servers = list(_SERVER_INTEGRATIONS.get(tenant_id, {}).values())
    return {"tenant_id": tenant_id, "servers": servers}


@router.post("/integrations/servers", status_code=201)
async def create_server_integration(
    payload: ServerIntegrationRequest,
    current_user=Depends(_enterprise_read_auth),
):
    """Enroll a server from the dashboard and issue a scoped ingestion key + shipper command."""
    import secrets

    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    rec, raw_token = _TENANT_METERING.issue_key(tenant_id=tenant_id, name=f"srv-{payload.hostname.strip()}")
    server_id = f"srv-{secrets.token_hex(6)}"
    record = {
        "server_id": server_id,
        "name": payload.name.strip(),
        "hostname": payload.hostname.strip(),
        "ip_address": payload.ip_address.strip(),
        "os_family": payload.os_family.strip().lower(),
        "environment": payload.environment.strip().lower(),
        "ingest_key_id": rec.key_id,
        "status": "enrolled",
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    try:
        _ensure_siem_tables()
        db = SessionLocal()
        try:
            db.add(
                IngestionApiKeyRow(
                    key_id=rec.key_id,
                    tenant_id=tenant_id,
                    name=rec.name,
                    key_prefix=rec.key_prefix,
                    key_digest=rec.key_digest,
                    revoked=False,
                )
            )
            db.add(
                ServerIntegrationRow(
                    server_id=server_id,
                    tenant_id=tenant_id,
                    name=record["name"],
                    hostname=record["hostname"],
                    ip_address=record["ip_address"],
                    os_family=record["os_family"],
                    environment=record["environment"],
                    ingest_key_id=rec.key_id,
                    status="enrolled",
                )
            )
            db.commit()
        finally:
            db.close()
    except Exception:
        pass
    with _SIEM_LOG_LOCK:
        _SERVER_INTEGRATIONS[tenant_id][server_id] = record

    install_command = (
        f"PHANTOMNET_GATEWAY_URL=https://phantomnet.3.27.169.179.nip.io "
        f"PHANTOMNET_TENANT_ID={tenant_id} "
        f"PHANTOMNET_INGEST_KEY={raw_token} "
        f"python3 -m phantomnet_agent.shipper"
    )
    return {"tenant_id": tenant_id, "server": record, "ingest_token": raw_token, "install_command": install_command}


@router.delete("/integrations/servers/{server_id}")
async def delete_server_integration(
    server_id: str,
    current_user=Depends(_enterprise_read_auth),
):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    removed = False
    try:
        _ensure_siem_tables()
        db = SessionLocal()
        try:
            row = (
                db.query(ServerIntegrationRow)
                .filter(
                    ServerIntegrationRow.tenant_id == tenant_id,
                    ServerIntegrationRow.server_id == server_id,
                )
                .first()
            )
            if row is not None:
                db.delete(row)
                db.commit()
                removed = True
        finally:
            db.close()
    except Exception:
        pass
    with _SIEM_LOG_LOCK:
        if _SERVER_INTEGRATIONS.get(tenant_id, {}).pop(server_id, None) is not None:
            removed = True
    if not removed:
        raise HTTPException(status_code=404, detail="Server integration not found")
    return {"tenant_id": tenant_id, "deleted": server_id}


@router.get("/network/policies")
async def list_segmentation_policies(current_user=Depends(_enterprise_read_auth)):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    return {"tenant_id": tenant_id, "policies": _load_tenant_segmentation_policies(tenant_id)}


@router.post("/network/policies", status_code=201)
async def create_segmentation_policy(
    payload: SegmentationRuleInput,
    current_user=Depends(_enterprise_read_auth),
):
    import json
    import secrets

    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    src_zone = payload.src_zone.strip().lower()
    dst_zone = payload.dst_zone.strip().lower()
    allowed_ports = sorted({int(p) for p in payload.allowed_ports if 1 <= int(p) <= 65535})
    policy_id = f"seg-{secrets.token_hex(6)}"
    record = {
        "policy_id": policy_id,
        "src_zone": src_zone,
        "dst_zone": dst_zone,
        "allowed_ports": allowed_ports,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    try:
        _ensure_siem_tables()
        db = SessionLocal()
        try:
            existing = (
                db.query(SegmentationPolicyRow)
                .filter(
                    SegmentationPolicyRow.tenant_id == tenant_id,
                    SegmentationPolicyRow.src_zone == src_zone,
                    SegmentationPolicyRow.dst_zone == dst_zone,
                )
                .first()
            )
            if existing is not None:
                existing.allowed_ports_json = json.dumps(allowed_ports)
                record["policy_id"] = existing.policy_id
            else:
                db.add(
                    SegmentationPolicyRow(
                        policy_id=policy_id,
                        tenant_id=tenant_id,
                        src_zone=src_zone,
                        dst_zone=dst_zone,
                        allowed_ports_json=json.dumps(allowed_ports),
                    )
                )
            db.commit()
        finally:
            db.close()
    except Exception:
        pass
    with _SIEM_LOG_LOCK:
        _SEGMENTATION_POLICIES[tenant_id][f"{src_zone}->{dst_zone}"] = record
    return {"tenant_id": tenant_id, "policy": record}


@router.delete("/network/policies/{policy_id}")
async def delete_segmentation_policy(
    policy_id: str,
    current_user=Depends(_enterprise_read_auth),
):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    removed = False
    try:
        _ensure_siem_tables()
        db = SessionLocal()
        try:
            row = (
                db.query(SegmentationPolicyRow)
                .filter(
                    SegmentationPolicyRow.tenant_id == tenant_id,
                    SegmentationPolicyRow.policy_id == policy_id,
                )
                .first()
            )
            if row is not None:
                db.delete(row)
                db.commit()
                removed = True
        finally:
            db.close()
    except Exception:
        pass
    with _SIEM_LOG_LOCK:
        zone_map = _SEGMENTATION_POLICIES.get(tenant_id, {})
        for key in [k for k, v in zone_map.items() if v.get("policy_id") == policy_id]:
            zone_map.pop(key, None)
            removed = True
    if not removed:
        raise HTTPException(status_code=404, detail="Segmentation policy not found")
    return {"tenant_id": tenant_id, "deleted": policy_id}


@router.post("/network/analyze")
async def analyze_network_telemetry(
    payload: NetworkAnalyzeRequest,
    current_user=Depends(_enterprise_read_auth),
):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    saved_rules = _load_tenant_segmentation_policies(tenant_id) if not payload.segmentation_rules else []
    rules = [
        SegmentationRule(src_zone=r.src_zone, dst_zone=r.dst_zone, allowed_ports=frozenset(r.allowed_ports))
        for r in payload.segmentation_rules
    ] + [
        SegmentationRule(src_zone=r["src_zone"], dst_zone=r["dst_zone"], allowed_ports=frozenset(r["allowed_ports"]))
        for r in saved_rules
    ]
    analyzer = NetworkTelemetryAnalyzer(segmentation_rules=rules)
    flows = [
        FlowRecord(
            tenant_id=tenant_id,
            src_ip=f.src_ip,
            dst_ip=f.dst_ip,
            dst_port=f.dst_port,
            protocol=f.protocol,
            timestamp=f.timestamp,
            src_zone=f.src_zone,
            dst_zone=f.dst_zone,
        )
        for f in payload.flows
    ]
    dns_queries = [
        DnsQueryRecord(
            tenant_id=tenant_id,
            src_ip=q.src_ip,
            query_name=q.query_name,
            record_type=q.record_type,
            rcode=q.rcode,
        )
        for q in payload.dns_queries
    ]
    findings = (
        analyzer.detect_c2_beaconing(flows)
        + analyzer.detect_dns_tunneling(dns_queries)
        + analyzer.detect_segmentation_violations(flows)
    )
    _TENANT_METERING.record_usage(tenant_id=tenant_id, metric="network_flows_analyzed", amount=len(flows))
    _TENANT_METERING.record_usage(tenant_id=tenant_id, metric="dns_queries_analyzed", amount=len(dns_queries))
    _persist_usage(tenant_id, "network_flows_analyzed", len(flows))
    _persist_usage(tenant_id, "dns_queries_analyzed", len(dns_queries))
    return {
        "tenant_id": tenant_id,
        "finding_count": len(findings),
        "findings": [asdict(f) for f in findings],
    }


@router.post("/appsec/posture")
async def evaluate_appsec_posture(
    payload: AppSecAuditRequest,
    current_user=Depends(_enterprise_read_auth),
):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    engine = AppSecPostureEngine()
    report = engine.audit_endpoints(
        [
            ApiEndpointSpec(
                method=ep.method,
                path=ep.path,
                requires_auth=ep.requires_auth,
                tenant_scoped=ep.tenant_scoped,
                rate_limited=ep.rate_limited,
                documented=ep.documented,
            )
            for ep in payload.endpoints
        ]
    )
    payload_findings = []
    if payload.sample_payload is not None:
        payload_findings = engine.inspect_payload(
            target=payload.sample_target or "POST /unknown",
            payload=payload.sample_payload,
            headers=payload.sample_headers,
        )
    return {
        "tenant_id": tenant_id,
        "score": report.score,
        "grade": report.grade,
        "total_endpoints": report.total_endpoints,
        "endpoint_findings": [asdict(f) for f in report.findings],
        "payload_findings": [asdict(f) for f in payload_findings],
    }


@router.post("/siem/evaluate")
async def evaluate_siem_logs(
    payload: SiemEvaluateRequest,
    current_user=Depends(_enterprise_read_auth),
):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    events = [
        normalize_log_record(tenant_id=tenant_id, raw=rec, source_format=payload.source_format)
        for rec in payload.records
    ]
    if payload.persist and events:
        _persist_siem_events(events)
        for ev in events:
            if ev.event_type == "agent_heartbeat" and ev.attributes.get("agent_id"):
                _upsert_agent_heartbeat(
                    tenant_id=tenant_id,
                    agent_id=str(ev.attributes.get("agent_id")),
                    hostname=str(ev.attributes.get("hostname", "unknown")),
                    os_family=str(ev.attributes.get("os_family", "linux")),
                    agent_version=str(ev.attributes.get("agent_version", "4.0.0")),
                    ip_address=str(ev.attributes.get("ip_address", "127.0.0.1")),
                    status=str(ev.attributes.get("status", "online")),
                    listening_ports=ev.attributes.get("listening_ports") or [],
                    inbound_connections=int(ev.attributes.get("inbound_connections", 0) or 0),
                    outbound_connections=int(ev.attributes.get("outbound_connections", 0) or 0),
                    rx_bytes=int(ev.attributes.get("rx_bytes", 0) or 0),
                    tx_bytes=int(ev.attributes.get("tx_bytes", 0) or 0),
                    top_remote_ips=ev.attributes.get("top_remote_ips") or [],
                )
    _TENANT_METERING.record_usage(tenant_id=tenant_id, metric="siem_events_ingested", amount=len(events))
    _persist_usage(tenant_id, "siem_events_ingested", len(events))
    detections = SiemRuleEngine(rules=_get_tenant_rules(tenant_id)).evaluate(events)
    correlations = _run_correlation_for_tenant(tenant_id, events)
    threat_intel_hits = _enrich_events_with_threat_intel(tenant_id, events)
    dispatched = _dispatch_detection_webhooks(tenant_id, detections)
    if payload.persist and any(str(getattr(d, "severity", "")).lower() == "critical" for d in detections):
        import hashlib
        import json

        crit_summary = json.dumps(
            [{"rule_id": d.rule_id, "title": d.title, "mitre": d.mitre_technique} for d in detections if str(getattr(d, "severity", "")).lower() == "critical"],
            sort_keys=True,
        )
        _anchor_audit_block(
            tenant_id=tenant_id,
            artifact_id=f"siem-critical-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}",
            payload_sha256=hashlib.sha256(crit_summary.encode("utf-8")).hexdigest(),
            category="siem_critical_detection",
        )
    return {
        "tenant_id": tenant_id,
        "ingested_count": len(events),
        "detection_count": len(detections),
        "correlation_count": len(correlations),
        "correlations": correlations,
        "threat_intel_hit_count": len(threat_intel_hits),
        "threat_intel_hits": threat_intel_hits,
        "webhook_dispatched_count": dispatched,
        "detections": [
            {
                "rule_id": d.rule_id,
                "title": d.title,
                "severity": d.severity,
                "mitre_technique": d.mitre_technique,
                "src_ip": d.event.src_ip,
                "actor": d.event.actor,
                "source_format": d.event.source_format,
            }
            for d in detections
        ],
    }


@router.get("/siem/correlations")
async def list_siem_correlations(current_user=Depends(_enterprise_read_auth)):
    """Return active cross-source correlated security incidents for the tenant."""
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    with _SIEM_LOG_LOCK:
        items = list(_CORRELATED_INCIDENTS.get(tenant_id, []))
    return {
        "tenant_id": tenant_id,
        "correlation_count": len(items),
        "correlations": items,
    }


@router.get("/siem/analytics/schema")
async def get_clickhouse_analytics_schema(current_user=Depends(_enterprise_read_auth)):
    """Return the external ClickHouse MergeTree DDL schema and sink status."""
    return {
        "clickhouse_enabled": _CLICKHOUSE_SINK.enabled,
        "database": _CLICKHOUSE_SINK.database,
        "table": _CLICKHOUSE_SINK.table,
        "schema_sql": CLICKHOUSE_SCHEMA_SQL,
    }


class ExternalAnchorRequest(BaseModel):
    webhook_url: str | None = None
    signing_secret: str | None = None


class RetentionPruneRequest(BaseModel):
    retention_days: int = Field(default=90, ge=1, le=3650)


@router.post("/blockchain/anchor/external")
async def anchor_audit_chain_externally(
    payload: ExternalAnchorRequest,
    current_user=Depends(_enterprise_read_auth),
):
    """Export and optionally deliver an HMAC-signed audit-chain tip receipt to an external notarization endpoint."""
    import json

    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    target_url = (payload.webhook_url or os.environ.get("PHANTOMNET_AUDIT_ANCHOR_URL", "")).strip() or None
    if target_url:
        ok_url, reason = validate_outbound_webhook_url(target_url)
        if not ok_url:
            raise HTTPException(status_code=400, detail=f"Blocked external anchor URL: {reason}")

    chain: list[dict[str, Any]] = []
    try:
        _ensure_siem_tables()
        db = SessionLocal()
        try:
            rows = (
                db.query(AuditChainBlockRow)
                .filter(AuditChainBlockRow.tenant_id == tenant_id)
                .order_by(AuditChainBlockRow.block_index.asc())
                .all()
            )
            chain = [
                {
                    "index": r.block_index,
                    "block_hash": r.block_hash,
                    "timestamp": r.timestamp,
                }
                for r in rows
            ]
        finally:
            db.close()
    except Exception:
        chain = []
    if not chain:
        with _SIEM_LOG_LOCK:
            chain = list(_AUDIT_CHAIN_BLOCKS.get(tenant_id, ()))

    tip = chain[-1] if chain else {"index": 0, "block_hash": "0" * 64, "timestamp": datetime.now(timezone.utc).isoformat()}
    secret = payload.signing_secret or os.environ.get("PHANTOMNET_AUDIT_ANCHOR_SECRET", "phantomnet-external-anchor")
    receipt = {
        "tenant_id": tenant_id,
        "chain_length": len(chain),
        "tip_index": tip.get("index", 0),
        "tip_block_hash": tip.get("block_hash", "0" * 64),
        "anchored_at": datetime.now(timezone.utc).isoformat(),
    }
    receipt["receipt_hmac_sha256"] = hmac.new(
        secret.encode("utf-8"),
        json.dumps(receipt, sort_keys=True).encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()

    delivery = None
    if target_url:
        delivery = deliver_signed_webhook(url=target_url, payload=receipt, signing_secret=secret)
    return {
        "tenant_id": tenant_id,
        "externally_delivered": bool(delivery and delivery.get("delivered")),
        "receipt": receipt,
        "delivery": delivery,
    }


@router.post("/siem/retention/prune")
async def prune_siem_retention(
    payload: RetentionPruneRequest,
    current_user=Depends(_enterprise_read_auth),
):
    """Prune SIEM log events older than retention_days for the tenant and record an audit block."""
    import json

    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    cutoff = datetime.now(timezone.utc) - timedelta(days=payload.retention_days)
    deleted_db = 0
    try:
        _ensure_siem_tables()
        db = SessionLocal()
        try:
            deleted_db = (
                db.query(SiemLogRow)
                .filter(SiemLogRow.tenant_id == tenant_id, SiemLogRow.timestamp < cutoff)
                .delete(synchronize_session=False)
            )
            db.commit()
        finally:
            db.close()
    except Exception:
        deleted_db = 0

    deleted_mem = 0
    with _SIEM_LOG_LOCK:
        dq = _SIEM_LOG_STORE.get(tenant_id)
        if dq:
            kept = [ev for ev in dq if ev.timestamp >= cutoff]
            deleted_mem = len(dq) - len(kept)
            dq.clear()
            dq.extend(kept)

    total_deleted = max(int(deleted_db or 0), deleted_mem)
    summary_sha = hashlib.sha256(
        json.dumps({"tenant_id": tenant_id, "retention_days": payload.retention_days, "deleted": total_deleted}, sort_keys=True).encode("utf-8")
    ).hexdigest()
    audit_block = _anchor_audit_block(
        tenant_id=tenant_id,
        artifact_id=f"retention-prune-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}",
        payload_sha256=summary_sha,
        category="siem_retention_prune",
    )
    return {
        "tenant_id": tenant_id,
        "retention_days": payload.retention_days,
        "cutoff": cutoff.isoformat(),
        "deleted_count": total_deleted,
        "audit_block": audit_block,
    }


class SoarPlaybookExecuteRequest(BaseModel):
    target: str = Field(min_length=1, max_length=128)
    provider: str = Field(default="jira", min_length=2, max_length=32)
    webhook_url: str | None = None
    signing_secret: str | None = None
    evidence: dict[str, Any] = Field(default_factory=dict)
    dry_run: bool = False


@router.get("/soar/playbooks")
async def list_soar_playbooks(current_user=Depends(_enterprise_read_auth)):
    """List declarative approval-bound SOAR playbooks."""
    return {
        "playbooks": [
            {
                "playbook_id": pb.playbook_id,
                "name": pb.name,
                "description": pb.description,
                "recommended_action": pb.recommended_action,
                "trigger_rule_ids": list(pb.trigger_rule_ids),
                "trigger_correlation_ids": list(pb.trigger_correlation_ids),
                "requires_human_approval": pb.requires_human_approval,
                "steps": list(pb.steps),
            }
            for pb in DEFAULT_SOAR_PLAYBOOKS.values()
        ]
    }


@router.post("/soar/playbooks/{playbook_id}/execute", status_code=201)
async def execute_soar_playbook(
    playbook_id: str,
    payload: SoarPlaybookExecuteRequest,
    current_user=Depends(_enterprise_read_auth),
):
    """Execute a governed SOAR playbook: validates SSRF, queues approval-bound remediation, and anchors audit."""
    import secrets

    pb = DEFAULT_SOAR_PLAYBOOKS.get(playbook_id)
    if not pb:
        raise HTTPException(status_code=404, detail="SOAR playbook not found")
    if payload.webhook_url:
        ok_url, reason = validate_outbound_webhook_url(payload.webhook_url)
        if not ok_url:
            raise HTTPException(status_code=400, detail=f"Blocked webhook URL: {reason}")

    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    operator = str(getattr(current_user, "username", None) or "operator")
    action_id = "dry-run"
    if not payload.dry_run:
        action_id = f"rem-{secrets.token_hex(6)}"
        record = {
            "action_id": action_id,
            "tenant_id": tenant_id,
            "agent_id": payload.target.strip(),
            "action_type": pb.recommended_action,
            "reason": f"SOAR playbook {pb.playbook_id} triggered",
            "status": "pending_approval",
            "requested_by": operator,
            "approved_by": None,
            "audit_block_hash": None,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        try:
            _ensure_siem_tables()
            db = SessionLocal()
            try:
                db.add(
                    RemediationActionRow(
                        action_id=action_id,
                        tenant_id=tenant_id,
                        agent_id=record["agent_id"],
                        action_type=pb.recommended_action,
                        reason=record["reason"],
                        status="pending_approval",
                        requested_by=operator,
                    )
                )
                db.commit()
            finally:
                db.close()
        except Exception:
            pass
        with _SIEM_LOG_LOCK:
            _REMEDIATION_ACTIONS[tenant_id][action_id] = record

    ticket = build_soar_ticket_payload(
        tenant_id=tenant_id,
        playbook=pb,
        target=payload.target.strip(),
        provider=payload.provider.strip().lower(),
        evidence=payload.evidence,
        remediation_action_id=action_id,
    )
    delivery: dict[str, Any] | None = None
    if payload.webhook_url and not payload.dry_run:
        delivery = deliver_signed_webhook(
            url=payload.webhook_url,
            payload=ticket,
            signing_secret=payload.signing_secret or "phantomnet-soar-secret",
        )
    audit_block: dict[str, Any] | None = None
    if not payload.dry_run:
        audit_block = _anchor_audit_block(
            tenant_id=tenant_id,
            artifact_id=ticket["execution_id"],
            payload_sha256=ticket["payload_sha256"],
            category="soar_playbook_execution",
        )
        with _SIEM_LOG_LOCK:
            _SOAR_EXECUTIONS[tenant_id].append(ticket)
    return {
        "tenant_id": tenant_id,
        "dry_run": payload.dry_run,
        "remediation_action_id": action_id,
        "requires_human_approval": pb.requires_human_approval,
        "execution": ticket,
        "webhook_delivery": delivery,
        "audit_block": audit_block,
    }


@router.get("/soar/executions")
async def list_soar_executions(current_user=Depends(_enterprise_read_auth)):
    """List tenant-scoped SOAR playbook execution records."""
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    with _SIEM_LOG_LOCK:
        items = list(_SOAR_EXECUTIONS.get(tenant_id, []))
    return {"tenant_id": tenant_id, "count": len(items), "executions": items}


@router.post("/threat-intel/feeds/misp")
async def ingest_misp_threat_feed(
    payload: dict[str, Any],
    current_user=Depends(_enterprise_read_auth),
):
    """Ingest MISP Event JSON attributes into the tenant's ThreatIntelStore."""
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    indicators = parse_misp_event_attributes(tenant_id, payload)
    count = _THREAT_INTEL_STORE.ingest(tenant_id, indicators)
    return {
        "tenant_id": tenant_id,
        "source": "misp",
        "ingested_count": count,
        "indicators": [
            {"indicator": i.indicator, "ioc_type": i.ioc_type, "confidence": i.confidence, "tags": list(i.tags)}
            for i in indicators
        ],
    }


@router.post("/threat-intel/feeds/stix")
async def ingest_stix_threat_feed(
    payload: dict[str, Any],
    source: str = Query(default="stix2"),
    current_user=Depends(_enterprise_read_auth),
):
    """Ingest a STIX 2.1 / TAXII 2.1 JSON bundle into the tenant's ThreatIntelStore."""
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    indicators = parse_stix2_bundle(tenant_id, payload, source=source)
    count = _THREAT_INTEL_STORE.ingest(tenant_id, indicators)
    return {
        "tenant_id": tenant_id,
        "source": source,
        "ingested_count": count,
        "indicators": [
            {"indicator": i.indicator, "ioc_type": i.ioc_type, "confidence": i.confidence, "tags": list(i.tags)}
            for i in indicators
        ],
    }


@router.get("/threat-intel/indicators")
async def list_threat_intel_indicators(
    source: str | None = Query(default=None),
    current_user=Depends(_enterprise_read_auth),
):
    """List ingested MISP / STIX / TAXII indicators for the authenticated tenant."""
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    items = _THREAT_INTEL_STORE.list_indicators(tenant_id, source=source)
    return {
        "tenant_id": tenant_id,
        "count": len(items),
        "indicators": [
            {
                "indicator": i.indicator,
                "ioc_type": i.ioc_type,
                "source": i.source,
                "confidence": i.confidence,
                "tags": list(i.tags),
                "mitre_technique": i.mitre_technique,
                "ingested_at": i.ingested_at,
            }
            for i in items
        ],
    }


@router.post("/appsec/dependencies")
async def audit_enterprise_dependencies(
    payload: DependencyAuditRequest,
    current_user=Depends(_enterprise_read_auth),
):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    findings = audit_dependencies(
        [
            PackageDependency(ecosystem=d.ecosystem, name=d.name, version=d.version)
            for d in payload.dependencies
        ]
    )
    return {
        "tenant_id": tenant_id,
        "total_checked": len(payload.dependencies),
        "finding_count": len(findings),
        "findings": [asdict(f) for f in findings],
    }


@router.get("/posture/summary")
async def get_enterprise_posture_summary(current_user=Depends(_enterprise_read_auth)):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    siem_logs = _query_siem_events(tenant_id, "all", "all", "", 500)
    rules = _get_tenant_rules(tenant_id)
    keys = _TENANT_METERING.list_keys(tenant_id=tenant_id)
    usage = _TENANT_METERING.get_usage(tenant_id=tenant_id)
    with _SIEM_LOG_LOCK:
        agent_count = len(_AGENT_INVENTORY.get(tenant_id, {}))

    soc2 = evaluate_compliance_framework(framework="soc2")
    iso = evaluate_compliance_framework(framework="iso_27001")
    return {
        "tenant_id": tenant_id,
        "siem": {"recent_log_count": len(siem_logs), "active_rule_count": len(rules)},
        "agents": {"registered_count": agent_count},
        "metering": {"active_ingestion_keys": sum(1 for k in keys if not k.revoked), "usage": usage},
        "frameworks": {
            "soc2": {"score": soc2.score, "passed": soc2.passed_count, "total": soc2.total_controls},
            "iso_27001": {"score": iso.score, "passed": iso.passed_count, "total": iso.total_controls},
        },
    }


@router.post("/network/tls-scan")
async def analyze_tls_and_port_scans(
    payload: TlsScanRequest,
    current_user=Depends(_enterprise_read_auth),
):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    tls_findings = inspect_tls_sessions(
        [
            TlsSessionRecord(
                tenant_id=tenant_id,
                src_ip=s.src_ip,
                dst_ip=s.dst_ip,
                dst_port=s.dst_port,
                ja3_hash=s.ja3_hash,
                tls_version=s.tls_version,
                sni=s.sni,
                self_signed=s.self_signed,
            )
            for s in payload.tls_sessions
        ]
    )
    scan_findings = detect_port_scans(
        [
            PortProbeRecord(
                tenant_id=tenant_id,
                src_ip=p.src_ip,
                dst_ip=p.dst_ip,
                dst_port=p.dst_port,
            )
            for p in payload.port_probes
        ]
    )
    all_findings = tls_findings + scan_findings
    return {
        "tenant_id": tenant_id,
        "finding_count": len(all_findings),
        "findings": [asdict(f) for f in all_findings],
    }


@router.post("/security/webhook-verify")
async def verify_enterprise_webhook_hmac(
    payload: WebhookVerifyRequest,
    current_user=Depends(_enterprise_read_auth),
):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    valid = verify_webhook_signature(
        secret=payload.secret,
        payload_bytes=payload.payload.encode("utf-8"),
        timestamp=payload.timestamp,
        signature=payload.signature,
    )
    return {"tenant_id": tenant_id, "valid": valid}


@router.post("/integrations/webhooks", status_code=201)
async def register_enterprise_webhook(
    payload: WebhookRegisterRequest,
    current_user=Depends(_enterprise_read_auth),
):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    ok, reason = validate_outbound_webhook_url(payload.url)
    if not ok:
        raise HTTPException(status_code=400, detail=reason)

    import hashlib
    import secrets

    webhook_id = f"wh-{secrets.token_hex(6)}"
    secret_digest = hashlib.sha256(payload.signing_secret.encode("utf-8")).hexdigest()
    ts, sample_sig = sign_webhook_payload(secret=payload.signing_secret, payload_bytes=b'{"event":"ping"}')
    record = {
        "webhook_id": webhook_id,
        "tenant_id": tenant_id,
        "name": payload.name.strip(),
        "provider": payload.provider.strip().lower(),
        "url": payload.url.strip(),
        "secret_digest": secret_digest,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    with _SIEM_LOG_LOCK:
        _WEBHOOK_CONNECTORS[tenant_id][webhook_id] = record
    try:
        _ensure_siem_tables()
        db = SessionLocal()
        try:
            db.add(
                WebhookConnectorRow(
                    webhook_id=webhook_id,
                    tenant_id=tenant_id,
                    name=record["name"],
                    provider=record["provider"],
                    url=record["url"],
                    secret_digest=secret_digest,
                )
            )
            db.commit()
        finally:
            db.close()
    except Exception:
        pass
    return {
        "tenant_id": tenant_id,
        "webhook_id": webhook_id,
        "name": record["name"],
        "provider": record["provider"],
        "url": record["url"],
        "sample_timestamp": ts,
        "sample_signature": sample_sig,
    }


def _load_tenant_webhooks(tenant_id: str) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    try:
        _ensure_siem_tables()
        db = SessionLocal()
        try:
            rows = (
                db.query(WebhookConnectorRow)
                .filter(WebhookConnectorRow.tenant_id == tenant_id)
                .order_by(WebhookConnectorRow.id.asc())
                .all()
            )
            items = [
                {
                    "webhook_id": r.webhook_id,
                    "name": r.name,
                    "provider": r.provider,
                    "url": r.url,
                    "secret_digest": r.secret_digest,
                    "created_at": r.created_at.isoformat() if r.created_at else "",
                }
                for r in rows
            ]
        finally:
            db.close()
    except Exception:
        items = []
    if not items:
        with _SIEM_LOG_LOCK:
            items = list(_WEBHOOK_CONNECTORS.get(tenant_id, {}).values())
    return items


def _send_webhook_batch(connectors: list[dict[str, Any]], event_payload: dict[str, Any]) -> None:
    for conn in connectors:
        deliver_signed_webhook(
            url=conn["url"],
            secret_digest_or_key=conn["secret_digest"],
            provider=conn["provider"],
            event_payload={**event_payload, "webhook_id": conn["webhook_id"], "provider": conn["provider"]},
        )


def _dispatch_detection_webhooks(tenant_id: str, detections: list[Any]) -> int:
    high_sev = [d for d in detections if str(getattr(d, "severity", "")).lower() in {"high", "critical"}]
    if not high_sev:
        return 0
    connectors = _load_tenant_webhooks(tenant_id)
    if not connectors:
        return 0
    from threading import Thread

    payload = {
        "event": "phantomnet.siem.detection",
        "tenant_id": tenant_id,
        "detection_count": len(high_sev),
        "detections": [
            {
                "rule_id": d.rule_id,
                "title": d.title,
                "severity": d.severity,
                "mitre_technique": d.mitre_technique,
            }
            for d in high_sev[:10]
        ],
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    Thread(target=_send_webhook_batch, args=(connectors, payload), daemon=True).start()
    return len(connectors)


@router.get("/integrations/webhooks")
async def list_enterprise_webhooks(current_user=Depends(_enterprise_read_auth)):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    items = [
        {
            "webhook_id": w["webhook_id"],
            "name": w["name"],
            "provider": w["provider"],
            "url": w["url"],
            "created_at": w["created_at"],
        }
        for w in _load_tenant_webhooks(tenant_id)
    ]
    return {"tenant_id": tenant_id, "webhooks": items}


@router.delete("/integrations/webhooks/{webhook_id}")
async def delete_enterprise_webhook(
    webhook_id: str,
    current_user=Depends(_enterprise_read_auth),
):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    removed = False
    try:
        _ensure_siem_tables()
        db = SessionLocal()
        try:
            row = (
                db.query(WebhookConnectorRow)
                .filter(
                    WebhookConnectorRow.tenant_id == tenant_id,
                    WebhookConnectorRow.webhook_id == webhook_id,
                )
                .first()
            )
            if row is not None:
                db.delete(row)
                db.commit()
                removed = True
        finally:
            db.close()
    except Exception:
        pass
    with _SIEM_LOG_LOCK:
        if _WEBHOOK_CONNECTORS.get(tenant_id, {}).pop(webhook_id, None) is not None:
            removed = True
    if not removed:
        raise HTTPException(status_code=404, detail="Webhook integration not found")
    return {"tenant_id": tenant_id, "deleted": webhook_id}


@router.post("/integrations/webhooks/{webhook_id}/test")
async def test_enterprise_webhook(
    webhook_id: str,
    current_user=Depends(_enterprise_read_auth),
):
    """Send a signed SSRF-revalidated test event to a registered tenant webhook."""
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    target: dict[str, Any] | None = None
    try:
        _ensure_siem_tables()
        db = SessionLocal()
        try:
            row = (
                db.query(WebhookConnectorRow)
                .filter(
                    WebhookConnectorRow.tenant_id == tenant_id,
                    WebhookConnectorRow.webhook_id == webhook_id,
                )
                .first()
            )
            if row is not None:
                target = {
                    "webhook_id": row.webhook_id,
                    "name": row.name,
                    "provider": row.provider,
                    "url": row.url,
                    "secret_digest": row.secret_digest,
                }
        finally:
            db.close()
    except Exception:
        target = None
    if target is None:
        with _SIEM_LOG_LOCK:
            target = _WEBHOOK_CONNECTORS.get(tenant_id, {}).get(webhook_id)
    if target is None:
        raise HTTPException(status_code=404, detail="Webhook integration not found")

    result = deliver_signed_webhook(
        url=target["url"],
        secret_digest_or_key=target["secret_digest"],
        provider=target["provider"],
        event_payload={
            "event": "phantomnet.webhook.test",
            "tenant_id": tenant_id,
            "webhook_id": webhook_id,
            "provider": target["provider"],
            "timestamp": datetime.now(timezone.utc).isoformat(),
        },
    )
    return {"tenant_id": tenant_id, "webhook_id": webhook_id, **result}


def _anchor_audit_block(
    *,
    tenant_id: str,
    artifact_id: str,
    payload_sha256: str,
    category: str = "forensic_evidence",
) -> dict[str, Any]:
    """Append a hash-linked block to the tenant's immutable audit chain."""
    import hashlib
    import json

    with _SIEM_LOG_LOCK:
        chain = _AUDIT_CHAIN_BLOCKS[tenant_id]
        try:
            _ensure_siem_tables()
            db = SessionLocal()
            try:
                last_row = (
                    db.query(AuditChainBlockRow)
                    .filter(AuditChainBlockRow.tenant_id == tenant_id)
                    .order_by(AuditChainBlockRow.block_index.desc())
                    .first()
                )
            finally:
                db.close()
        except Exception:
            last_row = None

        if last_row is not None:
            prev_hash = last_row.block_hash
            index = last_row.block_index + 1
        else:
            prev_hash = chain[-1]["block_hash"] if chain else "0" * 64
            index = len(chain) + 1

        body = {
            "index": index,
            "tenant_id": tenant_id,
            "artifact_id": artifact_id.strip(),
            "payload_sha256": payload_sha256.strip().lower(),
            "category": category.strip(),
            "previous_hash": prev_hash,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        block_hash = hashlib.sha256(json.dumps(body, sort_keys=True).encode("utf-8")).hexdigest()
        block = {**body, "block_hash": block_hash}
        chain.append(block)
        try:
            _ensure_siem_tables()
            db = SessionLocal()
            try:
                db.add(
                    AuditChainBlockRow(
                        tenant_id=tenant_id,
                        block_index=index,
                        artifact_id=block["artifact_id"],
                        payload_sha256=block["payload_sha256"],
                        category=block["category"],
                        previous_hash=block["previous_hash"],
                        block_hash=block_hash,
                        timestamp=block["timestamp"],
                    )
                )
                db.commit()
            finally:
                db.close()
        except Exception:
            pass
    return block


@router.post("/blockchain/anchor", status_code=201)
async def anchor_tenant_audit_block(
    payload: BlockchainAnchorRequest,
    current_user=Depends(_enterprise_read_auth),
):
    """Anchor an evidence/audit SHA-256 digest onto the tenant's hash-linked audit chain."""
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    return _anchor_audit_block(
        tenant_id=tenant_id,
        artifact_id=payload.artifact_id,
        payload_sha256=payload.payload_sha256,
        category=payload.category,
    )


@router.get("/blockchain/chain")
async def get_tenant_audit_chain(current_user=Depends(_enterprise_read_auth)):
    import hashlib
    import json

    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    chain: list[dict[str, Any]] = []
    try:
        _ensure_siem_tables()
        db = SessionLocal()
        try:
            rows = (
                db.query(AuditChainBlockRow)
                .filter(AuditChainBlockRow.tenant_id == tenant_id)
                .order_by(AuditChainBlockRow.block_index.asc())
                .all()
            )
            chain = [
                {
                    "index": r.block_index,
                    "tenant_id": r.tenant_id,
                    "artifact_id": r.artifact_id,
                    "payload_sha256": r.payload_sha256,
                    "category": r.category,
                    "previous_hash": r.previous_hash,
                    "timestamp": r.timestamp,
                    "block_hash": r.block_hash,
                }
                for r in rows
            ]
        finally:
            db.close()
    except Exception:
        chain = []
    if not chain:
        with _SIEM_LOG_LOCK:
            chain = list(_AUDIT_CHAIN_BLOCKS.get(tenant_id, ()))
    tampered_blocks: list[int] = []
    for i, blk in enumerate(chain):
        expected_prev = chain[i - 1]["block_hash"] if i > 0 else "0" * 64
        body = {
            "index": blk["index"],
            "tenant_id": blk["tenant_id"],
            "artifact_id": blk["artifact_id"],
            "payload_sha256": blk["payload_sha256"],
            "category": blk["category"],
            "previous_hash": blk["previous_hash"],
            "timestamp": blk["timestamp"],
        }
        expected_hash = hashlib.sha256(json.dumps(body, sort_keys=True).encode("utf-8")).hexdigest()
        if blk["previous_hash"] != expected_prev or blk["block_hash"] != expected_hash:
            tampered_blocks.append(blk["index"])
    return {
        "tenant_id": tenant_id,
        "length": len(chain),
        "chain_valid": len(tampered_blocks) == 0,
        "tampered_blocks": tampered_blocks,
        "blocks": chain,
    }


def _is_safe_lab_target(target_scope: str) -> bool:
    t = target_scope.strip().lower()
    if t.startswith("lab-") or t.endswith(".test") or t.endswith(".invalid"):
        return True
    return t.startswith(("192.0.2.", "198.51.100.", "203.0.113."))


@router.get("/bas/scenarios")
async def list_bas_scenarios(current_user=Depends(_enterprise_read_auth)):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    return {"tenant_id": tenant_id, "scenarios": BASELINE_SCENARIOS}


@router.post("/bas/simulate")
async def run_governed_bas_simulation(
    payload: BasSimulateRequest,
    current_user=Depends(_enterprise_read_auth),
):
    """Run a non-destructive BAS telemetry fixture with explicit authorization and audit-chain anchoring."""
    import hashlib
    import json

    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    if not payload.authorized:
        raise HTTPException(status_code=400, detail="Explicit operator authorization is required before simulation.")
    if not _is_safe_lab_target(payload.target_scope):
        raise HTTPException(
            status_code=400,
            detail="Target scope blocked: only lab-* hostnames, .test/.invalid domains, or RFC 5737 test IPs are permitted.",
        )

    scenario = next((s for s in BASELINE_SCENARIOS if s["scenario_id"] == payload.scenario_id.strip()), None)
    if scenario is None:
        raise HTTPException(status_code=404, detail="Unknown BAS scenario_id")

    event_dict = {
        "event_type": scenario["event_type"],
        "severity": scenario["severity"],
        "target_scope": payload.target_scope.strip(),
        "scenario_id": scenario["scenario_id"],
        **scenario["payload"],
    }
    normalized = normalize_log_record(raw=event_dict, tenant_id=tenant_id)
    detections = SiemRuleEngine(rules=_get_tenant_rules(tenant_id)).evaluate([normalized])
    network_findings: list[dict[str, Any]] = []
    if scenario["event_type"] == "dns_query":
        analyzer = NetworkTelemetryAnalyzer()
        dns_findings = analyzer.detect_dns_tunneling(
            [
                DnsQueryRecord(
                    tenant_id=tenant_id,
                    src_ip="198.51.100.10",
                    query_name=str(scenario["payload"].get("query", "a8f3k7m2q9.example.test")),
                )
            ]
        )
        network_findings = [asdict(f) for f in dns_findings]

    evidence_payload = {
        "tenant_id": tenant_id,
        "scenario_id": scenario["scenario_id"],
        "target_scope": payload.target_scope.strip(),
        "detection_count": len(detections),
        "network_finding_count": len(network_findings),
    }
    audit_block = _anchor_audit_block(
        tenant_id=tenant_id,
        artifact_id=f"bas-{scenario['scenario_id']}",
        payload_sha256=hashlib.sha256(json.dumps(evidence_payload, sort_keys=True).encode("utf-8")).hexdigest(),
        category="bas_validation",
    )
    return {
        "tenant_id": tenant_id,
        "scenario": scenario,
        "target_scope": payload.target_scope.strip(),
        "detection_count": len(detections),
        "detections": [
            {
                "rule_id": d.rule_id,
                "title": d.title,
                "severity": d.severity,
                "mitre_technique": d.mitre_technique,
            }
            for d in detections
        ],
        "network_findings": network_findings,
        "audit_block": audit_block,
    }


_ALLOWED_REMEDIATION_TYPES = frozenset({"restart_shipper", "rotate_ingest_key", "quarantine_host", "flush_dns_cache"})


def _load_remediation_actions(tenant_id: str) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    try:
        _ensure_siem_tables()
        db = SessionLocal()
        try:
            rows = (
                db.query(RemediationActionRow)
                .filter(RemediationActionRow.tenant_id == tenant_id)
                .order_by(RemediationActionRow.id.desc())
                .limit(100)
                .all()
            )
            items = [
                {
                    "action_id": r.action_id,
                    "tenant_id": r.tenant_id,
                    "agent_id": r.agent_id,
                    "action_type": r.action_type,
                    "reason": r.reason,
                    "status": r.status,
                    "requested_by": r.requested_by,
                    "approved_by": r.approved_by,
                    "audit_block_hash": r.audit_block_hash,
                    "created_at": r.created_at.isoformat() if r.created_at else "",
                }
                for r in rows
            ]
        finally:
            db.close()
    except Exception:
        items = []
    if not items:
        with _SIEM_LOG_LOCK:
            items = list(_REMEDIATION_ACTIONS.get(tenant_id, {}).values())
    return items


@router.get("/remediation/actions")
async def list_remediation_actions(current_user=Depends(_enterprise_read_auth)):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    return {"tenant_id": tenant_id, "actions": _load_remediation_actions(tenant_id)}


@router.post("/remediation/actions", status_code=201)
async def propose_remediation_action(
    payload: RemediationProposeRequest,
    current_user=Depends(_enterprise_read_auth),
):
    import secrets

    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    action_type = payload.action_type.strip().lower()
    if action_type not in _ALLOWED_REMEDIATION_TYPES:
        raise HTTPException(status_code=400, detail=f"Unsupported remediation action_type: {action_type}")

    action_id = f"rem-{secrets.token_hex(6)}"
    requested_by = str(getattr(current_user, "username", None) or "operator")
    record = {
        "action_id": action_id,
        "tenant_id": tenant_id,
        "agent_id": payload.agent_id.strip(),
        "action_type": action_type,
        "reason": payload.reason.strip(),
        "status": "pending_approval",
        "requested_by": requested_by,
        "approved_by": None,
        "audit_block_hash": None,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    try:
        _ensure_siem_tables()
        db = SessionLocal()
        try:
            db.add(
                RemediationActionRow(
                    action_id=action_id,
                    tenant_id=tenant_id,
                    agent_id=record["agent_id"],
                    action_type=action_type,
                    reason=record["reason"],
                    status="pending_approval",
                    requested_by=requested_by,
                )
            )
            db.commit()
        finally:
            db.close()
    except Exception:
        pass
    with _SIEM_LOG_LOCK:
        _REMEDIATION_ACTIONS[tenant_id][action_id] = record
    return {"tenant_id": tenant_id, "action": record}


def _transition_remediation_action(
    *,
    tenant_id: str,
    action_id: str,
    target_status: str,
    operator: str,
    category: str,
) -> dict[str, Any]:
    import hashlib
    import json

    found: dict[str, Any] | None = None
    for item in _load_remediation_actions(tenant_id):
        if item["action_id"] == action_id:
            found = dict(item)
            break
    if found is None:
        raise HTTPException(status_code=404, detail="Remediation action not found")

    if target_status == "executed" and found["status"] != "pending_approval":
        raise HTTPException(status_code=409, detail=f"Action cannot be approved from status '{found['status']}'")
    if target_status == "rolled_back" and found["status"] != "executed":
        raise HTTPException(status_code=409, detail=f"Action cannot be rolled back from status '{found['status']}'")

    digest_payload = json.dumps(
        {"action_id": action_id, "agent_id": found["agent_id"], "action_type": found["action_type"], "status": target_status, "operator": operator},
        sort_keys=True,
    ).encode("utf-8")
    blk = _anchor_audit_block(
        tenant_id=tenant_id,
        artifact_id=action_id,
        payload_sha256=hashlib.sha256(digest_payload).hexdigest(),
        category=category,
    )
    found["status"] = target_status
    found["approved_by"] = operator
    found["audit_block_hash"] = blk["block_hash"]

    try:
        _ensure_siem_tables()
        db = SessionLocal()
        try:
            row = (
                db.query(RemediationActionRow)
                .filter(
                    RemediationActionRow.tenant_id == tenant_id,
                    RemediationActionRow.action_id == action_id,
                )
                .first()
            )
            if row is not None:
                row.status = target_status
                row.approved_by = operator
                row.audit_block_hash = blk["block_hash"]
                db.commit()
        finally:
            db.close()
    except Exception:
        pass
    with _SIEM_LOG_LOCK:
        _REMEDIATION_ACTIONS[tenant_id][action_id] = found
    return found


@router.post("/remediation/actions/{action_id}/approve")
async def approve_remediation_action(
    action_id: str,
    current_user=Depends(_enterprise_read_auth),
):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    operator = str(getattr(current_user, "username", None) or "operator")
    action = _transition_remediation_action(
        tenant_id=tenant_id,
        action_id=action_id,
        target_status="executed",
        operator=operator,
        category="endpoint_remediation",
    )
    return {"tenant_id": tenant_id, "action": action}


@router.post("/deception/ingest", status_code=201)
async def ingest_deception_event(
    payload: DeceptionEventInput,
    current_user=Depends(_enterprise_read_auth),
):
    """Normalize a honeypot/canary interaction, persist telemetry, and anchor forensic digest."""
    import hashlib
    import json
    import secrets

    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    raw = {
        "session_id": payload.session_id.strip() or f"hp-{secrets.token_hex(6)}",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "honeypot_id": payload.honeypot_id.strip(),
        "honeypot_type": payload.honeypot_type.strip().lower(),
        "src_ip": payload.src_ip.strip(),
        "dst_port": payload.dst_port,
        "protocol": payload.protocol.strip().upper(),
        "event_type": payload.event_type.strip(),
        "payload": payload.payload,
    }
    normalized_hp = normalize_honeypot_event(raw)
    siem_event = normalize_log_record(
        raw={
            "event_type": "honeypot_hit",
            "severity": "high",
            "src_ip": normalized_hp["source_ip"],
            "dst_port": normalized_hp["destination_port"],
            "honeypot_id": normalized_hp["honeypot_id"],
            "honeypot_type": normalized_hp["metadata"]["honeypot_type"],
            "message": f"Deception hit on {normalized_hp['honeypot_id']} ({normalized_hp['metadata']['honeypot_type']}:{normalized_hp['destination_port']}) from {normalized_hp['source_ip']}",
        },
        tenant_id=tenant_id,
        source_format="honeypot",
    )
    with _SIEM_LOG_LOCK:
        _SIEM_LOG_STORE[tenant_id].append(siem_event)
    _persist_siem_events([siem_event])
    _TENANT_METERING.record_usage(tenant_id=tenant_id, metric="deception_hits", amount=1)
    _persist_usage(tenant_id, "deception_hits", 1)

    detections = SiemRuleEngine(rules=_get_tenant_rules(tenant_id)).evaluate([siem_event])
    dispatched = _dispatch_detection_webhooks(tenant_id, detections)
    audit_block = _anchor_audit_block(
        tenant_id=tenant_id,
        artifact_id=f"decoy-{normalized_hp['event_id']}",
        payload_sha256=hashlib.sha256(json.dumps(normalized_hp, sort_keys=True).encode("utf-8")).hexdigest(),
        category="deception_canary",
    )
    return {
        "tenant_id": tenant_id,
        "event": normalized_hp,
        "detection_count": len(detections),
        "webhook_dispatched_count": dispatched,
        "audit_block": audit_block,
    }


@router.get("/deception/events")
async def list_deception_events(
    limit: int = Query(default=50, ge=1, le=200),
    current_user=Depends(_enterprise_read_auth),
):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    events = _query_siem_events(tenant_id, "honeypot", "all", "", limit)
    return {"tenant_id": tenant_id, "count": len(events), "events": events}


@router.get("/compliance/export")
async def export_signed_compliance_bundle(current_user=Depends(_enterprise_read_auth)):
    """Generate a SHA-256-hashed compliance & audit evidence bundle and anchor it on-chain."""
    import hashlib
    import json

    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    siem_logs = _query_siem_events(tenant_id, "all", "all", "", 500)
    rules = _get_tenant_rules(tenant_id)
    keys = _TENANT_METERING.list_keys(tenant_id=tenant_id)
    usage = _TENANT_METERING.get_usage(tenant_id=tenant_id)
    policies = _load_tenant_segmentation_policies(tenant_id)
    webhooks = _load_tenant_webhooks(tenant_id)
    remediations = _load_remediation_actions(tenant_id)
    chain_resp = await get_tenant_audit_chain(current_user=current_user)

    soc2 = evaluate_compliance_framework(framework="soc2")
    iso = evaluate_compliance_framework(framework="iso_27001")

    bundle = {
        "tenant_id": tenant_id,
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "siem": {"recent_log_count": len(siem_logs), "active_rule_count": len(rules)},
        "metering": {"active_ingestion_keys": sum(1 for k in keys if not k.revoked), "usage": usage},
        "controls": {
            "segmentation_policies": len(policies),
            "webhook_connectors": len(webhooks),
            "remediation_actions": len(remediations),
        },
        "audit_chain": {
            "length": chain_resp["length"],
            "chain_valid": chain_resp["chain_valid"],
            "tampered_blocks": chain_resp["tampered_blocks"],
        },
        "frameworks": {
            "soc2": {"score": soc2.score, "passed": soc2.passed_count, "total": soc2.total_controls},
            "iso_27001": {"score": iso.score, "passed": iso.passed_count, "total": iso.total_controls},
        },
    }
    bundle_sha256 = hashlib.sha256(json.dumps(bundle, sort_keys=True).encode("utf-8")).hexdigest()
    audit_block = _anchor_audit_block(
        tenant_id=tenant_id,
        artifact_id=f"compliance-export-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}",
        payload_sha256=bundle_sha256,
        category="compliance_audit_export",
    )
    return {"bundle": bundle, "bundle_sha256": bundle_sha256, "audit_block": audit_block}


@router.post("/remediation/actions/{action_id}/rollback")
async def rollback_remediation_action(
    action_id: str,
    current_user=Depends(_enterprise_read_auth),
):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    operator = str(getattr(current_user, "username", None) or "operator")
    action = _transition_remediation_action(
        tenant_id=tenant_id,
        action_id=action_id,
        target_status="rolled_back",
        operator=operator,
        category="remediation_rollback",
    )
    return {"tenant_id": tenant_id, "action": action}


@router.post("/deception/ingest", status_code=201)
async def ingest_deception_event(
    payload: DeceptionEventInput,
    current_user=Depends(_enterprise_read_auth),
):
    """Normalize a honeypot/canary interaction, persist telemetry, and anchor forensic digest."""
    import hashlib
    import json
    import secrets

    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    raw = {
        "session_id": payload.session_id.strip() or f"hp-{secrets.token_hex(6)}",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "honeypot_id": payload.honeypot_id.strip(),
        "honeypot_type": payload.honeypot_type.strip().lower(),
        "src_ip": payload.src_ip.strip(),
        "dst_port": payload.dst_port,
        "protocol": payload.protocol.strip().upper(),
        "event_type": payload.event_type.strip(),
        "payload": payload.payload,
    }
    normalized_hp = normalize_honeypot_event(raw)
    siem_event = normalize_log_record(
        raw={
            "event_type": "honeypot_hit",
            "severity": "high",
            "src_ip": normalized_hp["source_ip"],
            "dst_port": normalized_hp["destination_port"],
            "honeypot_id": normalized_hp["honeypot_id"],
            "honeypot_type": normalized_hp["metadata"]["honeypot_type"],
            "message": f"Deception hit on {normalized_hp['honeypot_id']} ({normalized_hp['metadata']['honeypot_type']}:{normalized_hp['destination_port']}) from {normalized_hp['source_ip']}",
        },
        tenant_id=tenant_id,
        source_format="honeypot",
    )
    with _SIEM_LOG_LOCK:
        _SIEM_LOG_STORE[tenant_id].append(siem_event)
    _persist_siem_events([siem_event])
    _TENANT_METERING.record_usage(tenant_id=tenant_id, metric="deception_hits", amount=1)
    _persist_usage(tenant_id, "deception_hits", 1)

    detections = SiemRuleEngine(rules=_get_tenant_rules(tenant_id)).evaluate([siem_event])
    dispatched = _dispatch_detection_webhooks(tenant_id, detections)
    audit_block = _anchor_audit_block(
        tenant_id=tenant_id,
        artifact_id=f"decoy-{normalized_hp['event_id']}",
        payload_sha256=hashlib.sha256(json.dumps(normalized_hp, sort_keys=True).encode("utf-8")).hexdigest(),
        category="deception_canary",
    )
    return {
        "tenant_id": tenant_id,
        "event": normalized_hp,
        "detection_count": len(detections),
        "webhook_dispatched_count": dispatched,
        "audit_block": audit_block,
    }


@router.get("/deception/events")
async def list_deception_events(
    limit: int = Query(default=50, ge=1, le=200),
    current_user=Depends(_enterprise_read_auth),
):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    events = _query_siem_events(tenant_id, "honeypot", "all", "", limit)
    return {"tenant_id": tenant_id, "count": len(events), "events": events}


@router.get("/compliance/export")
async def export_signed_compliance_bundle(current_user=Depends(_enterprise_read_auth)):
    """Generate a SHA-256-hashed compliance & audit evidence bundle and anchor it on-chain."""
    import hashlib
    import json

    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    siem_logs = _query_siem_events(tenant_id, "all", "all", "", 500)
    rules = _get_tenant_rules(tenant_id)
    keys = _TENANT_METERING.list_keys(tenant_id=tenant_id)
    usage = _TENANT_METERING.get_usage(tenant_id=tenant_id)
    policies = _load_tenant_segmentation_policies(tenant_id)
    webhooks = _load_tenant_webhooks(tenant_id)
    remediations = _load_remediation_actions(tenant_id)
    chain_resp = await get_tenant_audit_chain(current_user=current_user)

    soc2 = evaluate_compliance_framework(framework="soc2")
    iso = evaluate_compliance_framework(framework="iso_27001")

    bundle = {
        "tenant_id": tenant_id,
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "siem": {"recent_log_count": len(siem_logs), "active_rule_count": len(rules)},
        "metering": {"active_ingestion_keys": sum(1 for k in keys if not k.revoked), "usage": usage},
        "controls": {
            "segmentation_policies": len(policies),
            "webhook_connectors": len(webhooks),
            "remediation_actions": len(remediations),
        },
        "audit_chain": {
            "length": chain_resp["length"],
            "chain_valid": chain_resp["chain_valid"],
            "tampered_blocks": chain_resp["tampered_blocks"],
        },
        "frameworks": {
            "soc2": {"score": soc2.score, "passed": soc2.passed_count, "total": soc2.total_controls},
            "iso_27001": {"score": iso.score, "passed": iso.passed_count, "total": iso.total_controls},
        },
    }
    bundle_sha256 = hashlib.sha256(json.dumps(bundle, sort_keys=True).encode("utf-8")).hexdigest()
    audit_block = _anchor_audit_block(
        tenant_id=tenant_id,
        artifact_id=f"compliance-export-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}",
        payload_sha256=bundle_sha256,
        category="compliance_audit_export",
    )
    return {"bundle": bundle, "bundle_sha256": bundle_sha256, "audit_block": audit_block}


@router.get("/siem/logs")
async def query_siem_logs(
    q: str = Query(default="", max_length=200),
    source_format: str = Query(default="all"),
    severity: str = Query(default="all"),
    limit: int = Query(default=100, ge=1, le=500),
    current_user=Depends(_enterprise_read_auth),
):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    items = _query_siem_events(
        tenant_id,
        source_format.strip().lower(),
        severity.strip().lower(),
        q.strip().lower(),
        limit,
    )
    return {
        "tenant_id": tenant_id,
        "total_matching": len(items),
        "items": items,
    }


class CreateSiemRuleRequest(BaseModel):
    rule_id: str = Field(min_length=3, max_length=80)
    title: str = Field(min_length=3, max_length=200)
    severity: str = "high"
    mitre_technique: str = "T1059"
    field_equals: dict[str, str] = Field(default_factory=dict)
    field_contains: dict[str, str] = Field(default_factory=dict)


@router.get("/siem/rules")
async def list_siem_rules(current_user=Depends(_enterprise_read_auth)):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    rules = _get_tenant_rules(tenant_id)
    default_ids = {r.rule_id for r in DEFAULT_ENTERPRISE_RULES}
    return {
        "tenant_id": tenant_id,
        "rules": [
            {
                "rule_id": r.rule_id,
                "title": r.title,
                "severity": r.severity,
                "mitre_technique": r.mitre_technique,
                "custom": r.rule_id not in default_ids,
            }
            for r in rules
        ],
    }


@router.post("/siem/rules", status_code=201)
async def create_siem_rule(
    payload: CreateSiemRuleRequest,
    current_user=Depends(_enterprise_read_auth),
):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    rule = SiemRule(
        rule_id=payload.rule_id.strip(),
        title=payload.title.strip(),
        severity=payload.severity.strip().lower(),
        mitre_technique=payload.mitre_technique.strip(),
        field_equals=dict(payload.field_equals),
        field_contains=dict(payload.field_contains),
    )
    with _SIEM_LOG_LOCK:
        _CUSTOM_SIEM_RULES[tenant_id][rule.rule_id] = rule
    try:
        _ensure_siem_tables()
        db = SessionLocal()
        try:
            existing = (
                db.query(SiemRuleRow)
                .filter(SiemRuleRow.tenant_id == tenant_id, SiemRuleRow.rule_id == rule.rule_id)
                .first()
            )
            if existing:
                raise HTTPException(status_code=409, detail="SIEM rule_id already exists for tenant")
            db.add(
                SiemRuleRow(
                    tenant_id=tenant_id,
                    rule_id=rule.rule_id,
                    title=rule.title,
                    severity=rule.severity,
                    mitre_technique=rule.mitre_technique,
                    field_equals=rule.field_equals,
                    field_contains=rule.field_contains,
                )
            )
            db.commit()
        finally:
            db.close()
    except HTTPException:
        raise
    except Exception:
        pass
    return {
        "tenant_id": tenant_id,
        "rule_id": rule.rule_id,
        "title": rule.title,
        "severity": rule.severity,
        "mitre_technique": rule.mitre_technique,
        "custom": True,
    }


@router.delete("/siem/rules/{rule_id}")
async def delete_siem_rule(
    rule_id: str,
    current_user=Depends(_enterprise_read_auth),
):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    with _SIEM_LOG_LOCK:
        removed = _CUSTOM_SIEM_RULES.get(tenant_id, {}).pop(rule_id, None) is not None
    try:
        _ensure_siem_tables()
        db = SessionLocal()
        try:
            row = (
                db.query(SiemRuleRow)
                .filter(SiemRuleRow.tenant_id == tenant_id, SiemRuleRow.rule_id == rule_id)
                .first()
            )
            if row:
                db.delete(row)
                db.commit()
                removed = True
        finally:
            db.close()
    except Exception:
        pass
    if not removed:
        raise HTTPException(status_code=404, detail="Custom SIEM rule not found")
    return {"tenant_id": tenant_id, "deleted": rule_id}


@router.post("/ai/triage")
async def triage_alert(
    payload: TriageRequest,
    current_user=Depends(_enterprise_read_auth),
):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    rec = TriageCopilot(ai_enabled=payload.ai_enabled).triage(
        tenant_id=tenant_id,
        title=payload.title,
        severity=payload.severity,
        mitre_technique=payload.mitre_technique,
        src_ip=payload.src_ip,
    )
    return asdict(rec)


@router.post("/cloud/posture")
async def evaluate_cloud_posture(
    payload: CloudPostureRequest,
    current_user=Depends(_enterprise_read_auth),
):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    report = CloudPostureEngine().evaluate(
        [
            CloudResourceSpec(
                provider=r.provider,
                resource_type=r.resource_type,
                resource_id=r.resource_id,
                public_access=r.public_access,
                encrypted=r.encrypted,
                imdsv2_required=r.imdsv2_required,
                wildcard_admin=r.wildcard_admin,
                privileged_container=r.privileged_container,
            )
            for r in payload.resources
        ]
    )
    return {
        "tenant_id": tenant_id,
        "score": report.score,
        "grade": report.grade,
        "total_resources": report.total_resources,
        "findings": [asdict(f) for f in report.findings],
    }


@router.post("/compliance/evaluate")
async def evaluate_compliance(
    payload: ComplianceEvaluateRequest,
    current_user=Depends(_enterprise_read_auth),
):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    report = evaluate_compliance_framework(
        framework=payload.framework,
        mfa_enforced=payload.mfa_enforced,
        hmac_audit_enabled=payload.hmac_audit_enabled,
        siem_retention_days=payload.siem_retention_days,
        encryption_at_rest=payload.encryption_at_rest,
        tenant_isolation_verified=payload.tenant_isolation_verified,
    )
    return {
        "tenant_id": tenant_id,
        "framework": report.framework,
        "score": report.score,
        "passed_count": report.passed_count,
        "total_controls": report.total_controls,
        "controls": [asdict(c) for c in report.controls],
    }


@router.post("/threat-intel/lookup")
async def lookup_enterprise_ioc(
    payload: ThreatIocLookupRequest,
    current_user=Depends(_enterprise_read_auth),
):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    assessment = assess_ioc(payload.indicator)
    return {
        "tenant_id": tenant_id,
        **asdict(assessment),
    }


@router.post("/forensics/verify")
async def verify_forensics(
    payload: ForensicsVerifyRequest,
    current_user=Depends(_enterprise_read_auth),
):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    res = verify_forensic_artifact(
        artifact_name=payload.artifact_name.strip(),
        content=payload.content,
        expected_sha256=payload.expected_sha256,
    )
    return {
        "tenant_id": tenant_id,
        **asdict(res),
    }


@router.post("/sandbox/analyze")
async def analyze_enterprise_sandbox(
    payload: SandboxAnalyzeRequest,
    current_user=Depends(_enterprise_read_auth),
):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    rep = inspect_artifact_statically(artifact_name=payload.artifact_name.strip(), content=payload.content)
    return {
        "tenant_id": tenant_id,
        **asdict(rep),
    }


def _persist_usage(tenant_id: str, metric: str, amount: int) -> None:
    if amount <= 0:
        return
    try:
        _ensure_siem_tables()
        db = SessionLocal()
        try:
            row = (
                db.query(TenantUsageRow)
                .filter(TenantUsageRow.tenant_id == tenant_id, TenantUsageRow.metric == metric)
                .first()
            )
            if row:
                row.count += amount
            else:
                db.add(TenantUsageRow(tenant_id=tenant_id, metric=metric, count=amount))
            db.commit()
        finally:
            db.close()
    except Exception:
        pass


@router.post("/metering/keys", status_code=201)
async def issue_ingestion_key(
    payload: IssueIngestionKeyRequest,
    current_user=Depends(_enterprise_read_auth),
):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    rec, raw_token = _TENANT_METERING.issue_key(tenant_id=tenant_id, name=payload.name)
    try:
        _ensure_siem_tables()
        db = SessionLocal()
        try:
            db.add(
                IngestionApiKeyRow(
                    key_id=rec.key_id,
                    tenant_id=tenant_id,
                    name=rec.name,
                    key_prefix=rec.key_prefix,
                    key_digest=rec.key_digest,
                    revoked=False,
                )
            )
            db.commit()
        finally:
            db.close()
    except Exception:
        pass
    return {
        "tenant_id": tenant_id,
        "key_id": rec.key_id,
        "name": rec.name,
        "key_prefix": rec.key_prefix,
        "created_at": rec.created_at,
        "token": raw_token,
    }


@router.get("/metering/keys")
async def list_ingestion_keys(current_user=Depends(_enterprise_read_auth)):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    keys: list[IngestionApiKeyRecord] = []
    try:
        _ensure_siem_tables()
        db = SessionLocal()
        try:
            rows = db.query(IngestionApiKeyRow).filter(IngestionApiKeyRow.tenant_id == tenant_id).all()
            keys = [
                IngestionApiKeyRecord(
                    key_id=r.key_id,
                    tenant_id=r.tenant_id,
                    name=r.name,
                    key_prefix=r.key_prefix,
                    key_digest=r.key_digest,
                    created_at=r.created_at.isoformat(),
                    revoked=bool(r.revoked),
                )
                for r in rows
            ]
        finally:
            db.close()
    except Exception:
        keys = []
    if not keys:
        keys = _TENANT_METERING.list_keys(tenant_id=tenant_id)
    return {
        "tenant_id": tenant_id,
        "keys": [
            {
                "key_id": k.key_id,
                "name": k.name,
                "key_prefix": k.key_prefix,
                "created_at": k.created_at,
                "revoked": k.revoked,
            }
            for k in keys
        ],
    }


@router.delete("/metering/keys/{key_id}")
async def revoke_ingestion_key(
    key_id: str,
    current_user=Depends(_enterprise_read_auth),
):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    revoked = _TENANT_METERING.revoke_key(tenant_id=tenant_id, key_id=key_id)
    try:
        _ensure_siem_tables()
        db = SessionLocal()
        try:
            row = (
                db.query(IngestionApiKeyRow)
                .filter(IngestionApiKeyRow.tenant_id == tenant_id, IngestionApiKeyRow.key_id == key_id)
                .first()
            )
            if row:
                row.revoked = True
                db.commit()
                revoked = True
        finally:
            db.close()
    except Exception:
        pass
    if not revoked:
        raise HTTPException(status_code=404, detail="Ingestion API key not found")
    return {"tenant_id": tenant_id, "revoked": key_id}


@router.post("/metering/keys/{key_id}/rotate")
async def rotate_ingestion_key(
    key_id: str,
    current_user=Depends(_enterprise_read_auth),
):
    """Revoke an existing ingestion API key and issue a replacement under the same agent/key name."""
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    existing_name: str | None = None
    for k in _TENANT_METERING.list_keys(tenant_id=tenant_id):
        if k.key_id == key_id and not k.revoked:
            existing_name = k.name
            break
    if existing_name is None:
        try:
            _ensure_siem_tables()
            db = SessionLocal()
            try:
                row = (
                    db.query(IngestionApiKeyRow)
                    .filter(
                        IngestionApiKeyRow.tenant_id == tenant_id,
                        IngestionApiKeyRow.key_id == key_id,
                        IngestionApiKeyRow.revoked.is_(False),
                    )
                    .first()
                )
                if row:
                    existing_name = row.name
                    row.revoked = True
                    db.commit()
            finally:
                db.close()
        except Exception:
            pass
    if existing_name is None:
        raise HTTPException(status_code=404, detail="Active ingestion API key not found")
    _TENANT_METERING.revoke_key(tenant_id=tenant_id, key_id=key_id)
    rec, raw_token = _TENANT_METERING.issue_key(tenant_id=tenant_id, name=existing_name)
    try:
        _ensure_siem_tables()
        db = SessionLocal()
        try:
            row = (
                db.query(IngestionApiKeyRow)
                .filter(IngestionApiKeyRow.tenant_id == tenant_id, IngestionApiKeyRow.key_id == key_id)
                .first()
            )
            if row:
                row.revoked = True
            db.add(
                IngestionApiKeyRow(
                    key_id=rec.key_id,
                    tenant_id=tenant_id,
                    name=rec.name,
                    key_prefix=rec.key_prefix,
                    key_digest=rec.key_digest,
                    revoked=False,
                )
            )
            db.commit()
        finally:
            db.close()
    except Exception:
        pass
    return {
        "tenant_id": tenant_id,
        "rotated_from": key_id,
        "key_id": rec.key_id,
        "name": rec.name,
        "key_prefix": rec.key_prefix,
        "created_at": rec.created_at,
        "token": raw_token,
    }


@router.get("/metering/usage")
async def get_tenant_metering_usage(current_user=Depends(_enterprise_read_auth)):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    usage: dict[str, int] = {}
    try:
        _ensure_siem_tables()
        db = SessionLocal()
        try:
            rows = db.query(TenantUsageRow).filter(TenantUsageRow.tenant_id == tenant_id).all()
            usage = {r.metric: int(r.count) for r in rows}
        finally:
            db.close()
    except Exception:
        usage = {}
    if not usage:
        usage = _TENANT_METERING.get_usage(tenant_id=tenant_id)
    return {
        "tenant_id": tenant_id,
        "usage": usage,
    }


@router.post("/siem/ship")
async def ship_siem_logs_with_ingest_key(
    request: Request,
    payload: SiemEvaluateRequest,
    x_tenant_id: str = Header(..., alias="X-Tenant-ID"),
    x_ingest_key: str = Header(..., alias="X-PhantomNet-Ingest-Key"),
    x_timestamp: str | None = Header(default=None, alias="X-PhantomNet-Timestamp"),
    x_nonce: str | None = Header(default=None, alias="X-PhantomNet-Nonce"),
    x_signature: str | None = Header(default=None, alias="X-PhantomNet-Signature"),
    x_batch_id: str | None = Header(default=None, alias="X-PhantomNet-Batch-ID"),
):
    """External log-shipper endpoint authenticated via SHA-256-hashed ingestion API key + optional HMAC signing & dedup."""
    tid = x_tenant_id.strip()
    verified = _TENANT_METERING.verify_key(tenant_id=tid, raw_token=x_ingest_key.strip())
    if not verified:
        try:
            _ensure_siem_tables()
            db = SessionLocal()
            try:
                digest = TenantMeteringStore._hash_key(x_ingest_key.strip())
                row = (
                    db.query(IngestionApiKeyRow)
                    .filter(
                        IngestionApiKeyRow.tenant_id == tid,
                        IngestionApiKeyRow.key_digest == digest,
                        IngestionApiKeyRow.revoked.is_(False),
                    )
                    .first()
                )
                if row:
                    verified = IngestionApiKeyRecord(
                        key_id=row.key_id,
                        tenant_id=row.tenant_id,
                        name=row.name,
                        key_prefix=row.key_prefix,
                        key_digest=row.key_digest,
                        created_at=row.created_at.isoformat(),
                        revoked=False,
                    )
            finally:
                db.close()
        except Exception:
            pass
    if not verified:
        raise HTTPException(status_code=401, detail="Invalid or revoked ingestion API key")

    raw_body = await request.body()
    _verify_ingest_hmac_and_replay(
        tenant_id=verified.tenant_id,
        key_id=verified.key_id,
        key_digest=verified.key_digest,
        raw_body=raw_body,
        x_timestamp=x_timestamp,
        x_nonce=x_nonce,
        x_signature=x_signature,
    )

    tenant_id = verified.tenant_id
    if x_batch_id and not _claim_ephemeral_token(f"batch:{tenant_id}", x_batch_id.strip(), 3600):
        return {
            "tenant_id": tenant_id,
            "shipper_key_id": verified.key_id,
            "batch_id": x_batch_id.strip(),
            "deduplicated": True,
            "ingested_count": 0,
            "detection_count": 0,
            "webhook_dispatched_count": 0,
            "detections": [],
        }
    events = [
        normalize_log_record(tenant_id=tenant_id, raw=rec, source_format=payload.source_format)
        for rec in payload.records
    ]
    if payload.persist and events:
        _persist_siem_events(events)
        for ev in events:
            if ev.event_type == "agent_heartbeat" and ev.attributes.get("agent_id"):
                _upsert_agent_heartbeat(
                    tenant_id=tenant_id,
                    agent_id=str(ev.attributes.get("agent_id")),
                    hostname=str(ev.attributes.get("hostname", "unknown")),
                    os_family=str(ev.attributes.get("os_family", "linux")),
                    agent_version=str(ev.attributes.get("agent_version", "4.0.0")),
                    ip_address=str(ev.attributes.get("ip_address", "127.0.0.1")),
                    status=str(ev.attributes.get("status", "online")),
                    listening_ports=ev.attributes.get("listening_ports") or [],
                    inbound_connections=int(ev.attributes.get("inbound_connections", 0) or 0),
                    outbound_connections=int(ev.attributes.get("outbound_connections", 0) or 0),
                    rx_bytes=int(ev.attributes.get("rx_bytes", 0) or 0),
                    tx_bytes=int(ev.attributes.get("tx_bytes", 0) or 0),
                    top_remote_ips=ev.attributes.get("top_remote_ips") or [],
                )
    _TENANT_METERING.record_usage(tenant_id=tenant_id, metric="siem_events_ingested", amount=len(events))
    _persist_usage(tenant_id, "siem_events_ingested", len(events))
    detections = SiemRuleEngine(rules=_get_tenant_rules(tenant_id)).evaluate(events)
    correlations = _run_correlation_for_tenant(tenant_id, events)
    threat_intel_hits = _enrich_events_with_threat_intel(tenant_id, events)
    dispatched = _dispatch_detection_webhooks(tenant_id, detections)
    return {
        "tenant_id": tenant_id,
        "shipper_key_id": verified.key_id,
        "ingested_count": len(events),
        "detection_count": len(detections),
        "correlation_count": len(correlations),
        "correlations": correlations,
        "threat_intel_hit_count": len(threat_intel_hits),
        "threat_intel_hits": threat_intel_hits,
        "webhook_dispatched_count": dispatched,
        "detections": [
            {
                "rule_id": d.rule_id,
                "title": d.title,
                "severity": d.severity,
                "mitre_technique": d.mitre_technique,
            }
            for d in detections
        ],
    }


@router.post("/appsec/dependencies")
async def audit_enterprise_dependencies(
    payload: DependencyAuditRequest,
    current_user=Depends(_enterprise_read_auth),
):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    findings = audit_dependencies(
        [
            PackageDependency(ecosystem=d.ecosystem, name=d.name, version=d.version)
            for d in payload.dependencies
        ]
    )
    return {
        "tenant_id": tenant_id,
        "total_checked": len(payload.dependencies),
        "finding_count": len(findings),
        "findings": [asdict(f) for f in findings],
    }


@router.get("/posture/summary")
async def get_enterprise_posture_summary(current_user=Depends(_enterprise_read_auth)):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    siem_logs = _query_siem_events(tenant_id, "all", "all", "", 500)
    rules = _get_tenant_rules(tenant_id)
    keys = _TENANT_METERING.list_keys(tenant_id=tenant_id)
    usage = _TENANT_METERING.get_usage(tenant_id=tenant_id)
    with _SIEM_LOG_LOCK:
        agent_count = len(_AGENT_INVENTORY.get(tenant_id, {}))

    soc2 = evaluate_compliance_framework(framework="soc2")
    iso = evaluate_compliance_framework(framework="iso_27001")
    return {
        "tenant_id": tenant_id,
        "siem": {"recent_log_count": len(siem_logs), "active_rule_count": len(rules)},
        "agents": {"registered_count": agent_count},
        "metering": {"active_ingestion_keys": sum(1 for k in keys if not k.revoked), "usage": usage},
        "frameworks": {
            "soc2": {"score": soc2.score, "passed": soc2.passed_count, "total": soc2.total_controls},
            "iso_27001": {"score": iso.score, "passed": iso.passed_count, "total": iso.total_controls},
        },
    }


@router.post("/network/tls-scan")
async def analyze_tls_and_port_scans(
    payload: TlsScanRequest,
    current_user=Depends(_enterprise_read_auth),
):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    tls_findings = inspect_tls_sessions(
        [
            TlsSessionRecord(
                tenant_id=tenant_id,
                src_ip=s.src_ip,
                dst_ip=s.dst_ip,
                dst_port=s.dst_port,
                ja3_hash=s.ja3_hash,
                tls_version=s.tls_version,
                sni=s.sni,
                self_signed=s.self_signed,
            )
            for s in payload.tls_sessions
        ]
    )
    scan_findings = detect_port_scans(
        [
            PortProbeRecord(
                tenant_id=tenant_id,
                src_ip=p.src_ip,
                dst_ip=p.dst_ip,
                dst_port=p.dst_port,
            )
            for p in payload.port_probes
        ]
    )
    all_findings = tls_findings + scan_findings
    return {
        "tenant_id": tenant_id,
        "finding_count": len(all_findings),
        "findings": [asdict(f) for f in all_findings],
    }


@router.post("/security/webhook-verify")
async def verify_enterprise_webhook_hmac(
    payload: WebhookVerifyRequest,
    current_user=Depends(_enterprise_read_auth),
):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    valid = verify_webhook_signature(
        secret=payload.secret,
        payload_bytes=payload.payload.encode("utf-8"),
        timestamp=payload.timestamp,
        signature=payload.signature,
    )
    return {"tenant_id": tenant_id, "valid": valid}


@router.post("/integrations/webhooks", status_code=201)
async def register_enterprise_webhook(
    payload: WebhookRegisterRequest,
    current_user=Depends(_enterprise_read_auth),
):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    ok, reason = validate_outbound_webhook_url(payload.url)
    if not ok:
        raise HTTPException(status_code=400, detail=reason)

    import hashlib
    import secrets

    webhook_id = f"wh-{secrets.token_hex(6)}"
    secret_digest = hashlib.sha256(payload.signing_secret.encode("utf-8")).hexdigest()
    ts, sample_sig = sign_webhook_payload(secret=payload.signing_secret, payload_bytes=b'{"event":"ping"}')
    record = {
        "webhook_id": webhook_id,
        "tenant_id": tenant_id,
        "name": payload.name.strip(),
        "provider": payload.provider.strip().lower(),
        "url": payload.url.strip(),
        "secret_digest": secret_digest,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    with _SIEM_LOG_LOCK:
        _WEBHOOK_CONNECTORS[tenant_id][webhook_id] = record
    try:
        _ensure_siem_tables()
        db = SessionLocal()
        try:
            db.add(
                WebhookConnectorRow(
                    webhook_id=webhook_id,
                    tenant_id=tenant_id,
                    name=record["name"],
                    provider=record["provider"],
                    url=record["url"],
                    secret_digest=secret_digest,
                )
            )
            db.commit()
        finally:
            db.close()
    except Exception:
        pass
    return {
        "tenant_id": tenant_id,
        "webhook_id": webhook_id,
        "name": record["name"],
        "provider": record["provider"],
        "url": record["url"],
        "sample_timestamp": ts,
        "sample_signature": sample_sig,
    }


def _load_tenant_webhooks(tenant_id: str) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    try:
        _ensure_siem_tables()
        db = SessionLocal()
        try:
            rows = (
                db.query(WebhookConnectorRow)
                .filter(WebhookConnectorRow.tenant_id == tenant_id)
                .order_by(WebhookConnectorRow.id.asc())
                .all()
            )
            items = [
                {
                    "webhook_id": r.webhook_id,
                    "name": r.name,
                    "provider": r.provider,
                    "url": r.url,
                    "secret_digest": r.secret_digest,
                    "created_at": r.created_at.isoformat() if r.created_at else "",
                }
                for r in rows
            ]
        finally:
            db.close()
    except Exception:
        items = []
    if not items:
        with _SIEM_LOG_LOCK:
            items = list(_WEBHOOK_CONNECTORS.get(tenant_id, {}).values())
    return items


def _send_webhook_batch(connectors: list[dict[str, Any]], event_payload: dict[str, Any]) -> None:
    for conn in connectors:
        deliver_signed_webhook(
            url=conn["url"],
            secret_digest_or_key=conn["secret_digest"],
            provider=conn["provider"],
            event_payload={**event_payload, "webhook_id": conn["webhook_id"], "provider": conn["provider"]},
        )


def _dispatch_detection_webhooks(tenant_id: str, detections: list[Any]) -> int:
    high_sev = [d for d in detections if str(getattr(d, "severity", "")).lower() in {"high", "critical"}]
    if not high_sev:
        return 0
    connectors = _load_tenant_webhooks(tenant_id)
    if not connectors:
        return 0
    from threading import Thread

    payload = {
        "event": "phantomnet.siem.detection",
        "tenant_id": tenant_id,
        "detection_count": len(high_sev),
        "detections": [
            {
                "rule_id": d.rule_id,
                "title": d.title,
                "severity": d.severity,
                "mitre_technique": d.mitre_technique,
            }
            for d in high_sev[:10]
        ],
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    Thread(target=_send_webhook_batch, args=(connectors, payload), daemon=True).start()
    return len(connectors)


@router.get("/integrations/webhooks")
async def list_enterprise_webhooks(current_user=Depends(_enterprise_read_auth)):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    items = [
        {
            "webhook_id": w["webhook_id"],
            "name": w["name"],
            "provider": w["provider"],
            "url": w["url"],
            "created_at": w["created_at"],
        }
        for w in _load_tenant_webhooks(tenant_id)
    ]
    return {"tenant_id": tenant_id, "webhooks": items}


@router.delete("/integrations/webhooks/{webhook_id}")
async def delete_enterprise_webhook(
    webhook_id: str,
    current_user=Depends(_enterprise_read_auth),
):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    removed = False
    try:
        _ensure_siem_tables()
        db = SessionLocal()
        try:
            row = (
                db.query(WebhookConnectorRow)
                .filter(
                    WebhookConnectorRow.tenant_id == tenant_id,
                    WebhookConnectorRow.webhook_id == webhook_id,
                )
                .first()
            )
            if row is not None:
                db.delete(row)
                db.commit()
                removed = True
        finally:
            db.close()
    except Exception:
        pass
    with _SIEM_LOG_LOCK:
        if _WEBHOOK_CONNECTORS.get(tenant_id, {}).pop(webhook_id, None) is not None:
            removed = True
    if not removed:
        raise HTTPException(status_code=404, detail="Webhook integration not found")
    return {"tenant_id": tenant_id, "deleted": webhook_id}


@router.post("/integrations/webhooks/{webhook_id}/test")
async def test_enterprise_webhook(
    webhook_id: str,
    current_user=Depends(_enterprise_read_auth),
):
    """Send a signed SSRF-revalidated test event to a registered tenant webhook."""
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    target: dict[str, Any] | None = None
    try:
        _ensure_siem_tables()
        db = SessionLocal()
        try:
            row = (
                db.query(WebhookConnectorRow)
                .filter(
                    WebhookConnectorRow.tenant_id == tenant_id,
                    WebhookConnectorRow.webhook_id == webhook_id,
                )
                .first()
            )
            if row is not None:
                target = {
                    "webhook_id": row.webhook_id,
                    "name": row.name,
                    "provider": row.provider,
                    "url": row.url,
                    "secret_digest": row.secret_digest,
                }
        finally:
            db.close()
    except Exception:
        target = None
    if target is None:
        with _SIEM_LOG_LOCK:
            target = _WEBHOOK_CONNECTORS.get(tenant_id, {}).get(webhook_id)
    if target is None:
        raise HTTPException(status_code=404, detail="Webhook integration not found")

    result = deliver_signed_webhook(
        url=target["url"],
        secret_digest_or_key=target["secret_digest"],
        provider=target["provider"],
        event_payload={
            "event": "phantomnet.webhook.test",
            "tenant_id": tenant_id,
            "webhook_id": webhook_id,
            "provider": target["provider"],
            "timestamp": datetime.now(timezone.utc).isoformat(),
        },
    )
    return {"tenant_id": tenant_id, "webhook_id": webhook_id, **result}


def _anchor_audit_block(
    *,
    tenant_id: str,
    artifact_id: str,
    payload_sha256: str,
    category: str = "forensic_evidence",
) -> dict[str, Any]:
    """Append a hash-linked block to the tenant's immutable audit chain."""
    import hashlib
    import json

    with _SIEM_LOG_LOCK:
        chain = _AUDIT_CHAIN_BLOCKS[tenant_id]
        try:
            _ensure_siem_tables()
            db = SessionLocal()
            try:
                last_row = (
                    db.query(AuditChainBlockRow)
                    .filter(AuditChainBlockRow.tenant_id == tenant_id)
                    .order_by(AuditChainBlockRow.block_index.desc())
                    .first()
                )
            finally:
                db.close()
        except Exception:
            last_row = None

        if last_row is not None:
            prev_hash = last_row.block_hash
            index = last_row.block_index + 1
        else:
            prev_hash = chain[-1]["block_hash"] if chain else "0" * 64
            index = len(chain) + 1

        body = {
            "index": index,
            "tenant_id": tenant_id,
            "artifact_id": artifact_id.strip(),
            "payload_sha256": payload_sha256.strip().lower(),
            "category": category.strip(),
            "previous_hash": prev_hash,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        block_hash = hashlib.sha256(json.dumps(body, sort_keys=True).encode("utf-8")).hexdigest()
        block = {**body, "block_hash": block_hash}
        chain.append(block)
        try:
            _ensure_siem_tables()
            db = SessionLocal()
            try:
                db.add(
                    AuditChainBlockRow(
                        tenant_id=tenant_id,
                        block_index=index,
                        artifact_id=block["artifact_id"],
                        payload_sha256=block["payload_sha256"],
                        category=block["category"],
                        previous_hash=block["previous_hash"],
                        block_hash=block_hash,
                        timestamp=block["timestamp"],
                    )
                )
                db.commit()
            finally:
                db.close()
        except Exception:
            pass
    return block


@router.post("/blockchain/anchor", status_code=201)
async def anchor_tenant_audit_block(
    payload: BlockchainAnchorRequest,
    current_user=Depends(_enterprise_read_auth),
):
    """Anchor an evidence/audit SHA-256 digest onto the tenant's hash-linked audit chain."""
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    return _anchor_audit_block(
        tenant_id=tenant_id,
        artifact_id=payload.artifact_id,
        payload_sha256=payload.payload_sha256,
        category=payload.category,
    )


@router.get("/blockchain/chain")
async def get_tenant_audit_chain(current_user=Depends(_enterprise_read_auth)):
    import hashlib
    import json

    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    chain: list[dict[str, Any]] = []
    try:
        _ensure_siem_tables()
        db = SessionLocal()
        try:
            rows = (
                db.query(AuditChainBlockRow)
                .filter(AuditChainBlockRow.tenant_id == tenant_id)
                .order_by(AuditChainBlockRow.block_index.asc())
                .all()
            )
            chain = [
                {
                    "index": r.block_index,
                    "tenant_id": r.tenant_id,
                    "artifact_id": r.artifact_id,
                    "payload_sha256": r.payload_sha256,
                    "category": r.category,
                    "previous_hash": r.previous_hash,
                    "timestamp": r.timestamp,
                    "block_hash": r.block_hash,
                }
                for r in rows
            ]
        finally:
            db.close()
    except Exception:
        chain = []
    if not chain:
        with _SIEM_LOG_LOCK:
            chain = list(_AUDIT_CHAIN_BLOCKS.get(tenant_id, ()))
    tampered_blocks: list[int] = []
    for i, blk in enumerate(chain):
        expected_prev = chain[i - 1]["block_hash"] if i > 0 else "0" * 64
        body = {
            "index": blk["index"],
            "tenant_id": blk["tenant_id"],
            "artifact_id": blk["artifact_id"],
            "payload_sha256": blk["payload_sha256"],
            "category": blk["category"],
            "previous_hash": blk["previous_hash"],
            "timestamp": blk["timestamp"],
        }
        expected_hash = hashlib.sha256(json.dumps(body, sort_keys=True).encode("utf-8")).hexdigest()
        if blk["previous_hash"] != expected_prev or blk["block_hash"] != expected_hash:
            tampered_blocks.append(blk["index"])
    return {
        "tenant_id": tenant_id,
        "length": len(chain),
        "chain_valid": len(tampered_blocks) == 0,
        "tampered_blocks": tampered_blocks,
        "blocks": chain,
    }


def _is_safe_lab_target(target_scope: str) -> bool:
    t = target_scope.strip().lower()
    if t.startswith("lab-") or t.endswith(".test") or t.endswith(".invalid"):
        return True
    return t.startswith(("192.0.2.", "198.51.100.", "203.0.113."))


@router.get("/bas/scenarios")
async def list_bas_scenarios(current_user=Depends(_enterprise_read_auth)):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    return {"tenant_id": tenant_id, "scenarios": BASELINE_SCENARIOS}


@router.post("/bas/simulate")
async def run_governed_bas_simulation(
    payload: BasSimulateRequest,
    current_user=Depends(_enterprise_read_auth),
):
    """Run a non-destructive BAS telemetry fixture with explicit authorization and audit-chain anchoring."""
    import hashlib
    import json

    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    if not payload.authorized:
        raise HTTPException(status_code=400, detail="Explicit operator authorization is required before simulation.")
    if not _is_safe_lab_target(payload.target_scope):
        raise HTTPException(
            status_code=400,
            detail="Target scope blocked: only lab-* hostnames, .test/.invalid domains, or RFC 5737 test IPs are permitted.",
        )

    scenario = next((s for s in BASELINE_SCENARIOS if s["scenario_id"] == payload.scenario_id.strip()), None)
    if scenario is None:
        raise HTTPException(status_code=404, detail="Unknown BAS scenario_id")

    event_dict = {
        "event_type": scenario["event_type"],
        "severity": scenario["severity"],
        "target_scope": payload.target_scope.strip(),
        "scenario_id": scenario["scenario_id"],
        **scenario["payload"],
    }
    normalized = normalize_log_record(raw=event_dict, tenant_id=tenant_id)
    detections = SiemRuleEngine(rules=_get_tenant_rules(tenant_id)).evaluate([normalized])
    network_findings: list[dict[str, Any]] = []
    if scenario["event_type"] == "dns_query":
        analyzer = NetworkTelemetryAnalyzer()
        dns_findings = analyzer.detect_dns_tunneling(
            [
                DnsQueryRecord(
                    tenant_id=tenant_id,
                    src_ip="198.51.100.10",
                    query_name=str(scenario["payload"].get("query", "a8f3k7m2q9.example.test")),
                )
            ]
        )
        network_findings = [asdict(f) for f in dns_findings]

    evidence_payload = {
        "tenant_id": tenant_id,
        "scenario_id": scenario["scenario_id"],
        "target_scope": payload.target_scope.strip(),
        "detection_count": len(detections),
        "network_finding_count": len(network_findings),
    }
    audit_block = _anchor_audit_block(
        tenant_id=tenant_id,
        artifact_id=f"bas-{scenario['scenario_id']}",
        payload_sha256=hashlib.sha256(json.dumps(evidence_payload, sort_keys=True).encode("utf-8")).hexdigest(),
        category="bas_validation",
    )
    return {
        "tenant_id": tenant_id,
        "scenario": scenario,
        "target_scope": payload.target_scope.strip(),
        "detection_count": len(detections),
        "detections": [
            {
                "rule_id": d.rule_id,
                "title": d.title,
                "severity": d.severity,
                "mitre_technique": d.mitre_technique,
            }
            for d in detections
        ],
        "network_findings": network_findings,
        "audit_block": audit_block,
    }


_ALLOWED_REMEDIATION_TYPES = frozenset({"restart_shipper", "rotate_ingest_key", "quarantine_host", "flush_dns_cache"})


def _load_remediation_actions(tenant_id: str) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    try:
        _ensure_siem_tables()
        db = SessionLocal()
        try:
            rows = (
                db.query(RemediationActionRow)
                .filter(RemediationActionRow.tenant_id == tenant_id)
                .order_by(RemediationActionRow.id.desc())
                .limit(100)
                .all()
            )
            items = [
                {
                    "action_id": r.action_id,
                    "tenant_id": r.tenant_id,
                    "agent_id": r.agent_id,
                    "action_type": r.action_type,
                    "reason": r.reason,
                    "status": r.status,
                    "requested_by": r.requested_by,
                    "approved_by": r.approved_by,
                    "audit_block_hash": r.audit_block_hash,
                    "created_at": r.created_at.isoformat() if r.created_at else "",
                }
                for r in rows
            ]
        finally:
            db.close()
    except Exception:
        items = []
    if not items:
        with _SIEM_LOG_LOCK:
            items = list(_REMEDIATION_ACTIONS.get(tenant_id, {}).values())
    return items


@router.get("/remediation/actions")
async def list_remediation_actions(current_user=Depends(_enterprise_read_auth)):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    return {"tenant_id": tenant_id, "actions": _load_remediation_actions(tenant_id)}


@router.post("/remediation/actions", status_code=201)
async def propose_remediation_action(
    payload: RemediationProposeRequest,
    current_user=Depends(_enterprise_read_auth),
):
    import secrets

    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    action_type = payload.action_type.strip().lower()
    if action_type not in _ALLOWED_REMEDIATION_TYPES:
        raise HTTPException(status_code=400, detail=f"Unsupported remediation action_type: {action_type}")

    action_id = f"rem-{secrets.token_hex(6)}"
    requested_by = str(getattr(current_user, "username", None) or "operator")
    record = {
        "action_id": action_id,
        "tenant_id": tenant_id,
        "agent_id": payload.agent_id.strip(),
        "action_type": action_type,
        "reason": payload.reason.strip(),
        "status": "pending_approval",
        "requested_by": requested_by,
        "approved_by": None,
        "audit_block_hash": None,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    try:
        _ensure_siem_tables()
        db = SessionLocal()
        try:
            db.add(
                RemediationActionRow(
                    action_id=action_id,
                    tenant_id=tenant_id,
                    agent_id=record["agent_id"],
                    action_type=action_type,
                    reason=record["reason"],
                    status="pending_approval",
                    requested_by=requested_by,
                )
            )
            db.commit()
        finally:
            db.close()
    except Exception:
        pass
    with _SIEM_LOG_LOCK:
        _REMEDIATION_ACTIONS[tenant_id][action_id] = record
    return {"tenant_id": tenant_id, "action": record}


def _transition_remediation_action(
    *,
    tenant_id: str,
    action_id: str,
    target_status: str,
    operator: str,
    category: str,
) -> dict[str, Any]:
    import hashlib
    import json

    found: dict[str, Any] | None = None
    for item in _load_remediation_actions(tenant_id):
        if item["action_id"] == action_id:
            found = dict(item)
            break
    if found is None:
        raise HTTPException(status_code=404, detail="Remediation action not found")

    if target_status == "executed" and found["status"] != "pending_approval":
        raise HTTPException(status_code=409, detail=f"Action cannot be approved from status '{found['status']}'")
    if target_status == "rolled_back" and found["status"] != "executed":
        raise HTTPException(status_code=409, detail=f"Action cannot be rolled back from status '{found['status']}'")

    digest_payload = json.dumps(
        {"action_id": action_id, "agent_id": found["agent_id"], "action_type": found["action_type"], "status": target_status, "operator": operator},
        sort_keys=True,
    ).encode("utf-8")
    blk = _anchor_audit_block(
        tenant_id=tenant_id,
        artifact_id=action_id,
        payload_sha256=hashlib.sha256(digest_payload).hexdigest(),
        category=category,
    )
    found["status"] = target_status
    found["approved_by"] = operator
    found["audit_block_hash"] = blk["block_hash"]

    try:
        _ensure_siem_tables()
        db = SessionLocal()
        try:
            row = (
                db.query(RemediationActionRow)
                .filter(
                    RemediationActionRow.tenant_id == tenant_id,
                    RemediationActionRow.action_id == action_id,
                )
                .first()
            )
            if row is not None:
                row.status = target_status
                row.approved_by = operator
                row.audit_block_hash = blk["block_hash"]
                db.commit()
        finally:
            db.close()
    except Exception:
        pass
    with _SIEM_LOG_LOCK:
        _REMEDIATION_ACTIONS[tenant_id][action_id] = found
    return found


@router.post("/remediation/actions/{action_id}/approve")
async def approve_remediation_action(
    action_id: str,
    current_user=Depends(_enterprise_read_auth),
):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    operator = str(getattr(current_user, "username", None) or "operator")
    action = _transition_remediation_action(
        tenant_id=tenant_id,
        action_id=action_id,
        target_status="executed",
        operator=operator,
        category="endpoint_remediation",
    )
    return {"tenant_id": tenant_id, "action": action}


@router.post("/deception/ingest", status_code=201)
async def ingest_deception_event(
    payload: DeceptionEventInput,
    current_user=Depends(_enterprise_read_auth),
):
    """Normalize a honeypot/canary interaction, persist telemetry, and anchor forensic digest."""
    import hashlib
    import json
    import secrets

    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    raw = {
        "session_id": payload.session_id.strip() or f"hp-{secrets.token_hex(6)}",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "honeypot_id": payload.honeypot_id.strip(),
        "honeypot_type": payload.honeypot_type.strip().lower(),
        "src_ip": payload.src_ip.strip(),
        "dst_port": payload.dst_port,
        "protocol": payload.protocol.strip().upper(),
        "event_type": payload.event_type.strip(),
        "payload": payload.payload,
    }
    normalized_hp = normalize_honeypot_event(raw)
    siem_event = normalize_log_record(
        raw={
            "event_type": "honeypot_hit",
            "severity": "high",
            "src_ip": normalized_hp["source_ip"],
            "dst_port": normalized_hp["destination_port"],
            "honeypot_id": normalized_hp["honeypot_id"],
            "honeypot_type": normalized_hp["metadata"]["honeypot_type"],
            "message": f"Deception hit on {normalized_hp['honeypot_id']} ({normalized_hp['metadata']['honeypot_type']}:{normalized_hp['destination_port']}) from {normalized_hp['source_ip']}",
        },
        tenant_id=tenant_id,
        source_format="honeypot",
    )
    with _SIEM_LOG_LOCK:
        _SIEM_LOG_STORE[tenant_id].append(siem_event)
    _persist_siem_events([siem_event])
    _TENANT_METERING.record_usage(tenant_id=tenant_id, metric="deception_hits", amount=1)
    _persist_usage(tenant_id, "deception_hits", 1)

    detections = SiemRuleEngine(rules=_get_tenant_rules(tenant_id)).evaluate([siem_event])
    dispatched = _dispatch_detection_webhooks(tenant_id, detections)
    audit_block = _anchor_audit_block(
        tenant_id=tenant_id,
        artifact_id=f"decoy-{normalized_hp['event_id']}",
        payload_sha256=hashlib.sha256(json.dumps(normalized_hp, sort_keys=True).encode("utf-8")).hexdigest(),
        category="deception_canary",
    )
    return {
        "tenant_id": tenant_id,
        "event": normalized_hp,
        "detection_count": len(detections),
        "webhook_dispatched_count": dispatched,
        "audit_block": audit_block,
    }


@router.get("/deception/events")
async def list_deception_events(
    limit: int = Query(default=50, ge=1, le=200),
    current_user=Depends(_enterprise_read_auth),
):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    events = _query_siem_events(tenant_id, "honeypot", "all", "", limit)
    return {"tenant_id": tenant_id, "count": len(events), "events": events}


@router.get("/compliance/export")
async def export_signed_compliance_bundle(current_user=Depends(_enterprise_read_auth)):
    """Generate a SHA-256-hashed compliance & audit evidence bundle and anchor it on-chain."""
    import hashlib
    import json

    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    siem_logs = _query_siem_events(tenant_id, "all", "all", "", 500)
    rules = _get_tenant_rules(tenant_id)
    keys = _TENANT_METERING.list_keys(tenant_id=tenant_id)
    usage = _TENANT_METERING.get_usage(tenant_id=tenant_id)
    policies = _load_tenant_segmentation_policies(tenant_id)
    webhooks = _load_tenant_webhooks(tenant_id)
    remediations = _load_remediation_actions(tenant_id)
    chain_resp = await get_tenant_audit_chain(current_user=current_user)

    soc2 = evaluate_compliance_framework(framework="soc2")
    iso = evaluate_compliance_framework(framework="iso_27001")

    bundle = {
        "tenant_id": tenant_id,
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "siem": {"recent_log_count": len(siem_logs), "active_rule_count": len(rules)},
        "metering": {"active_ingestion_keys": sum(1 for k in keys if not k.revoked), "usage": usage},
        "controls": {
            "segmentation_policies": len(policies),
            "webhook_connectors": len(webhooks),
            "remediation_actions": len(remediations),
        },
        "audit_chain": {
            "length": chain_resp["length"],
            "chain_valid": chain_resp["chain_valid"],
            "tampered_blocks": chain_resp["tampered_blocks"],
        },
        "frameworks": {
            "soc2": {"score": soc2.score, "passed": soc2.passed_count, "total": soc2.total_controls},
            "iso_27001": {"score": iso.score, "passed": iso.passed_count, "total": iso.total_controls},
        },
    }
    bundle_sha256 = hashlib.sha256(json.dumps(bundle, sort_keys=True).encode("utf-8")).hexdigest()
    audit_block = _anchor_audit_block(
        tenant_id=tenant_id,
        artifact_id=f"compliance-export-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}",
        payload_sha256=bundle_sha256,
        category="compliance_audit_export",
    )
    return {"bundle": bundle, "bundle_sha256": bundle_sha256, "audit_block": audit_block}


@router.post("/remediation/actions/{action_id}/rollback")
async def rollback_remediation_action(
    action_id: str,
    current_user=Depends(_enterprise_read_auth),
):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    operator = str(getattr(current_user, "username", None) or "operator")
    action = _transition_remediation_action(
        tenant_id=tenant_id,
        action_id=action_id,
        target_status="rolled_back",
        operator=operator,
        category="remediation_rollback",
    )
    return {"tenant_id": tenant_id, "action": action}


@router.post("/deception/ingest", status_code=201)
async def ingest_deception_event(
    payload: DeceptionEventInput,
    current_user=Depends(_enterprise_read_auth),
):
    """Normalize a honeypot/canary interaction, persist telemetry, and anchor forensic digest."""
    import hashlib
    import json
    import secrets

    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    raw = {
        "session_id": payload.session_id.strip() or f"hp-{secrets.token_hex(6)}",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "honeypot_id": payload.honeypot_id.strip(),
        "honeypot_type": payload.honeypot_type.strip().lower(),
        "src_ip": payload.src_ip.strip(),
        "dst_port": payload.dst_port,
        "protocol": payload.protocol.strip().upper(),
        "event_type": payload.event_type.strip(),
        "payload": payload.payload,
    }
    normalized_hp = normalize_honeypot_event(raw)
    siem_event = normalize_log_record(
        raw={
            "event_type": "honeypot_hit",
            "severity": "high",
            "src_ip": normalized_hp["source_ip"],
            "dst_port": normalized_hp["destination_port"],
            "honeypot_id": normalized_hp["honeypot_id"],
            "honeypot_type": normalized_hp["metadata"]["honeypot_type"],
            "message": f"Deception hit on {normalized_hp['honeypot_id']} ({normalized_hp['metadata']['honeypot_type']}:{normalized_hp['destination_port']}) from {normalized_hp['source_ip']}",
        },
        tenant_id=tenant_id,
        source_format="honeypot",
    )
    with _SIEM_LOG_LOCK:
        _SIEM_LOG_STORE[tenant_id].append(siem_event)
    _persist_siem_events([siem_event])
    _TENANT_METERING.record_usage(tenant_id=tenant_id, metric="deception_hits", amount=1)
    _persist_usage(tenant_id, "deception_hits", 1)

    detections = SiemRuleEngine(rules=_get_tenant_rules(tenant_id)).evaluate([siem_event])
    dispatched = _dispatch_detection_webhooks(tenant_id, detections)
    audit_block = _anchor_audit_block(
        tenant_id=tenant_id,
        artifact_id=f"decoy-{normalized_hp['event_id']}",
        payload_sha256=hashlib.sha256(json.dumps(normalized_hp, sort_keys=True).encode("utf-8")).hexdigest(),
        category="deception_canary",
    )
    return {
        "tenant_id": tenant_id,
        "event": normalized_hp,
        "detection_count": len(detections),
        "webhook_dispatched_count": dispatched,
        "audit_block": audit_block,
    }


@router.get("/deception/events")
async def list_deception_events(
    limit: int = Query(default=50, ge=1, le=200),
    current_user=Depends(_enterprise_read_auth),
):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    events = _query_siem_events(tenant_id, "honeypot", "all", "", limit)
    return {"tenant_id": tenant_id, "count": len(events), "events": events}


@router.get("/compliance/export")
async def export_signed_compliance_bundle(current_user=Depends(_enterprise_read_auth)):
    """Generate a SHA-256-hashed compliance & audit evidence bundle and anchor it on-chain."""
    import hashlib
    import json

    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    siem_logs = _query_siem_events(tenant_id, "all", "all", "", 500)
    rules = _get_tenant_rules(tenant_id)
    keys = _TENANT_METERING.list_keys(tenant_id=tenant_id)
    usage = _TENANT_METERING.get_usage(tenant_id=tenant_id)
    policies = _load_tenant_segmentation_policies(tenant_id)
    webhooks = _load_tenant_webhooks(tenant_id)
    remediations = _load_remediation_actions(tenant_id)
    chain_resp = await get_tenant_audit_chain(current_user=current_user)

    soc2 = evaluate_compliance_framework(framework="soc2")
    iso = evaluate_compliance_framework(framework="iso_27001")

    bundle = {
        "tenant_id": tenant_id,
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "siem": {"recent_log_count": len(siem_logs), "active_rule_count": len(rules)},
        "metering": {"active_ingestion_keys": sum(1 for k in keys if not k.revoked), "usage": usage},
        "controls": {
            "segmentation_policies": len(policies),
            "webhook_connectors": len(webhooks),
            "remediation_actions": len(remediations),
        },
        "audit_chain": {
            "length": chain_resp["length"],
            "chain_valid": chain_resp["chain_valid"],
            "tampered_blocks": chain_resp["tampered_blocks"],
        },
        "frameworks": {
            "soc2": {"score": soc2.score, "passed": soc2.passed_count, "total": soc2.total_controls},
            "iso_27001": {"score": iso.score, "passed": iso.passed_count, "total": iso.total_controls},
        },
    }
    bundle_sha256 = hashlib.sha256(json.dumps(bundle, sort_keys=True).encode("utf-8")).hexdigest()
    audit_block = _anchor_audit_block(
        tenant_id=tenant_id,
        artifact_id=f"compliance-export-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}",
        payload_sha256=bundle_sha256,
        category="compliance_audit_export",
    )
    return {"bundle": bundle, "bundle_sha256": bundle_sha256, "audit_block": audit_block}


@router.post("/agents/heartbeat")
async def record_enterprise_agent_heartbeat(
    payload: AgentHeartbeatRequest,
    current_user=Depends(_enterprise_read_auth),
):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    now = datetime.now(timezone.utc)
    record = {
        "tenant_id": tenant_id,
        "agent_id": payload.agent_id.strip(),
        "hostname": payload.hostname.strip(),
        "os_family": payload.os_family.strip().lower(),
        "agent_version": payload.agent_version.strip(),
        "ip_address": payload.ip_address.strip(),
        "status": payload.status.strip().lower(),
        "last_seen": now.isoformat(),
    }
    with _SIEM_LOG_LOCK:
        _AGENT_INVENTORY[tenant_id][record["agent_id"]] = record
    try:
        _ensure_siem_tables()
        db = SessionLocal()
        try:
            existing = (
                db.query(AgentInventoryRow)
                .filter(AgentInventoryRow.tenant_id == tenant_id, AgentInventoryRow.agent_id == record["agent_id"])
                .first()
            )
            if existing:
                existing.hostname = record["hostname"]
                existing.os_family = record["os_family"]
                existing.agent_version = record["agent_version"]
                existing.ip_address = record["ip_address"]
                existing.status = record["status"]
                existing.last_seen = now
            else:
                db.add(
                    AgentInventoryRow(
                        tenant_id=tenant_id,
                        agent_id=record["agent_id"],
                        hostname=record["hostname"],
                        os_family=record["os_family"],
                        agent_version=record["agent_version"],
                        ip_address=record["ip_address"],
                        status=record["status"],
                        last_seen=now,
                    )
                )
            db.commit()
        finally:
            db.close()
    except Exception:
        pass
    return record


@router.get("/agents/inventory")
async def list_enterprise_agents(current_user=Depends(_enterprise_read_auth)):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    agents: list[dict[str, Any]] = []
    try:
        _ensure_siem_tables()
        db = SessionLocal()
        try:
            rows = (
                db.query(AgentInventoryRow)
                .filter(AgentInventoryRow.tenant_id == tenant_id)
                .order_by(AgentInventoryRow.last_seen.desc())
                .all()
            )
            agents = [
                {
                    "tenant_id": r.tenant_id,
                    "agent_id": r.agent_id,
                    "hostname": r.hostname,
                    "os_family": r.os_family,
                    "agent_version": r.agent_version,
                    "ip_address": r.ip_address,
                    "status": r.status,
                    "listening_ports": __import__("json").loads(getattr(r, "listening_ports_json", "[]") or "[]"),
                    "last_seen": r.last_seen.isoformat(),
                }
                for r in rows
            ]
        finally:
            db.close()
    except Exception:
        agents = []
    if not agents:
        with _SIEM_LOG_LOCK:
            agents = list(_AGENT_INVENTORY.get(tenant_id, {}).values())
    return {
        "tenant_id": tenant_id,
        "total_agents": len(agents),
        "agents": agents,
    }


@router.post("/attack-graph/paths")
async def analyze_enterprise_attack_paths(
    payload: AttackGraphPathsRequest,
    current_user=Depends(_enterprise_read_auth),
):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    res = analyze_attack_graph(
        edges=[GraphEdge(source=e.source.strip(), target=e.target.strip(), relation=e.relation) for e in payload.edges],
        source_node=payload.source_node.strip(),
        target_node=payload.target_node.strip(),
    )
    return {
        "tenant_id": tenant_id,
        **asdict(res),
    }


@router.post("/sandbox/analyze")
async def analyze_enterprise_sandbox(
    payload: SandboxAnalyzeRequest,
    current_user=Depends(_enterprise_read_auth),
):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    rep = inspect_artifact_statically(artifact_name=payload.artifact_name.strip(), content=payload.content)
    return {
        "tenant_id": tenant_id,
        **asdict(rep),
    }


def _persist_usage(tenant_id: str, metric: str, amount: int) -> None:
    if amount <= 0:
        return
    try:
        _ensure_siem_tables()
        db = SessionLocal()
        try:
            row = (
                db.query(TenantUsageRow)
                .filter(TenantUsageRow.tenant_id == tenant_id, TenantUsageRow.metric == metric)
                .first()
            )
            if row:
                row.count += amount
            else:
                db.add(TenantUsageRow(tenant_id=tenant_id, metric=metric, count=amount))
            db.commit()
        finally:
            db.close()
    except Exception:
        pass


@router.post("/metering/keys", status_code=201)
async def issue_ingestion_key(
    payload: IssueIngestionKeyRequest,
    current_user=Depends(_enterprise_read_auth),
):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    rec, raw_token = _TENANT_METERING.issue_key(tenant_id=tenant_id, name=payload.name)
    try:
        _ensure_siem_tables()
        db = SessionLocal()
        try:
            db.add(
                IngestionApiKeyRow(
                    key_id=rec.key_id,
                    tenant_id=tenant_id,
                    name=rec.name,
                    key_prefix=rec.key_prefix,
                    key_digest=rec.key_digest,
                    revoked=False,
                )
            )
            db.commit()
        finally:
            db.close()
    except Exception:
        pass
    return {
        "tenant_id": tenant_id,
        "key_id": rec.key_id,
        "name": rec.name,
        "key_prefix": rec.key_prefix,
        "created_at": rec.created_at,
        "token": raw_token,
    }


@router.get("/metering/keys")
async def list_ingestion_keys(current_user=Depends(_enterprise_read_auth)):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    keys: list[IngestionApiKeyRecord] = []
    try:
        _ensure_siem_tables()
        db = SessionLocal()
        try:
            rows = db.query(IngestionApiKeyRow).filter(IngestionApiKeyRow.tenant_id == tenant_id).all()
            keys = [
                IngestionApiKeyRecord(
                    key_id=r.key_id,
                    tenant_id=r.tenant_id,
                    name=r.name,
                    key_prefix=r.key_prefix,
                    key_digest=r.key_digest,
                    created_at=r.created_at.isoformat(),
                    revoked=bool(r.revoked),
                )
                for r in rows
            ]
        finally:
            db.close()
    except Exception:
        keys = []
    if not keys:
        keys = _TENANT_METERING.list_keys(tenant_id=tenant_id)
    return {
        "tenant_id": tenant_id,
        "keys": [
            {
                "key_id": k.key_id,
                "name": k.name,
                "key_prefix": k.key_prefix,
                "created_at": k.created_at,
                "revoked": k.revoked,
            }
            for k in keys
        ],
    }


@router.delete("/metering/keys/{key_id}")
async def revoke_ingestion_key(
    key_id: str,
    current_user=Depends(_enterprise_read_auth),
):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    revoked = _TENANT_METERING.revoke_key(tenant_id=tenant_id, key_id=key_id)
    try:
        _ensure_siem_tables()
        db = SessionLocal()
        try:
            row = (
                db.query(IngestionApiKeyRow)
                .filter(IngestionApiKeyRow.tenant_id == tenant_id, IngestionApiKeyRow.key_id == key_id)
                .first()
            )
            if row:
                row.revoked = True
                db.commit()
                revoked = True
        finally:
            db.close()
    except Exception:
        pass
    if not revoked:
        raise HTTPException(status_code=404, detail="Ingestion API key not found")
    return {"tenant_id": tenant_id, "revoked": key_id}


@router.post("/metering/keys/{key_id}/rotate")
async def rotate_ingestion_key(
    key_id: str,
    current_user=Depends(_enterprise_read_auth),
):
    """Revoke an existing ingestion API key and issue a replacement under the same agent/key name."""
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    existing_name: str | None = None
    for k in _TENANT_METERING.list_keys(tenant_id=tenant_id):
        if k.key_id == key_id and not k.revoked:
            existing_name = k.name
            break
    if existing_name is None:
        try:
            _ensure_siem_tables()
            db = SessionLocal()
            try:
                row = (
                    db.query(IngestionApiKeyRow)
                    .filter(
                        IngestionApiKeyRow.tenant_id == tenant_id,
                        IngestionApiKeyRow.key_id == key_id,
                        IngestionApiKeyRow.revoked.is_(False),
                    )
                    .first()
                )
                if row:
                    existing_name = row.name
                    row.revoked = True
                    db.commit()
            finally:
                db.close()
        except Exception:
            pass
    if existing_name is None:
        raise HTTPException(status_code=404, detail="Active ingestion API key not found")
    _TENANT_METERING.revoke_key(tenant_id=tenant_id, key_id=key_id)
    rec, raw_token = _TENANT_METERING.issue_key(tenant_id=tenant_id, name=existing_name)
    try:
        _ensure_siem_tables()
        db = SessionLocal()
        try:
            row = (
                db.query(IngestionApiKeyRow)
                .filter(IngestionApiKeyRow.tenant_id == tenant_id, IngestionApiKeyRow.key_id == key_id)
                .first()
            )
            if row:
                row.revoked = True
            db.add(
                IngestionApiKeyRow(
                    key_id=rec.key_id,
                    tenant_id=tenant_id,
                    name=rec.name,
                    key_prefix=rec.key_prefix,
                    key_digest=rec.key_digest,
                    revoked=False,
                )
            )
            db.commit()
        finally:
            db.close()
    except Exception:
        pass
    return {
        "tenant_id": tenant_id,
        "rotated_from": key_id,
        "key_id": rec.key_id,
        "name": rec.name,
        "key_prefix": rec.key_prefix,
        "created_at": rec.created_at,
        "token": raw_token,
    }


@router.get("/metering/usage")
async def get_tenant_metering_usage(current_user=Depends(_enterprise_read_auth)):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    usage: dict[str, int] = {}
    try:
        _ensure_siem_tables()
        db = SessionLocal()
        try:
            rows = db.query(TenantUsageRow).filter(TenantUsageRow.tenant_id == tenant_id).all()
            usage = {r.metric: int(r.count) for r in rows}
        finally:
            db.close()
    except Exception:
        usage = {}
    if not usage:
        usage = _TENANT_METERING.get_usage(tenant_id=tenant_id)
    return {
        "tenant_id": tenant_id,
        "usage": usage,
    }


@router.post("/siem/ship")
async def ship_siem_logs_with_ingest_key(
    request: Request,
    payload: SiemEvaluateRequest,
    x_tenant_id: str = Header(..., alias="X-Tenant-ID"),
    x_ingest_key: str = Header(..., alias="X-PhantomNet-Ingest-Key"),
    x_timestamp: str | None = Header(default=None, alias="X-PhantomNet-Timestamp"),
    x_nonce: str | None = Header(default=None, alias="X-PhantomNet-Nonce"),
    x_signature: str | None = Header(default=None, alias="X-PhantomNet-Signature"),
    x_batch_id: str | None = Header(default=None, alias="X-PhantomNet-Batch-ID"),
):
    """External log-shipper endpoint authenticated via SHA-256-hashed ingestion API key + optional HMAC signing & dedup."""
    tid = x_tenant_id.strip()
    verified = _TENANT_METERING.verify_key(tenant_id=tid, raw_token=x_ingest_key.strip())
    if not verified:
        try:
            _ensure_siem_tables()
            db = SessionLocal()
            try:
                digest = TenantMeteringStore._hash_key(x_ingest_key.strip())
                row = (
                    db.query(IngestionApiKeyRow)
                    .filter(
                        IngestionApiKeyRow.tenant_id == tid,
                        IngestionApiKeyRow.key_digest == digest,
                        IngestionApiKeyRow.revoked.is_(False),
                    )
                    .first()
                )
                if row:
                    verified = IngestionApiKeyRecord(
                        key_id=row.key_id,
                        tenant_id=row.tenant_id,
                        name=row.name,
                        key_prefix=row.key_prefix,
                        key_digest=row.key_digest,
                        created_at=row.created_at.isoformat(),
                        revoked=False,
                    )
            finally:
                db.close()
        except Exception:
            pass
    if not verified:
        raise HTTPException(status_code=401, detail="Invalid or revoked ingestion API key")

    raw_body = await request.body()
    _verify_ingest_hmac_and_replay(
        tenant_id=verified.tenant_id,
        key_id=verified.key_id,
        key_digest=verified.key_digest,
        raw_body=raw_body,
        x_timestamp=x_timestamp,
        x_nonce=x_nonce,
        x_signature=x_signature,
    )

    tenant_id = verified.tenant_id
    if x_batch_id and not _claim_ephemeral_token(f"batch:{tenant_id}", x_batch_id.strip(), 3600):
        return {
            "tenant_id": tenant_id,
            "shipper_key_id": verified.key_id,
            "batch_id": x_batch_id.strip(),
            "deduplicated": True,
            "ingested_count": 0,
            "detection_count": 0,
            "webhook_dispatched_count": 0,
            "detections": [],
        }
    events = [
        normalize_log_record(tenant_id=tenant_id, raw=rec, source_format=payload.source_format)
        for rec in payload.records
    ]
    if payload.persist and events:
        _persist_siem_events(events)
        for ev in events:
            if ev.event_type == "agent_heartbeat" and ev.attributes.get("agent_id"):
                _upsert_agent_heartbeat(
                    tenant_id=tenant_id,
                    agent_id=str(ev.attributes.get("agent_id")),
                    hostname=str(ev.attributes.get("hostname", "unknown")),
                    os_family=str(ev.attributes.get("os_family", "linux")),
                    agent_version=str(ev.attributes.get("agent_version", "4.0.0")),
                    ip_address=str(ev.attributes.get("ip_address", "127.0.0.1")),
                    status=str(ev.attributes.get("status", "online")),
                    listening_ports=ev.attributes.get("listening_ports") or [],
                    inbound_connections=int(ev.attributes.get("inbound_connections", 0) or 0),
                    outbound_connections=int(ev.attributes.get("outbound_connections", 0) or 0),
                    rx_bytes=int(ev.attributes.get("rx_bytes", 0) or 0),
                    tx_bytes=int(ev.attributes.get("tx_bytes", 0) or 0),
                    top_remote_ips=ev.attributes.get("top_remote_ips") or [],
                )
    _TENANT_METERING.record_usage(tenant_id=tenant_id, metric="siem_events_ingested", amount=len(events))
    _persist_usage(tenant_id, "siem_events_ingested", len(events))
    detections = SiemRuleEngine(rules=_get_tenant_rules(tenant_id)).evaluate(events)
    correlations = _run_correlation_for_tenant(tenant_id, events)
    threat_intel_hits = _enrich_events_with_threat_intel(tenant_id, events)
    dispatched = _dispatch_detection_webhooks(tenant_id, detections)
    return {
        "tenant_id": tenant_id,
        "shipper_key_id": verified.key_id,
        "ingested_count": len(events),
        "detection_count": len(detections),
        "correlation_count": len(correlations),
        "correlations": correlations,
        "threat_intel_hit_count": len(threat_intel_hits),
        "threat_intel_hits": threat_intel_hits,
        "webhook_dispatched_count": dispatched,
        "detections": [
            {
                "rule_id": d.rule_id,
                "title": d.title,
                "severity": d.severity,
                "mitre_technique": d.mitre_technique,
            }
            for d in detections
        ],
    }


@router.post("/appsec/dependencies")
async def audit_enterprise_dependencies(
    payload: DependencyAuditRequest,
    current_user=Depends(_enterprise_read_auth),
):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    findings = audit_dependencies(
        [
            PackageDependency(ecosystem=d.ecosystem, name=d.name, version=d.version)
            for d in payload.dependencies
        ]
    )
    return {
        "tenant_id": tenant_id,
        "total_checked": len(payload.dependencies),
        "finding_count": len(findings),
        "findings": [asdict(f) for f in findings],
    }


@router.get("/posture/summary")
async def get_enterprise_posture_summary(current_user=Depends(_enterprise_read_auth)):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    siem_logs = _query_siem_events(tenant_id, "all", "all", "", 500)
    rules = _get_tenant_rules(tenant_id)
    keys = _TENANT_METERING.list_keys(tenant_id=tenant_id)
    usage = _TENANT_METERING.get_usage(tenant_id=tenant_id)
    with _SIEM_LOG_LOCK:
        agent_count = len(_AGENT_INVENTORY.get(tenant_id, {}))

    soc2 = evaluate_compliance_framework(framework="soc2")
    iso = evaluate_compliance_framework(framework="iso_27001")
    return {
        "tenant_id": tenant_id,
        "siem": {"recent_log_count": len(siem_logs), "active_rule_count": len(rules)},
        "agents": {"registered_count": agent_count},
        "metering": {"active_ingestion_keys": sum(1 for k in keys if not k.revoked), "usage": usage},
        "frameworks": {
            "soc2": {"score": soc2.score, "passed": soc2.passed_count, "total": soc2.total_controls},
            "iso_27001": {"score": iso.score, "passed": iso.passed_count, "total": iso.total_controls},
        },
    }


@router.post("/network/tls-scan")
async def analyze_tls_and_port_scans(
    payload: TlsScanRequest,
    current_user=Depends(_enterprise_read_auth),
):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    tls_findings = inspect_tls_sessions(
        [
            TlsSessionRecord(
                tenant_id=tenant_id,
                src_ip=s.src_ip,
                dst_ip=s.dst_ip,
                dst_port=s.dst_port,
                ja3_hash=s.ja3_hash,
                tls_version=s.tls_version,
                sni=s.sni,
                self_signed=s.self_signed,
            )
            for s in payload.tls_sessions
        ]
    )
    scan_findings = detect_port_scans(
        [
            PortProbeRecord(
                tenant_id=tenant_id,
                src_ip=p.src_ip,
                dst_ip=p.dst_ip,
                dst_port=p.dst_port,
            )
            for p in payload.port_probes
        ]
    )
    all_findings = tls_findings + scan_findings
    return {
        "tenant_id": tenant_id,
        "finding_count": len(all_findings),
        "findings": [asdict(f) for f in all_findings],
    }


@router.post("/security/webhook-verify")
async def verify_enterprise_webhook_hmac(
    payload: WebhookVerifyRequest,
    current_user=Depends(_enterprise_read_auth),
):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    valid = verify_webhook_signature(
        secret=payload.secret,
        payload_bytes=payload.payload.encode("utf-8"),
        timestamp=payload.timestamp,
        signature=payload.signature,
    )
    return {"tenant_id": tenant_id, "valid": valid}


@router.post("/integrations/webhooks", status_code=201)
async def register_enterprise_webhook(
    payload: WebhookRegisterRequest,
    current_user=Depends(_enterprise_read_auth),
):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    ok, reason = validate_outbound_webhook_url(payload.url)
    if not ok:
        raise HTTPException(status_code=400, detail=reason)

    import hashlib
    import secrets

    webhook_id = f"wh-{secrets.token_hex(6)}"
    secret_digest = hashlib.sha256(payload.signing_secret.encode("utf-8")).hexdigest()
    ts, sample_sig = sign_webhook_payload(secret=payload.signing_secret, payload_bytes=b'{"event":"ping"}')
    record = {
        "webhook_id": webhook_id,
        "tenant_id": tenant_id,
        "name": payload.name.strip(),
        "provider": payload.provider.strip().lower(),
        "url": payload.url.strip(),
        "secret_digest": secret_digest,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    with _SIEM_LOG_LOCK:
        _WEBHOOK_CONNECTORS[tenant_id][webhook_id] = record
    try:
        _ensure_siem_tables()
        db = SessionLocal()
        try:
            db.add(
                WebhookConnectorRow(
                    webhook_id=webhook_id,
                    tenant_id=tenant_id,
                    name=record["name"],
                    provider=record["provider"],
                    url=record["url"],
                    secret_digest=secret_digest,
                )
            )
            db.commit()
        finally:
            db.close()
    except Exception:
        pass
    return {
        "tenant_id": tenant_id,
        "webhook_id": webhook_id,
        "name": record["name"],
        "provider": record["provider"],
        "url": record["url"],
        "sample_timestamp": ts,
        "sample_signature": sample_sig,
    }


def _load_tenant_webhooks(tenant_id: str) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    try:
        _ensure_siem_tables()
        db = SessionLocal()
        try:
            rows = (
                db.query(WebhookConnectorRow)
                .filter(WebhookConnectorRow.tenant_id == tenant_id)
                .order_by(WebhookConnectorRow.id.asc())
                .all()
            )
            items = [
                {
                    "webhook_id": r.webhook_id,
                    "name": r.name,
                    "provider": r.provider,
                    "url": r.url,
                    "secret_digest": r.secret_digest,
                    "created_at": r.created_at.isoformat() if r.created_at else "",
                }
                for r in rows
            ]
        finally:
            db.close()
    except Exception:
        items = []
    if not items:
        with _SIEM_LOG_LOCK:
            items = list(_WEBHOOK_CONNECTORS.get(tenant_id, {}).values())
    return items


def _send_webhook_batch(connectors: list[dict[str, Any]], event_payload: dict[str, Any]) -> None:
    for conn in connectors:
        deliver_signed_webhook(
            url=conn["url"],
            secret_digest_or_key=conn["secret_digest"],
            provider=conn["provider"],
            event_payload={**event_payload, "webhook_id": conn["webhook_id"], "provider": conn["provider"]},
        )


def _dispatch_detection_webhooks(tenant_id: str, detections: list[Any]) -> int:
    high_sev = [d for d in detections if str(getattr(d, "severity", "")).lower() in {"high", "critical"}]
    if not high_sev:
        return 0
    connectors = _load_tenant_webhooks(tenant_id)
    if not connectors:
        return 0
    from threading import Thread

    payload = {
        "event": "phantomnet.siem.detection",
        "tenant_id": tenant_id,
        "detection_count": len(high_sev),
        "detections": [
            {
                "rule_id": d.rule_id,
                "title": d.title,
                "severity": d.severity,
                "mitre_technique": d.mitre_technique,
            }
            for d in high_sev[:10]
        ],
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    Thread(target=_send_webhook_batch, args=(connectors, payload), daemon=True).start()
    return len(connectors)


@router.get("/integrations/webhooks")
async def list_enterprise_webhooks(current_user=Depends(_enterprise_read_auth)):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    items = [
        {
            "webhook_id": w["webhook_id"],
            "name": w["name"],
            "provider": w["provider"],
            "url": w["url"],
            "created_at": w["created_at"],
        }
        for w in _load_tenant_webhooks(tenant_id)
    ]
    return {"tenant_id": tenant_id, "webhooks": items}


@router.delete("/integrations/webhooks/{webhook_id}")
async def delete_enterprise_webhook(
    webhook_id: str,
    current_user=Depends(_enterprise_read_auth),
):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    removed = False
    try:
        _ensure_siem_tables()
        db = SessionLocal()
        try:
            row = (
                db.query(WebhookConnectorRow)
                .filter(
                    WebhookConnectorRow.tenant_id == tenant_id,
                    WebhookConnectorRow.webhook_id == webhook_id,
                )
                .first()
            )
            if row is not None:
                db.delete(row)
                db.commit()
                removed = True
        finally:
            db.close()
    except Exception:
        pass
    with _SIEM_LOG_LOCK:
        if _WEBHOOK_CONNECTORS.get(tenant_id, {}).pop(webhook_id, None) is not None:
            removed = True
    if not removed:
        raise HTTPException(status_code=404, detail="Webhook integration not found")
    return {"tenant_id": tenant_id, "deleted": webhook_id}


@router.post("/integrations/webhooks/{webhook_id}/test")
async def test_enterprise_webhook(
    webhook_id: str,
    current_user=Depends(_enterprise_read_auth),
):
    """Send a signed SSRF-revalidated test event to a registered tenant webhook."""
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    target: dict[str, Any] | None = None
    try:
        _ensure_siem_tables()
        db = SessionLocal()
        try:
            row = (
                db.query(WebhookConnectorRow)
                .filter(
                    WebhookConnectorRow.tenant_id == tenant_id,
                    WebhookConnectorRow.webhook_id == webhook_id,
                )
                .first()
            )
            if row is not None:
                target = {
                    "webhook_id": row.webhook_id,
                    "name": row.name,
                    "provider": row.provider,
                    "url": row.url,
                    "secret_digest": row.secret_digest,
                }
        finally:
            db.close()
    except Exception:
        target = None
    if target is None:
        with _SIEM_LOG_LOCK:
            target = _WEBHOOK_CONNECTORS.get(tenant_id, {}).get(webhook_id)
    if target is None:
        raise HTTPException(status_code=404, detail="Webhook integration not found")

    result = deliver_signed_webhook(
        url=target["url"],
        secret_digest_or_key=target["secret_digest"],
        provider=target["provider"],
        event_payload={
            "event": "phantomnet.webhook.test",
            "tenant_id": tenant_id,
            "webhook_id": webhook_id,
            "provider": target["provider"],
            "timestamp": datetime.now(timezone.utc).isoformat(),
        },
    )
    return {"tenant_id": tenant_id, "webhook_id": webhook_id, **result}


def _anchor_audit_block(
    *,
    tenant_id: str,
    artifact_id: str,
    payload_sha256: str,
    category: str = "forensic_evidence",
) -> dict[str, Any]:
    """Append a hash-linked block to the tenant's immutable audit chain."""
    import hashlib
    import json

    with _SIEM_LOG_LOCK:
        chain = _AUDIT_CHAIN_BLOCKS[tenant_id]
        try:
            _ensure_siem_tables()
            db = SessionLocal()
            try:
                last_row = (
                    db.query(AuditChainBlockRow)
                    .filter(AuditChainBlockRow.tenant_id == tenant_id)
                    .order_by(AuditChainBlockRow.block_index.desc())
                    .first()
                )
            finally:
                db.close()
        except Exception:
            last_row = None

        if last_row is not None:
            prev_hash = last_row.block_hash
            index = last_row.block_index + 1
        else:
            prev_hash = chain[-1]["block_hash"] if chain else "0" * 64
            index = len(chain) + 1

        body = {
            "index": index,
            "tenant_id": tenant_id,
            "artifact_id": artifact_id.strip(),
            "payload_sha256": payload_sha256.strip().lower(),
            "category": category.strip(),
            "previous_hash": prev_hash,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        block_hash = hashlib.sha256(json.dumps(body, sort_keys=True).encode("utf-8")).hexdigest()
        block = {**body, "block_hash": block_hash}
        chain.append(block)
        try:
            _ensure_siem_tables()
            db = SessionLocal()
            try:
                db.add(
                    AuditChainBlockRow(
                        tenant_id=tenant_id,
                        block_index=index,
                        artifact_id=block["artifact_id"],
                        payload_sha256=block["payload_sha256"],
                        category=block["category"],
                        previous_hash=block["previous_hash"],
                        block_hash=block_hash,
                        timestamp=block["timestamp"],
                    )
                )
                db.commit()
            finally:
                db.close()
        except Exception:
            pass
    return block


@router.post("/blockchain/anchor", status_code=201)
async def anchor_tenant_audit_block(
    payload: BlockchainAnchorRequest,
    current_user=Depends(_enterprise_read_auth),
):
    """Anchor an evidence/audit SHA-256 digest onto the tenant's hash-linked audit chain."""
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    return _anchor_audit_block(
        tenant_id=tenant_id,
        artifact_id=payload.artifact_id,
        payload_sha256=payload.payload_sha256,
        category=payload.category,
    )


@router.get("/blockchain/chain")
async def get_tenant_audit_chain(current_user=Depends(_enterprise_read_auth)):
    import hashlib
    import json

    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    chain: list[dict[str, Any]] = []
    try:
        _ensure_siem_tables()
        db = SessionLocal()
        try:
            rows = (
                db.query(AuditChainBlockRow)
                .filter(AuditChainBlockRow.tenant_id == tenant_id)
                .order_by(AuditChainBlockRow.block_index.asc())
                .all()
            )
            chain = [
                {
                    "index": r.block_index,
                    "tenant_id": r.tenant_id,
                    "artifact_id": r.artifact_id,
                    "payload_sha256": r.payload_sha256,
                    "category": r.category,
                    "previous_hash": r.previous_hash,
                    "timestamp": r.timestamp,
                    "block_hash": r.block_hash,
                }
                for r in rows
            ]
        finally:
            db.close()
    except Exception:
        chain = []
    if not chain:
        with _SIEM_LOG_LOCK:
            chain = list(_AUDIT_CHAIN_BLOCKS.get(tenant_id, ()))
    tampered_blocks: list[int] = []
    for i, blk in enumerate(chain):
        expected_prev = chain[i - 1]["block_hash"] if i > 0 else "0" * 64
        body = {
            "index": blk["index"],
            "tenant_id": blk["tenant_id"],
            "artifact_id": blk["artifact_id"],
            "payload_sha256": blk["payload_sha256"],
            "category": blk["category"],
            "previous_hash": blk["previous_hash"],
            "timestamp": blk["timestamp"],
        }
        expected_hash = hashlib.sha256(json.dumps(body, sort_keys=True).encode("utf-8")).hexdigest()
        if blk["previous_hash"] != expected_prev or blk["block_hash"] != expected_hash:
            tampered_blocks.append(blk["index"])
    return {
        "tenant_id": tenant_id,
        "length": len(chain),
        "chain_valid": len(tampered_blocks) == 0,
        "tampered_blocks": tampered_blocks,
        "blocks": chain,
    }


def _is_safe_lab_target(target_scope: str) -> bool:
    t = target_scope.strip().lower()
    if t.startswith("lab-") or t.endswith(".test") or t.endswith(".invalid"):
        return True
    return t.startswith(("192.0.2.", "198.51.100.", "203.0.113."))


@router.get("/bas/scenarios")
async def list_bas_scenarios(current_user=Depends(_enterprise_read_auth)):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    return {"tenant_id": tenant_id, "scenarios": BASELINE_SCENARIOS}


@router.post("/bas/simulate")
async def run_governed_bas_simulation(
    payload: BasSimulateRequest,
    current_user=Depends(_enterprise_read_auth),
):
    """Run a non-destructive BAS telemetry fixture with explicit authorization and audit-chain anchoring."""
    import hashlib
    import json

    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    if not payload.authorized:
        raise HTTPException(status_code=400, detail="Explicit operator authorization is required before simulation.")
    if not _is_safe_lab_target(payload.target_scope):
        raise HTTPException(
            status_code=400,
            detail="Target scope blocked: only lab-* hostnames, .test/.invalid domains, or RFC 5737 test IPs are permitted.",
        )

    scenario = next((s for s in BASELINE_SCENARIOS if s["scenario_id"] == payload.scenario_id.strip()), None)
    if scenario is None:
        raise HTTPException(status_code=404, detail="Unknown BAS scenario_id")

    event_dict = {
        "event_type": scenario["event_type"],
        "severity": scenario["severity"],
        "target_scope": payload.target_scope.strip(),
        "scenario_id": scenario["scenario_id"],
        **scenario["payload"],
    }
    normalized = normalize_log_record(raw=event_dict, tenant_id=tenant_id)
    detections = SiemRuleEngine(rules=_get_tenant_rules(tenant_id)).evaluate([normalized])
    network_findings: list[dict[str, Any]] = []
    if scenario["event_type"] == "dns_query":
        analyzer = NetworkTelemetryAnalyzer()
        dns_findings = analyzer.detect_dns_tunneling(
            [
                DnsQueryRecord(
                    tenant_id=tenant_id,
                    src_ip="198.51.100.10",
                    query_name=str(scenario["payload"].get("query", "a8f3k7m2q9.example.test")),
                )
            ]
        )
        network_findings = [asdict(f) for f in dns_findings]

    evidence_payload = {
        "tenant_id": tenant_id,
        "scenario_id": scenario["scenario_id"],
        "target_scope": payload.target_scope.strip(),
        "detection_count": len(detections),
        "network_finding_count": len(network_findings),
    }
    audit_block = _anchor_audit_block(
        tenant_id=tenant_id,
        artifact_id=f"bas-{scenario['scenario_id']}",
        payload_sha256=hashlib.sha256(json.dumps(evidence_payload, sort_keys=True).encode("utf-8")).hexdigest(),
        category="bas_validation",
    )
    return {
        "tenant_id": tenant_id,
        "scenario": scenario,
        "target_scope": payload.target_scope.strip(),
        "detection_count": len(detections),
        "detections": [
            {
                "rule_id": d.rule_id,
                "title": d.title,
                "severity": d.severity,
                "mitre_technique": d.mitre_technique,
            }
            for d in detections
        ],
        "network_findings": network_findings,
        "audit_block": audit_block,
    }


_ALLOWED_REMEDIATION_TYPES = frozenset({"restart_shipper", "rotate_ingest_key", "quarantine_host", "flush_dns_cache"})


def _load_remediation_actions(tenant_id: str) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    try:
        _ensure_siem_tables()
        db = SessionLocal()
        try:
            rows = (
                db.query(RemediationActionRow)
                .filter(RemediationActionRow.tenant_id == tenant_id)
                .order_by(RemediationActionRow.id.desc())
                .limit(100)
                .all()
            )
            items = [
                {
                    "action_id": r.action_id,
                    "tenant_id": r.tenant_id,
                    "agent_id": r.agent_id,
                    "action_type": r.action_type,
                    "reason": r.reason,
                    "status": r.status,
                    "requested_by": r.requested_by,
                    "approved_by": r.approved_by,
                    "audit_block_hash": r.audit_block_hash,
                    "created_at": r.created_at.isoformat() if r.created_at else "",
                }
                for r in rows
            ]
        finally:
            db.close()
    except Exception:
        items = []
    if not items:
        with _SIEM_LOG_LOCK:
            items = list(_REMEDIATION_ACTIONS.get(tenant_id, {}).values())
    return items


@router.get("/remediation/actions")
async def list_remediation_actions(current_user=Depends(_enterprise_read_auth)):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    return {"tenant_id": tenant_id, "actions": _load_remediation_actions(tenant_id)}


@router.post("/remediation/actions", status_code=201)
async def propose_remediation_action(
    payload: RemediationProposeRequest,
    current_user=Depends(_enterprise_read_auth),
):
    import secrets

    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    action_type = payload.action_type.strip().lower()
    if action_type not in _ALLOWED_REMEDIATION_TYPES:
        raise HTTPException(status_code=400, detail=f"Unsupported remediation action_type: {action_type}")

    action_id = f"rem-{secrets.token_hex(6)}"
    requested_by = str(getattr(current_user, "username", None) or "operator")
    record = {
        "action_id": action_id,
        "tenant_id": tenant_id,
        "agent_id": payload.agent_id.strip(),
        "action_type": action_type,
        "reason": payload.reason.strip(),
        "status": "pending_approval",
        "requested_by": requested_by,
        "approved_by": None,
        "audit_block_hash": None,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    try:
        _ensure_siem_tables()
        db = SessionLocal()
        try:
            db.add(
                RemediationActionRow(
                    action_id=action_id,
                    tenant_id=tenant_id,
                    agent_id=record["agent_id"],
                    action_type=action_type,
                    reason=record["reason"],
                    status="pending_approval",
                    requested_by=requested_by,
                )
            )
            db.commit()
        finally:
            db.close()
    except Exception:
        pass
    with _SIEM_LOG_LOCK:
        _REMEDIATION_ACTIONS[tenant_id][action_id] = record
    return {"tenant_id": tenant_id, "action": record}


def _transition_remediation_action(
    *,
    tenant_id: str,
    action_id: str,
    target_status: str,
    operator: str,
    category: str,
) -> dict[str, Any]:
    import hashlib
    import json

    found: dict[str, Any] | None = None
    for item in _load_remediation_actions(tenant_id):
        if item["action_id"] == action_id:
            found = dict(item)
            break
    if found is None:
        raise HTTPException(status_code=404, detail="Remediation action not found")

    if target_status == "executed" and found["status"] != "pending_approval":
        raise HTTPException(status_code=409, detail=f"Action cannot be approved from status '{found['status']}'")
    if target_status == "rolled_back" and found["status"] != "executed":
        raise HTTPException(status_code=409, detail=f"Action cannot be rolled back from status '{found['status']}'")

    digest_payload = json.dumps(
        {"action_id": action_id, "agent_id": found["agent_id"], "action_type": found["action_type"], "status": target_status, "operator": operator},
        sort_keys=True,
    ).encode("utf-8")
    blk = _anchor_audit_block(
        tenant_id=tenant_id,
        artifact_id=action_id,
        payload_sha256=hashlib.sha256(digest_payload).hexdigest(),
        category=category,
    )
    found["status"] = target_status
    found["approved_by"] = operator
    found["audit_block_hash"] = blk["block_hash"]

    try:
        _ensure_siem_tables()
        db = SessionLocal()
        try:
            row = (
                db.query(RemediationActionRow)
                .filter(
                    RemediationActionRow.tenant_id == tenant_id,
                    RemediationActionRow.action_id == action_id,
                )
                .first()
            )
            if row is not None:
                row.status = target_status
                row.approved_by = operator
                row.audit_block_hash = blk["block_hash"]
                db.commit()
        finally:
            db.close()
    except Exception:
        pass
    with _SIEM_LOG_LOCK:
        _REMEDIATION_ACTIONS[tenant_id][action_id] = found
    return found


@router.post("/remediation/actions/{action_id}/approve")
async def approve_remediation_action(
    action_id: str,
    current_user=Depends(_enterprise_read_auth),
):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    operator = str(getattr(current_user, "username", None) or "operator")
    action = _transition_remediation_action(
        tenant_id=tenant_id,
        action_id=action_id,
        target_status="executed",
        operator=operator,
        category="endpoint_remediation",
    )
    return {"tenant_id": tenant_id, "action": action}


@router.post("/deception/ingest", status_code=201)
async def ingest_deception_event(
    payload: DeceptionEventInput,
    current_user=Depends(_enterprise_read_auth),
):
    """Normalize a honeypot/canary interaction, persist telemetry, and anchor forensic digest."""
    import hashlib
    import json
    import secrets

    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    raw = {
        "session_id": payload.session_id.strip() or f"hp-{secrets.token_hex(6)}",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "honeypot_id": payload.honeypot_id.strip(),
        "honeypot_type": payload.honeypot_type.strip().lower(),
        "src_ip": payload.src_ip.strip(),
        "dst_port": payload.dst_port,
        "protocol": payload.protocol.strip().upper(),
        "event_type": payload.event_type.strip(),
        "payload": payload.payload,
    }
    normalized_hp = normalize_honeypot_event(raw)
    siem_event = normalize_log_record(
        raw={
            "event_type": "honeypot_hit",
            "severity": "high",
            "src_ip": normalized_hp["source_ip"],
            "dst_port": normalized_hp["destination_port"],
            "honeypot_id": normalized_hp["honeypot_id"],
            "honeypot_type": normalized_hp["metadata"]["honeypot_type"],
            "message": f"Deception hit on {normalized_hp['honeypot_id']} ({normalized_hp['metadata']['honeypot_type']}:{normalized_hp['destination_port']}) from {normalized_hp['source_ip']}",
        },
        tenant_id=tenant_id,
        source_format="honeypot",
    )
    with _SIEM_LOG_LOCK:
        _SIEM_LOG_STORE[tenant_id].append(siem_event)
    _persist_siem_events([siem_event])
    _TENANT_METERING.record_usage(tenant_id=tenant_id, metric="deception_hits", amount=1)
    _persist_usage(tenant_id, "deception_hits", 1)

    detections = SiemRuleEngine(rules=_get_tenant_rules(tenant_id)).evaluate([siem_event])
    dispatched = _dispatch_detection_webhooks(tenant_id, detections)
    audit_block = _anchor_audit_block(
        tenant_id=tenant_id,
        artifact_id=f"decoy-{normalized_hp['event_id']}",
        payload_sha256=hashlib.sha256(json.dumps(normalized_hp, sort_keys=True).encode("utf-8")).hexdigest(),
        category="deception_canary",
    )
    return {
        "tenant_id": tenant_id,
        "event": normalized_hp,
        "detection_count": len(detections),
        "webhook_dispatched_count": dispatched,
        "audit_block": audit_block,
    }


@router.get("/deception/events")
async def list_deception_events(
    limit: int = Query(default=50, ge=1, le=200),
    current_user=Depends(_enterprise_read_auth),
):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    events = _query_siem_events(tenant_id, "honeypot", "all", "", limit)
    return {"tenant_id": tenant_id, "count": len(events), "events": events}


@router.get("/compliance/export")
async def export_signed_compliance_bundle(current_user=Depends(_enterprise_read_auth)):
    """Generate a SHA-256-hashed compliance & audit evidence bundle and anchor it on-chain."""
    import hashlib
    import json

    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    siem_logs = _query_siem_events(tenant_id, "all", "all", "", 500)
    rules = _get_tenant_rules(tenant_id)
    keys = _TENANT_METERING.list_keys(tenant_id=tenant_id)
    usage = _TENANT_METERING.get_usage(tenant_id=tenant_id)
    policies = _load_tenant_segmentation_policies(tenant_id)
    webhooks = _load_tenant_webhooks(tenant_id)
    remediations = _load_remediation_actions(tenant_id)
    chain_resp = await get_tenant_audit_chain(current_user=current_user)

    soc2 = evaluate_compliance_framework(framework="soc2")
    iso = evaluate_compliance_framework(framework="iso_27001")

    bundle = {
        "tenant_id": tenant_id,
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "siem": {"recent_log_count": len(siem_logs), "active_rule_count": len(rules)},
        "metering": {"active_ingestion_keys": sum(1 for k in keys if not k.revoked), "usage": usage},
        "controls": {
            "segmentation_policies": len(policies),
            "webhook_connectors": len(webhooks),
            "remediation_actions": len(remediations),
        },
        "audit_chain": {
            "length": chain_resp["length"],
            "chain_valid": chain_resp["chain_valid"],
            "tampered_blocks": chain_resp["tampered_blocks"],
        },
        "frameworks": {
            "soc2": {"score": soc2.score, "passed": soc2.passed_count, "total": soc2.total_controls},
            "iso_27001": {"score": iso.score, "passed": iso.passed_count, "total": iso.total_controls},
        },
    }
    bundle_sha256 = hashlib.sha256(json.dumps(bundle, sort_keys=True).encode("utf-8")).hexdigest()
    audit_block = _anchor_audit_block(
        tenant_id=tenant_id,
        artifact_id=f"compliance-export-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}",
        payload_sha256=bundle_sha256,
        category="compliance_audit_export",
    )
    return {"bundle": bundle, "bundle_sha256": bundle_sha256, "audit_block": audit_block}


@router.post("/remediation/actions/{action_id}/rollback")
async def rollback_remediation_action(
    action_id: str,
    current_user=Depends(_enterprise_read_auth),
):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    operator = str(getattr(current_user, "username", None) or "operator")
    action = _transition_remediation_action(
        tenant_id=tenant_id,
        action_id=action_id,
        target_status="rolled_back",
        operator=operator,
        category="remediation_rollback",
    )
    return {"tenant_id": tenant_id, "action": action}


@router.post("/deception/ingest", status_code=201)
async def ingest_deception_event(
    payload: DeceptionEventInput,
    current_user=Depends(_enterprise_read_auth),
):
    """Normalize a honeypot/canary interaction, persist telemetry, and anchor forensic digest."""
    import hashlib
    import json
    import secrets

    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    raw = {
        "session_id": payload.session_id.strip() or f"hp-{secrets.token_hex(6)}",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "honeypot_id": payload.honeypot_id.strip(),
        "honeypot_type": payload.honeypot_type.strip().lower(),
        "src_ip": payload.src_ip.strip(),
        "dst_port": payload.dst_port,
        "protocol": payload.protocol.strip().upper(),
        "event_type": payload.event_type.strip(),
        "payload": payload.payload,
    }
    normalized_hp = normalize_honeypot_event(raw)
    siem_event = normalize_log_record(
        raw={
            "event_type": "honeypot_hit",
            "severity": "high",
            "src_ip": normalized_hp["source_ip"],
            "dst_port": normalized_hp["destination_port"],
            "honeypot_id": normalized_hp["honeypot_id"],
            "honeypot_type": normalized_hp["metadata"]["honeypot_type"],
            "message": f"Deception hit on {normalized_hp['honeypot_id']} ({normalized_hp['metadata']['honeypot_type']}:{normalized_hp['destination_port']}) from {normalized_hp['source_ip']}",
        },
        tenant_id=tenant_id,
        source_format="honeypot",
    )
    with _SIEM_LOG_LOCK:
        _SIEM_LOG_STORE[tenant_id].append(siem_event)
    _persist_siem_events([siem_event])
    _TENANT_METERING.record_usage(tenant_id=tenant_id, metric="deception_hits", amount=1)
    _persist_usage(tenant_id, "deception_hits", 1)

    detections = SiemRuleEngine(rules=_get_tenant_rules(tenant_id)).evaluate([siem_event])
    dispatched = _dispatch_detection_webhooks(tenant_id, detections)
    audit_block = _anchor_audit_block(
        tenant_id=tenant_id,
        artifact_id=f"decoy-{normalized_hp['event_id']}",
        payload_sha256=hashlib.sha256(json.dumps(normalized_hp, sort_keys=True).encode("utf-8")).hexdigest(),
        category="deception_canary",
    )
    return {
        "tenant_id": tenant_id,
        "event": normalized_hp,
        "detection_count": len(detections),
        "webhook_dispatched_count": dispatched,
        "audit_block": audit_block,
    }


@router.get("/deception/events")
async def list_deception_events(
    limit: int = Query(default=50, ge=1, le=200),
    current_user=Depends(_enterprise_read_auth),
):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    events = _query_siem_events(tenant_id, "honeypot", "all", "", limit)
    return {"tenant_id": tenant_id, "count": len(events), "events": events}


@router.get("/compliance/export")
async def export_signed_compliance_bundle(current_user=Depends(_enterprise_read_auth)):
    """Generate a SHA-256-hashed compliance & audit evidence bundle and anchor it on-chain."""
    import hashlib
    import json

    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    siem_logs = _query_siem_events(tenant_id, "all", "all", "", 500)
    rules = _get_tenant_rules(tenant_id)
    keys = _TENANT_METERING.list_keys(tenant_id=tenant_id)
    usage = _TENANT_METERING.get_usage(tenant_id=tenant_id)
    policies = _load_tenant_segmentation_policies(tenant_id)
    webhooks = _load_tenant_webhooks(tenant_id)
    remediations = _load_remediation_actions(tenant_id)
    chain_resp = await get_tenant_audit_chain(current_user=current_user)

    soc2 = evaluate_compliance_framework(framework="soc2")
    iso = evaluate_compliance_framework(framework="iso_27001")

    bundle = {
        "tenant_id": tenant_id,
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "siem": {"recent_log_count": len(siem_logs), "active_rule_count": len(rules)},
        "metering": {"active_ingestion_keys": sum(1 for k in keys if not k.revoked), "usage": usage},
        "controls": {
            "segmentation_policies": len(policies),
            "webhook_connectors": len(webhooks),
            "remediation_actions": len(remediations),
        },
        "audit_chain": {
            "length": chain_resp["length"],
            "chain_valid": chain_resp["chain_valid"],
            "tampered_blocks": chain_resp["tampered_blocks"],
        },
        "frameworks": {
            "soc2": {"score": soc2.score, "passed": soc2.passed_count, "total": soc2.total_controls},
            "iso_27001": {"score": iso.score, "passed": iso.passed_count, "total": iso.total_controls},
        },
    }
    bundle_sha256 = hashlib.sha256(json.dumps(bundle, sort_keys=True).encode("utf-8")).hexdigest()
    audit_block = _anchor_audit_block(
        tenant_id=tenant_id,
        artifact_id=f"compliance-export-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}",
        payload_sha256=bundle_sha256,
        category="compliance_audit_export",
    )
    return {"bundle": bundle, "bundle_sha256": bundle_sha256, "audit_block": audit_block}

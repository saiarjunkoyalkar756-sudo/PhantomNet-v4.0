"""Enterprise SIEM, Networking, AppSec, and Optional AI Triage routes."""
from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import asdict
from datetime import datetime, timezone
from threading import Lock
from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from backend_api.ai_agent_orchestrator.triage_copilot import TriageCopilot
from backend_api.networking.telemetry_analyzer import (
    DnsQueryRecord,
    FlowRecord,
    NetworkTelemetryAnalyzer,
    SegmentationRule,
)
from backend_api.security.appsec_posture import ApiEndpointSpec, AppSecPostureEngine
from backend_api.iam_service.policy import require_capability
from backend_api.siem_ingest_service.rule_engine import (
    DEFAULT_ENTERPRISE_RULES,
    NormalizedSiemEvent,
    SiemRuleEngine,
    normalize_log_record,
)

router = APIRouter(prefix="/api/enterprise", tags=["enterprise-soc"])
_enterprise_read_auth = require_capability("alerts:read")

_SIEM_LOG_LOCK = Lock()
_SIEM_LOG_STORE: dict[str, deque[NormalizedSiemEvent]] = defaultdict(lambda: deque(maxlen=5000))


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


@router.post("/network/analyze")
async def analyze_network_telemetry(
    payload: NetworkAnalyzeRequest,
    current_user=Depends(_enterprise_read_auth),
):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    rules = [
        SegmentationRule(src_zone=r.src_zone, dst_zone=r.dst_zone, allowed_ports=frozenset(r.allowed_ports))
        for r in payload.segmentation_rules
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
        with _SIEM_LOG_LOCK:
            _SIEM_LOG_STORE[tenant_id].extendleft(reversed(events))
    detections = SiemRuleEngine().evaluate(events)
    return {
        "tenant_id": tenant_id,
        "ingested_count": len(events),
        "detection_count": len(detections),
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


@router.get("/siem/logs")
async def query_siem_logs(
    q: str = Query(default="", max_length=200),
    source_format: str = Query(default="all"),
    severity: str = Query(default="all"),
    limit: int = Query(default=100, ge=1, le=500),
    current_user=Depends(_enterprise_read_auth),
):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    needle = q.strip().lower()
    fmt_filter = source_format.strip().lower()
    sev_filter = severity.strip().lower()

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

    return {
        "tenant_id": tenant_id,
        "total_matching": len(items),
        "items": items,
    }


@router.get("/siem/rules")
async def list_siem_rules(current_user=Depends(_enterprise_read_auth)):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    return {
        "tenant_id": tenant_id,
        "rules": [
            {
                "rule_id": r.rule_id,
                "title": r.title,
                "severity": r.severity,
                "mitre_technique": r.mitre_technique,
            }
            for r in DEFAULT_ENTERPRISE_RULES
        ],
    }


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

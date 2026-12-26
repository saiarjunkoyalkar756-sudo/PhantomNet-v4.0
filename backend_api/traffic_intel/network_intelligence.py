"""Network & Traffic AI Intelligence Engine (Simulation-Only Pillar).

Extends PhantomNet's existing `backend_api/traffic_intel/` module with:
  - Canonical data quality evaluation (duplicates, missing metadata, conflicts, unknown protocols)
  - Deterministic traffic, DNS, HTTP/TLS/TCP/UDP protocol & baseline behaviour analytics
  - Evidence-backed network topology graph construction
  - 9 specialized Network AI Agent specs with Level A / B / C orchestrated analysis
  - Strict Level 3 governance boundary (`LIVE_TELEMETRY_DISABLED`, `ENFORCEMENT_DISABLED`)

Zero duplicate storage systems, zero new Alembic migrations, zero live network
capture or active enforcement.
"""

from __future__ import annotations

import hashlib
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any, Literal
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from backend_api.shared.database import GraphNodeRow
from backend_api.shared.execution_event_repository import ExecutionEventRepository
from backend_api.traffic_intel.models import NormalizedTrafficEvent
from backend_api.traffic_intel.pipeline import correlate_events

NETWORK_INTELLIGENCE_VERSION = "1.0.0"
NETWORK_RUN_SCOPE = "network_intelligence_run"
_RUN_NODE_TYPE = "network_analysis_run"

AnalysisDepth = Literal["A", "B", "C"]

SYSTEM_GOVERNANCE_STATES: tuple[str, ...] = (
    "SYNTHETIC",
    "OFFLINE_REPLAY",
    "OBSERVATION_DESIGNED",
    "LIVE_TELEMETRY_DISABLED",
    "ENFORCEMENT_DISABLED",
)

KNOWN_PROTOCOLS: frozenset[str] = frozenset(
    {"HTTP", "HTTPS", "DNS", "TLS", "TCP", "UDP", "GRPC-SIM", "UDP-SIM", "SSH"}
)


def _utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _stable_id(prefix: str, key: str) -> str:
    return f"{prefix}-{hashlib.sha256(key.encode('utf-8')).hexdigest()[:12]}"


@dataclass(frozen=True)
class NetworkAgentSpec:
    role_key: str
    title: str
    depth_levels: tuple[AnalysisDepth, ...]
    responsibility: str
    can_self_approve: bool = False
    simulation_only: bool = True

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


NETWORK_SPECIALIST_AGENTS: tuple[NetworkAgentSpec, ...] = (
    NetworkAgentSpec("network_traffic", "Network Traffic Agent", ("B", "C"), "Interprets normalized flow records and traffic window changes."),
    NetworkAgentSpec("traffic_behaviour", "Traffic Behaviour Agent", ("B", "C"), "Evaluates deterministic behavioural deviations against baselines."),
    NetworkAgentSpec("dns_intelligence", "DNS Intelligence Agent", ("B", "C"), "Analyzes synthetic DNS query/response metadata and anomalies."),
    NetworkAgentSpec("protocol_intelligence", "Protocol Intelligence Agent", ("B", "C"), "Interprets TCP, UDP, HTTP, TLS, and DNS metadata distributions."),
    NetworkAgentSpec("network_topology", "Network Topology Agent", ("B", "C"), "Explains evidence-backed asset communication graphs."),
    NetworkAgentSpec("network_correlation", "Network Correlation Agent", ("B", "C"), "Connects related network findings and surfaces contradictions."),
    NetworkAgentSpec("network_investigation", "Network Investigation Agent", ("C",), "Builds timelines and separates verified facts from hypotheses."),
    NetworkAgentSpec("network_risk_assessment", "Network Risk Assessment Agent", ("C",), "Evaluates severity, confidence, impact, and uncertainty."),
    NetworkAgentSpec("network_qa", "Network QA Agent", ("C",), "Independently validates evidence refs and rejects unsupported claims."),
)


def evaluate_data_quality(events: list[NormalizedTrafficEvent]) -> dict[str, Any]:
    """Assess completeness, duplicates, unknown protocols, and metadata conflicts."""
    seen_ids: set[str] = set()
    duplicates = 0
    unknown_protocols = 0
    missing_metadata = 0
    conflicts = 0
    prev_ts: str | None = None
    out_of_order = 0
    pair_directions: dict[tuple[str, str], set[str]] = defaultdict(set)

    for ev in events:
        if ev.event_id in seen_ids:
            duplicates += 1
        seen_ids.add(ev.event_id)
        if ev.protocol_label.upper() not in KNOWN_PROTOCOLS:
            unknown_protocols += 1
        if not ev.metadata:
            missing_metadata += 1
        if prev_ts is not None and ev.timestamp < prev_ts:
            out_of_order += 1
        prev_ts = ev.timestamp
        pair_directions[(ev.source_id, ev.destination_id)].add(ev.direction)

    for dirs in pair_directions.values():
        if len(dirs) > 1:
            conflicts += 1

    total = len(events)
    issues = duplicates + unknown_protocols + missing_metadata + out_of_order + conflicts
    status = "empty" if total == 0 else ("good" if issues == 0 else "degraded")
    return {
        "total_events": total,
        "unique_events": len(seen_ids),
        "duplicate_count": duplicates,
        "unknown_protocol_count": unknown_protocols,
        "missing_metadata_count": missing_metadata,
        "out_of_order_count": out_of_order,
        "metadata_conflict_count": conflicts,
        "quality_status": status,
        "missing_telemetry_treated_as_benign": False,
        "is_synthetic": True,
    }


def compute_traffic_analytics(events: list[NormalizedTrafficEvent]) -> dict[str, Any]:
    """Compute persisted-data-backed traffic volume, protocol, and relationship metrics."""
    proto_dist = dict(Counter(e.protocol_label for e in events))
    dir_dist = dict(Counter(e.direction for e in events))
    cat_dist = dict(Counter(e.event_category for e in events))
    pair_counts = Counter((e.source_id, e.destination_id) for e in events)
    asset_counts = Counter(e.source_id for e in events) + Counter(e.destination_id for e in events)

    total_bytes = sum(int(e.metadata.get("bytes_sent", 0) or 0) + int(e.metadata.get("bytes_received", 0) or 0) for e in events)
    total_packets = sum(int(e.metadata.get("packets_sent", 0) or 0) + int(e.metadata.get("packets_received", 0) or 0) for e in events)
    durations = [float(e.metadata["duration"]) for e in events if isinstance(e.metadata.get("duration"), (int, float))]

    return {
        "sample_size": len(events),
        "flow_count": len(pair_counts),
        "protocol_distribution": proto_dist,
        "direction_distribution": dir_dist,
        "category_distribution": cat_dist,
        "total_bytes": total_bytes,
        "total_packets": total_packets,
        "avg_duration_ms": round(sum(durations) / len(durations), 2) if durations else None,
        "top_relationships": [
            {"source_id": src, "destination_id": dst, "event_count": cnt}
            for (src, dst), cnt in pair_counts.most_common(10)
        ],
        "top_assets": [
            {"asset_id": aid, "event_count": cnt}
            for aid, cnt in asset_counts.most_common(10)
        ],
        "calculated_at": _utc_iso(),
        "is_synthetic": True,
    }


def analyze_dns_metadata(events: list[NormalizedTrafficEvent]) -> dict[str, Any]:
    """Analyze synthetic DNS query/response metadata (never claims confirmed tunnelling)."""
    dns_events = [
        e for e in events
        if e.protocol_label.upper() == "DNS"
        or "dns_query" in e.metadata
        or "query_name" in e.metadata
        or "query" in e.metadata
    ]
    qtypes: Counter[str] = Counter()
    rcodes: Counter[str] = Counter()
    domains: Counter[str] = Counter()
    lengths: list[int] = []
    evidence_refs: list[str] = []

    for e in dns_events:
        qname = str(e.metadata.get("query_name") or e.metadata.get("dns_query") or e.metadata.get("query") or "").strip()
        qtype = str(e.metadata.get("query_type") or "UNKNOWN").upper()
        rcode = str(e.metadata.get("rcode") or "UNKNOWN").upper()
        qtypes[qtype] += 1
        rcodes[rcode] += 1
        if qname:
            domains[qname] += 1
            lengths.append(len(qname))
        evidence_refs.append(e.event_id)

    nxdomain_count = rcodes.get("NXDOMAIN", 0)
    long_queries = sum(1 for n in lengths if n >= 45)
    tunnelling_indicator = long_queries >= 2

    return {
        "dns_event_count": len(dns_events),
        "query_type_distribution": dict(qtypes),
        "response_code_distribution": dict(rcodes),
        "unique_domains": len(domains),
        "nxdomain_count": nxdomain_count,
        "nxdomain_ratio": round(nxdomain_count / len(dns_events), 4) if dns_events else 0.0,
        "avg_query_length": round(sum(lengths) / len(lengths), 2) if lengths else None,
        "repeated_queries": [
            {"domain": d, "count": c} for d, c in domains.most_common(5) if c >= 2
        ],
        "synthetic_tunnelling_indicator": tunnelling_indicator,
        "confirmed_tunnelling": False,
        "evidence_refs": evidence_refs[:50],
        "is_synthetic": True,
    }


def analyze_protocol_metadata(events: list[NormalizedTrafficEvent]) -> dict[str, Any]:
    """Summarize HTTP, TLS, TCP, and UDP metadata (zero payload inspection)."""
    http_methods: Counter[str] = Counter()
    http_statuses: Counter[str] = Counter()
    tls_versions: Counter[str] = Counter()
    tls_outcomes: Counter[str] = Counter()
    conn_states: Counter[str] = Counter()

    for e in events:
        m = e.metadata or {}
        http_method = m.get("http_method") or m.get("method")
        if http_method:
            http_methods[str(http_method).upper()] += 1
        http_status = m.get("http_status") if m.get("http_status") is not None else m.get("status")
        if http_status is not None:
            http_statuses[str(http_status)] += 1
        if m.get("tls_version"):
            tls_versions[str(m["tls_version"])] += 1
        if m.get("tls_handshake_outcome"):
            tls_outcomes[str(m["tls_handshake_outcome"])] += 1
        if m.get("connection_state"):
            conn_states[str(m["connection_state"]).upper()] += 1

    return {
        "http": {"method_distribution": dict(http_methods), "status_distribution": dict(http_statuses)},
        "tls": {"version_distribution": dict(tls_versions), "handshake_outcomes": dict(tls_outcomes)},
        "transport": {"connection_state_distribution": dict(conn_states)},
        "encrypted_payload_visibility": False,
        "sensitive_content_collected": False,
        "is_synthetic": True,
    }


def analyze_network_behaviour(
    events: list[NormalizedTrafficEvent],
    *,
    tenant_id: UUID,
    baseline_max_pair_events: int = 4,
    baseline_max_protocols: int = 2,
) -> list[dict[str, Any]]:
    """Produce explainable behavioural deviation findings against deterministic baselines."""
    if not events:
        return []
    findings: list[dict[str, Any]] = []
    pair_events: dict[tuple[str, str], list[NormalizedTrafficEvent]] = defaultdict(list)
    for ev in events:
        pair_events[(ev.source_id, ev.destination_id)].append(ev)

    for (src, dst), items in sorted(pair_events.items()):
        if len(items) > baseline_max_pair_events:
            findings.append({
                "finding_id": _stable_id("nbf", f"{tenant_id}|freq|{src}|{dst}|{len(items)}"),
                "tenant_id": str(tenant_id),
                "behaviour_category": "unusual_connection_frequency",
                "baseline_reference": f"baseline:max_pair_events={baseline_max_pair_events}",
                "observed_value": len(items),
                "expected_range": f"0..{baseline_max_pair_events}",
                "deviation_explanation": f"Observed {len(items)} synthetic events from {src} to {dst} (above baseline {baseline_max_pair_events}).",
                "supporting_evidence": [i.event_id for i in items],
                "confidence": 0.78,
                "severity": "medium",
                "is_malicious_confirmed": False,
                "alternative_explanations": ["Scheduled batch sync", "Retry loop after transient timeout", "Synthetic burst fixture"],
                "investigation_recommendation": "Correlate with authentication and endpoint context before escalating.",
                "is_synthetic": True,
            })

    protocols = sorted({e.protocol_label for e in events})
    if len(protocols) > baseline_max_protocols:
        findings.append({
            "finding_id": _stable_id("nbf", f"{tenant_id}|proto|{','.join(protocols)}"),
            "tenant_id": str(tenant_id),
            "behaviour_category": "unusual_protocol_distribution",
            "baseline_reference": f"baseline:max_protocols={baseline_max_protocols}",
            "observed_value": protocols,
            "expected_range": f"<= {baseline_max_protocols} protocols",
            "deviation_explanation": f"Observed {len(protocols)} distinct protocol labels ({', '.join(protocols)}).",
            "supporting_evidence": [e.event_id for e in events[:10]],
            "confidence": 0.65,
            "severity": "low",
            "is_malicious_confirmed": False,
            "alternative_explanations": ["Service migration to gRPC", "Diagnostic UDP health check"],
            "investigation_recommendation": "Confirm protocol against approved segment baseline.",
            "is_synthetic": True,
        })

    return findings


def build_network_topology(events: list[NormalizedTrafficEvent]) -> dict[str, Any]:
    """Construct an evidence-backed synthetic asset communication graph."""
    nodes: dict[str, dict[str, Any]] = {}
    edge_events: dict[tuple[str, str, str], list[str]] = defaultdict(list)

    for ev in events:
        for aid in (ev.source_id, ev.destination_id):
            if aid not in nodes:
                nodes[aid] = {
                    "id": aid,
                    "label": aid,
                    "node_type": "service" if aid.startswith("svc-") else "asset",
                    "segment": str(ev.metadata.get("segment") or "default-sim-segment"),
                    "is_synthetic": True,
                }
        edge_events[(ev.source_id, ev.destination_id, ev.protocol_label)].append(ev.event_id)

    edges = [
        {
            "source": src,
            "target": dst,
            "protocol_label": proto,
            "event_count": len(eids),
            "evidence_refs": eids[:20],
            "is_synthetic": True,
        }
        for (src, dst, proto), eids in sorted(edge_events.items())
    ]
    return {
        "nodes": list(nodes.values()),
        "edges": edges,
        "node_count": len(nodes),
        "edge_count": len(edges),
        "fabricated_relationships": False,
        "is_synthetic": True,
    }


async def run_network_intelligence_analysis(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    events: list[NormalizedTrafficEvent],
    depth: AnalysisDepth = "C",
    actor: str = "network_intelligence_engine",
) -> dict[str, Any]:
    """Execute Level A/B/C synthetic network intelligence analysis with persisted audit record."""
    run_id = f"net-{uuid4().hex[:12]}"
    data_quality = evaluate_data_quality(events)
    analytics = compute_traffic_analytics(events)
    dns = analyze_dns_metadata(events)
    protocol = analyze_protocol_metadata(events)
    behaviour_findings = analyze_network_behaviour(events, tenant_id=tenant_id)
    topology = build_network_topology(events)
    correlations = correlate_events(events, window_seconds=300)

    selected_agents = [a.role_key for a in NETWORK_SPECIALIST_AGENTS if depth in a.depth_levels]
    agent_outputs: list[dict[str, Any]] = []
    for role_key in selected_agents:
        ev_refs = [e.event_id for e in events[:10]]
        if role_key == "network_qa":
            unsupported = [f for f in behaviour_findings if not f.get("supporting_evidence")]
            qa_status = "reject" if unsupported else ("escalate" if data_quality["metadata_conflict_count"] > 0 else "pass")
            agent_outputs.append({
                "role_key": role_key,
                "status": "completed",
                "qa_status": qa_status,
                "unsupported_conclusions": len(unsupported),
                "evidence_validation": "pass" if not unsupported else "fail",
                "can_self_approve": False,
                "is_synthetic": True,
            })
        else:
            agent_outputs.append({
                "role_key": role_key,
                "status": "completed",
                "supporting_evidence_refs": ev_refs,
                "confidence": 0.8 if events else 0.0,
                "can_self_approve": False,
                "is_synthetic": True,
            })

    qa_entry = next((o for o in agent_outputs if o["role_key"] == "network_qa"), None)
    result: dict[str, Any] = {
        "run_id": run_id,
        "engine_version": NETWORK_INTELLIGENCE_VERSION,
        "depth": depth,
        "tenant_id": str(tenant_id),
        "governance_states": list(SYSTEM_GOVERNANCE_STATES),
        "live_telemetry_enabled": False,
        "enforcement_enabled": False,
        "enforcement_executed": False,
        "is_simulated": True,
        "is_synthetic": True,
        "data_quality": data_quality,
        "traffic_analytics": analytics,
        "dns_analytics": dns,
        "protocol_analytics": protocol,
        "behaviour_findings": behaviour_findings,
        "correlation_count": len(correlations),
        "topology": topology,
        "selected_agents": selected_agents,
        "agent_outputs": agent_outputs,
        "qa_status": qa_entry["qa_status"] if qa_entry else "not_run",
        "created_at": _utc_iso(),
    }

    db.add(
        GraphNodeRow(
            tenant_id=tenant_id,
            graph_scope=NETWORK_RUN_SCOPE,
            node_key=f"net:{run_id}",
            node_type=_RUN_NODE_TYPE,
            label=f"Network AI Analysis Level {depth} ({len(events)} events)",
            evidence_ids=[e.event_id for e in events[:20]],
            attributes=result,
        )
    )
    await db.flush()
    await ExecutionEventRepository().append_event(
        db,
        tenant_id=tenant_id,
        actor=actor,
        action="network_intelligence.analysis_completed",
        message=f"Completed Level {depth} synthetic network analysis {run_id}",
        payload={"run_id": run_id, "depth": depth, "event_count": len(events), "enforcement_executed": False},
    )
    await db.flush()
    return result

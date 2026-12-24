"""Normalization, deterministic correlation, and rule-based classification pipeline.

Uses strictly deterministic rules over synthetic events (`is_synthetic = True`).
Never claims any observation is a confirmed real-world attack.
"""

from __future__ import annotations

import hashlib
from collections import Counter, defaultdict
from datetime import datetime, timezone
from uuid import UUID

from backend_api.traffic_intel.models import (
    RULE_VERSION,
    CorrelationGroup,
    EvidenceRecord,
    NormalizedTrafficEvent,
    SyntheticTrafficEventInput,
    TrafficClassification,
)


def _to_utc_iso(value: str | datetime) -> str:
    if isinstance(value, datetime):
        dt = value
    else:
        raw = value.strip()
        if raw.endswith("Z"):
            raw = raw[:-1] + "+00:00"
        dt = datetime.fromisoformat(raw)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _parse_utc(iso_str: str) -> datetime:
    raw = iso_str[:-1] + "+00:00" if iso_str.endswith("Z") else iso_str
    return datetime.fromisoformat(raw).astimezone(timezone.utc)


def _stable_id(prefix: str, key: str) -> str:
    digest = hashlib.sha256(key.encode("utf-8")).hexdigest()[:12]
    return f"{prefix}-{digest}"


def normalize_event(raw: SyntheticTrafficEventInput, *, tenant_id: UUID) -> NormalizedTrafficEvent:
    """Normalize and validate a synthetic traffic event into canonical form."""
    if raw.is_synthetic is not True:
        raise ValueError("Only synthetic events (is_synthetic=True) are accepted.")
    ts = _to_utc_iso(raw.timestamp)
    source_id = raw.source_id.strip().lower()
    destination_id = raw.destination_id.strip().lower()
    protocol_label = raw.protocol_label.strip().upper()
    if not source_id or not destination_id or not protocol_label:
        raise ValueError("source_id, destination_id, and protocol_label must be non-empty.")
    event_id = (
        raw.event_id.strip()
        if raw.event_id
        else _stable_id("syn", f"{tenant_id}|{ts}|{source_id}|{destination_id}|{protocol_label}|{raw.scenario}")
    )
    return NormalizedTrafficEvent(
        event_id=event_id,
        tenant_id=tenant_id,
        timestamp=ts,
        source_id=source_id,
        destination_id=destination_id,
        protocol_label=protocol_label,
        event_category=raw.event_category,
        direction=raw.direction,
        metadata=dict(raw.metadata or {}),
        is_synthetic=True,
        provenance=raw.provenance.strip(),
        scenario=raw.scenario.strip(),
    )


def correlate_events(
    events: list[NormalizedTrafficEvent],
    *,
    window_seconds: int = 300,
) -> list[CorrelationGroup]:
    """Deterministically group synthetic events by source, destination, and time window."""
    if not events:
        return []
    win = max(60, int(window_seconds))
    ordered = sorted(events, key=lambda e: (e.timestamp, e.event_id))

    by_pair_window: dict[tuple[str, str, int], list[NormalizedTrafficEvent]] = defaultdict(list)
    by_source: dict[str, list[NormalizedTrafficEvent]] = defaultdict(list)
    by_dest: dict[str, list[NormalizedTrafficEvent]] = defaultdict(list)

    for ev in ordered:
        epoch = int(_parse_utc(ev.timestamp).timestamp())
        bucket = (epoch // win) * win
        by_pair_window[(ev.source_id, ev.destination_id, bucket)].append(ev)
        by_source[ev.source_id].append(ev)
        by_dest[ev.destination_id].append(ev)

    groups: list[CorrelationGroup] = []
    for (src, dst, bucket), items in sorted(by_pair_window.items()):
        if len(items) < 2:
            continue
        w_start = datetime.fromtimestamp(bucket, tz=timezone.utc).isoformat().replace("+00:00", "Z")
        w_end = datetime.fromtimestamp(bucket + win, tz=timezone.utc).isoformat().replace("+00:00", "Z")
        groups.append(
            CorrelationGroup(
                correlation_id=_stable_id("cor", f"sdw|{src}|{dst}|{bucket}"),
                group_by="source_destination_window",
                group_key=f"{src} -> {dst}",
                window_start=w_start,
                window_end=w_end,
                event_ids=[i.event_id for i in items],
                event_count=len(items),
                summary=f"{len(items)} synthetic events from {src} to {dst} within {win}s window.",
                is_synthetic=True,
            )
        )

    for src, items in sorted(by_source.items()):
        if len(items) < 3:
            continue
        groups.append(
            CorrelationGroup(
                correlation_id=_stable_id("cor", f"src|{src}|{items[0].timestamp}|{items[-1].timestamp}"),
                group_by="source",
                group_key=src,
                window_start=items[0].timestamp,
                window_end=items[-1].timestamp,
                event_ids=[i.event_id for i in items],
                event_count=len(items),
                summary=f"{len(items)} synthetic events originated from {src}.",
                is_synthetic=True,
            )
        )

    for dst, items in sorted(by_dest.items()):
        if len(items) < 3:
            continue
        groups.append(
            CorrelationGroup(
                correlation_id=_stable_id("cor", f"dst|{dst}|{items[0].timestamp}|{items[-1].timestamp}"),
                group_by="destination",
                group_key=dst,
                window_start=items[0].timestamp,
                window_end=items[-1].timestamp,
                event_ids=[i.event_id for i in items],
                event_count=len(items),
                summary=f"{len(items)} synthetic events targeted {dst}.",
                is_synthetic=True,
            )
        )

    return groups


def classify_events(
    events: list[NormalizedTrafficEvent],
    correlations: list[CorrelationGroup],
) -> tuple[list[TrafficClassification], list[EvidenceRecord]]:
    """Run deterministic classification rules and build provenance evidence records."""
    if not events:
        return [], []
    by_id = {e.event_id: e for e in events}
    classifications: list[TrafficClassification] = []
    evidence: list[EvidenceRecord] = []

    dominant_proto = Counter(e.protocol_label for e in events).most_common(1)[0][0]
    assigned_event_ids: set[str] = set()

    for grp in correlations:
        grp_events = [by_id[eid] for eid in grp.event_ids if eid in by_id]
        if not grp_events:
            continue
        latest_ts = max(e.timestamp for e in grp_events)
        provs = sorted({e.provenance for e in grp_events})

        if grp.group_by == "source_destination_window" and grp.event_count >= 4:
            cid = _stable_id("cls", f"repeat|{grp.correlation_id}")
            classifications.append(
                TrafficClassification(
                    classification_id=cid,
                    label="repeated_connection_pattern",
                    rule_score=round(min(0.95, 0.55 + grp.event_count * 0.05), 2),
                    explanation=(
                        f"Deterministic rule observed {grp.event_count} repeated synthetic observations "
                        f"for '{grp.group_key}' inside a single time window. "
                        "This is a synthetic pattern match, not a confirmed attack."
                    ),
                    supporting_event_ids=grp.event_ids,
                    correlation_id=grp.correlation_id,
                    rule_version=RULE_VERSION,
                    timestamp=latest_ts,
                    is_synthetic=True,
                )
            )
            evidence.append(
                EvidenceRecord(
                    evidence_id=_stable_id("evi", cid),
                    classification_id=cid,
                    correlation_id=grp.correlation_id,
                    supporting_event_ids=grp.event_ids,
                    provenance_sources=provs,
                    note="Linked from repeated connection rule over synthetic fixture events.",
                    is_synthetic=True,
                )
            )
            assigned_event_ids.update(grp.event_ids)

        elif grp.group_by == "source" and grp.event_count >= 6:
            cid = _stable_id("cls", f"freq|{grp.correlation_id}")
            classifications.append(
                TrafficClassification(
                    classification_id=cid,
                    label="unusual_frequency",
                    rule_score=round(min(0.95, 0.5 + grp.event_count * 0.04), 2),
                    explanation=(
                        f"Deterministic rule observed {grp.event_count} synthetic events from source "
                        f"'{grp.group_key}', exceeding the synthetic baseline threshold of 6 events."
                    ),
                    supporting_event_ids=grp.event_ids,
                    correlation_id=grp.correlation_id,
                    rule_version=RULE_VERSION,
                    timestamp=latest_ts,
                    is_synthetic=True,
                )
            )
            evidence.append(
                EvidenceRecord(
                    evidence_id=_stable_id("evi", cid),
                    classification_id=cid,
                    correlation_id=grp.correlation_id,
                    supporting_event_ids=grp.event_ids,
                    provenance_sources=provs,
                    note="Linked from unusual frequency rule over synthetic fixture events.",
                    is_synthetic=True,
                )
            )
            assigned_event_ids.update(grp.event_ids)

    # Unexpected protocol distribution check
    unusual_proto_events = [e for e in events if e.protocol_label != dominant_proto]
    if unusual_proto_events and len(unusual_proto_events) <= max(2, len(events) // 3):
        eids = [e.event_id for e in unusual_proto_events]
        protos = sorted({e.protocol_label for e in unusual_proto_events})
        cid = _stable_id("cls", f"proto|{'|'.join(sorted(eids))}")
        classifications.append(
            TrafficClassification(
                classification_id=cid,
                label="unexpected_protocol_distribution",
                rule_score=0.68,
                explanation=(
                    f"Synthetic events used protocol label(s) {', '.join(protos)} instead of the "
                    f"dominant synthetic baseline protocol '{dominant_proto}'."
                ),
                supporting_event_ids=eids,
                correlation_id=None,
                rule_version=RULE_VERSION,
                timestamp=max(e.timestamp for e in unusual_proto_events),
                is_synthetic=True,
            )
        )
        evidence.append(
            EvidenceRecord(
                evidence_id=_stable_id("evi", cid),
                classification_id=cid,
                correlation_id=None,
                supporting_event_ids=eids,
                provenance_sources=sorted({e.provenance for e in unusual_proto_events}),
                note="Linked from protocol distribution rule over synthetic fixture events.",
                is_synthetic=True,
            )
        )
        assigned_event_ids.update(eids)

    # Explicit synthetic anomaly scenario marker
    flagged_events = [e for e in events if e.metadata.get("synthetic_flag") == "anomaly_scenario"]
    if flagged_events:
        eids = [e.event_id for e in flagged_events]
        cid = _stable_id("cls", f"anom|{'|'.join(sorted(eids))}")
        classifications.append(
            TrafficClassification(
                classification_id=cid,
                label="synthetic_anomaly_scenario",
                rule_score=0.82,
                explanation=(
                    "Fixture explicitly marked as a synthetic anomaly scenario for dashboard "
                    "and agent-explanation testing. Not real network traffic."
                ),
                supporting_event_ids=eids,
                correlation_id=None,
                rule_version=RULE_VERSION,
                timestamp=max(e.timestamp for e in flagged_events),
                is_synthetic=True,
            )
        )
        evidence.append(
            EvidenceRecord(
                evidence_id=_stable_id("evi", cid),
                classification_id=cid,
                correlation_id=None,
                supporting_event_ids=eids,
                provenance_sources=sorted({e.provenance for e in flagged_events}),
                note="Linked from synthetic anomaly fixture metadata.",
                is_synthetic=True,
            )
        )
        assigned_event_ids.update(eids)

    # Remaining events classified as normal synthetic baseline
    normal_events = [e for e in events if e.event_id not in assigned_event_ids]
    if normal_events:
        eids = [e.event_id for e in normal_events]
        cid = _stable_id("cls", f"normal|{'|'.join(sorted(eids))}")
        classifications.append(
            TrafficClassification(
                classification_id=cid,
                label="normal",
                rule_score=0.2,
                explanation=(
                    f"{len(normal_events)} synthetic event(s) matched the expected baseline "
                    "frequency and protocol distribution."
                ),
                supporting_event_ids=eids,
                correlation_id=None,
                rule_version=RULE_VERSION,
                timestamp=max(e.timestamp for e in normal_events),
                is_synthetic=True,
            )
        )
        evidence.append(
            EvidenceRecord(
                evidence_id=_stable_id("evi", cid),
                classification_id=cid,
                correlation_id=None,
                supporting_event_ids=eids,
                provenance_sources=sorted({e.provenance for e in normal_events}),
                note="Baseline synthetic events with no rule threshold exceeded.",
                is_synthetic=True,
            )
        )

    return classifications, evidence

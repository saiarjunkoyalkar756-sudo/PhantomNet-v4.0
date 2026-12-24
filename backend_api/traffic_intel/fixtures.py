"""Deterministic synthetic traffic fixture generator (offline only).

Contains zero real IPs, external hosts, or offensive attack procedures.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from backend_api.traffic_intel.models import SyntheticTrafficEventInput

_DEFAULT_BASE = datetime(2026, 12, 24, 6, 0, 0, tzinfo=timezone.utc)


def generate_synthetic_dataset(
    scenario: str = "all",
    *,
    base_time: datetime | None = None,
) -> list[SyntheticTrafficEventInput]:
    """Generate deterministic synthetic traffic observations for the selected scenario."""
    base = (base_time or _DEFAULT_BASE).astimezone(timezone.utc)

    def ts(offset_seconds: int) -> str:
        return (base + timedelta(seconds=offset_seconds)).isoformat().replace("+00:00", "Z")

    normal: list[SyntheticTrafficEventInput] = [
        SyntheticTrafficEventInput(
            event_id=f"syn-norm-{i}",
            timestamp=ts(i * 45),
            source_id=f"svc-web-0{(i % 2) + 1}",
            destination_id="svc-api-01",
            protocol_label="HTTPS",
            event_category="app_request",
            direction="internal",
            metadata={"status_label": "ok", "latency_ms": 42 + i * 7},
            is_synthetic=True,
            provenance="fixture:normal_app_activity",
            scenario="normal_app_activity",
        )
        for i in range(1, 5)
    ]

    repeated: list[SyntheticTrafficEventInput] = [
        SyntheticTrafficEventInput(
            event_id=f"syn-rep-{i}",
            timestamp=ts(300 + i * 15),
            source_id="client-sim-a",
            destination_id="svc-auth-sim",
            protocol_label="HTTPS",
            event_category="connection",
            direction="inbound",
            metadata={"note": "Repeated synthetic connection sequence"},
            is_synthetic=True,
            provenance="fixture:repeated_connection_pattern",
            scenario="repeated_connection_pattern",
        )
        for i in range(1, 6)
    ]

    frequency: list[SyntheticTrafficEventInput] = [
        SyntheticTrafficEventInput(
            event_id=f"syn-freq-{i}",
            timestamp=ts(600 + i * 10),
            source_id="worker-sim-burst",
            destination_id="svc-queue-sim",
            protocol_label="HTTPS",
            event_category="batch_transfer",
            direction="internal",
            metadata={"batch_index": i},
            is_synthetic=True,
            provenance="fixture:unusual_frequency",
            scenario="unusual_frequency",
        )
        for i in range(1, 8)
    ]

    unexpected_proto: list[SyntheticTrafficEventInput] = [
        SyntheticTrafficEventInput(
            event_id="syn-proto-1",
            timestamp=ts(900),
            source_id="svc-report-sim",
            destination_id="svc-archive-sim",
            protocol_label="GRPC-SIM",
            event_category="protocol_observation",
            direction="internal",
            metadata={"note": "Non-dominant synthetic protocol label"},
            is_synthetic=True,
            provenance="fixture:unexpected_protocol_distribution",
            scenario="unexpected_protocol_distribution",
        ),
        SyntheticTrafficEventInput(
            event_id="syn-proto-2",
            timestamp=ts(925),
            source_id="svc-report-sim",
            destination_id="svc-archive-sim",
            protocol_label="UDP-SIM",
            event_category="protocol_observation",
            direction="internal",
            metadata={"note": "Secondary non-dominant synthetic protocol label"},
            is_synthetic=True,
            provenance="fixture:unexpected_protocol_distribution",
            scenario="unexpected_protocol_distribution",
        ),
    ]

    mixed_anomaly: list[SyntheticTrafficEventInput] = [
        SyntheticTrafficEventInput(
            event_id="syn-mix-1",
            timestamp=ts(1200),
            source_id="client-sim-b",
            destination_id="svc-api-01",
            protocol_label="HTTPS",
            event_category="service_health",
            direction="inbound",
            metadata={"synthetic_flag": "anomaly_scenario", "note": "Synthetic scenario for agent explanation"},
            is_synthetic=True,
            provenance="fixture:mixed_activity",
            scenario="mixed_activity",
        ),
        SyntheticTrafficEventInput(
            event_id="syn-mix-2",
            timestamp=ts(1230),
            source_id="svc-api-01",
            destination_id="svc-cache-sim",
            protocol_label="HTTPS",
            event_category="app_request",
            direction="internal",
            metadata={"status_label": "ok"},
            is_synthetic=True,
            provenance="fixture:mixed_activity",
            scenario="mixed_activity",
        ),
    ]

    mapping = {
        "normal_app_activity": normal,
        "repeated_connection_pattern": repeated,
        "unusual_frequency": frequency,
        "unexpected_protocol_distribution": unexpected_proto,
        "mixed_activity": mixed_anomaly,
    }
    if scenario == "all":
        return normal + repeated + frequency + unexpected_proto + mixed_anomaly
    if scenario not in mapping:
        raise ValueError(f"Unknown synthetic scenario: {scenario}")
    return mapping[scenario]

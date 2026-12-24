"""Strict Pydantic schemas for synthetic Traffic Intelligence records.

All records enforce `is_synthetic = True`. Live network traffic is not accepted
or supported by this module.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

RULE_VERSION = "traffic-rules-v1.0"
TRAFFIC_GRAPH_SCOPE = "traffic_synthetic"

EventDirection = Literal["inbound", "outbound", "internal"]
EventCategory = Literal[
    "app_request",
    "connection",
    "protocol_observation",
    "service_health",
    "batch_transfer",
]
ClassificationLabel = Literal[
    "normal",
    "unusual_frequency",
    "repeated_connection_pattern",
    "unexpected_protocol_distribution",
    "synthetic_anomaly_scenario",
]


class SyntheticTrafficEventInput(BaseModel):
    """Input schema for a single synthetic traffic observation."""

    model_config = ConfigDict(extra="forbid")

    event_id: str | None = Field(default=None, min_length=1, max_length=128)
    timestamp: str | datetime
    source_id: str = Field(min_length=1, max_length=128)
    destination_id: str = Field(min_length=1, max_length=128)
    protocol_label: str = Field(min_length=1, max_length=32)
    event_category: EventCategory = "app_request"
    direction: EventDirection = "internal"
    metadata: dict[str, Any] = Field(default_factory=dict)
    is_synthetic: Literal[True] = True
    provenance: str = Field(default="synthetic_fixture", min_length=1, max_length=128)
    scenario: str = Field(default="manual_synthetic", min_length=1, max_length=64)

    @field_validator("source_id", "destination_id", "protocol_label", "provenance", "scenario")
    @classmethod
    def _strip_non_empty(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be empty or whitespace.")
        return cleaned


class SyntheticIngestRequest(BaseModel):
    """Batch ingestion request for synthetic traffic events."""

    model_config = ConfigDict(extra="forbid")

    events: list[SyntheticTrafficEventInput] = Field(min_length=1, max_length=200)


class SeedScenarioRequest(BaseModel):
    """Request to load a deterministic synthetic scenario fixture."""

    model_config = ConfigDict(extra="forbid")

    scenario: Literal[
        "all",
        "normal_app_activity",
        "repeated_connection_pattern",
        "unusual_frequency",
        "unexpected_protocol_distribution",
        "mixed_activity",
    ] = "all"


class NormalizedTrafficEvent(BaseModel):
    """Canonical normalized synthetic traffic event."""

    model_config = ConfigDict(extra="forbid")

    event_id: str
    tenant_id: UUID
    timestamp: str  # UTC ISO-8601
    source_id: str
    destination_id: str
    protocol_label: str
    event_category: EventCategory
    direction: EventDirection
    metadata: dict[str, Any] = Field(default_factory=dict)
    is_synthetic: Literal[True] = True
    provenance: str
    scenario: str


class CorrelationGroup(BaseModel):
    """Deterministic correlation group over normalized synthetic events."""

    model_config = ConfigDict(extra="forbid")

    correlation_id: str
    group_by: Literal["source", "destination", "source_destination_window"]
    group_key: str
    window_start: str
    window_end: str
    event_ids: list[str]
    event_count: int
    summary: str
    is_synthetic: Literal[True] = True


class TrafficClassification(BaseModel):
    """Deterministic rule-based classification with explanation and evidence IDs."""

    model_config = ConfigDict(extra="forbid")

    classification_id: str
    label: ClassificationLabel
    rule_score: float = Field(ge=0.0, le=1.0)
    explanation: str
    supporting_event_ids: list[str]
    correlation_id: str | None = None
    rule_version: str = RULE_VERSION
    timestamp: str
    is_synthetic: Literal[True] = True


class EvidenceRecord(BaseModel):
    """Provenance record linking classifications and correlations to raw synthetic events."""

    model_config = ConfigDict(extra="forbid")

    evidence_id: str
    classification_id: str | None = None
    correlation_id: str | None = None
    supporting_event_ids: list[str]
    provenance_sources: list[str]
    note: str
    is_synthetic: Literal[True] = True


class TrafficAnalysisTaskRequest(BaseModel):
    """Request to create an agent analysis task for a synthetic classification or correlation."""

    model_config = ConfigDict(extra="forbid")

    classification_id: str | None = Field(default=None, max_length=128)
    correlation_id: str | None = Field(default=None, max_length=128)
    title: str | None = Field(default=None, max_length=256)
    agent_id: UUID | None = None

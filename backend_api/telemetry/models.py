"""Normalized schemas and provider contracts for Telemetry Foundation (Phase H).

Separates `synthetic` fixture data from `authorized_provider` telemetry.
No real network monitoring is performed unless an authorized provider is
explicitly configured and verified.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

TELEMETRY_SCHEMA_VERSION = "telemetry-v1.0"
TELEMETRY_GRAPH_SCOPE = "telemetry_events"

DataOrigin = Literal["synthetic", "authorized_provider"]
ProviderStatus = Literal["ready", "not_configured", "error"]


class TelemetryProviderDescriptor(BaseModel):
    """Secret-free descriptor for a registered telemetry provider."""

    model_config = ConfigDict(extra="forbid")

    provider_id: str
    name: str
    provider_type: str
    data_origin: DataOrigin
    status: ProviderStatus
    configured: bool
    schema_version: str = TELEMETRY_SCHEMA_VERSION
    description: str


class TelemetryEventInput(BaseModel):
    """Incoming telemetry event validated before normalization."""

    model_config = ConfigDict(extra="forbid")

    event_id: str | None = Field(default=None, min_length=1, max_length=128)
    provider_id: str = Field(default="fixture-synthetic-provider", min_length=1, max_length=64)
    timestamp: str | datetime
    source_id: str = Field(min_length=1, max_length=128)
    destination_id: str = Field(min_length=1, max_length=128)
    protocol_label: str = Field(min_length=1, max_length=32)
    event_category: str = Field(default="app_request", min_length=1, max_length=64)
    direction: Literal["inbound", "outbound", "internal"] = "internal"
    data_origin: DataOrigin = "synthetic"
    provenance: str = Field(default="synthetic_fixture", min_length=1, max_length=128)
    metadata: dict[str, Any] = Field(default_factory=dict)


class TelemetryIngestRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    events: list[dict[str, Any]] = Field(min_length=1, max_length=200)


class NormalizedTelemetryEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: str
    tenant_id: UUID
    provider_id: str
    event_timestamp: str
    ingested_at: str
    schema_version: str = TELEMETRY_SCHEMA_VERSION
    source_id: str
    destination_id: str
    protocol_label: str
    event_category: str
    direction: Literal["inbound", "outbound", "internal"]
    data_origin: DataOrigin
    provenance: str
    dedup_key: str
    metadata: dict[str, Any] = Field(default_factory=dict)

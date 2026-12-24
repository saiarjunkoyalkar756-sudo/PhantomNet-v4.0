"""Provider registration interface and built-in status descriptors (Phase H)."""

from __future__ import annotations

from backend_api.telemetry.models import TelemetryProviderDescriptor

_PROVIDERS: dict[str, TelemetryProviderDescriptor] = {
    "fixture-synthetic-provider": TelemetryProviderDescriptor(
        provider_id="fixture-synthetic-provider",
        name="Synthetic Fixture Provider",
        provider_type="offline_fixture",
        data_origin="synthetic",
        status="ready",
        configured=True,
        description="Built-in offline generator for synthetic telemetry testing. Not live traffic.",
    ),
    "webhook-authorized": TelemetryProviderDescriptor(
        provider_id="webhook-authorized",
        name="Authorized Webhook Telemetry",
        provider_type="webhook",
        data_origin="authorized_provider",
        status="not_configured",
        configured=False,
        description="Contract for signed, tenant-authorized webhook event ingestion (not configured).",
    ),
    "syslog-authorized": TelemetryProviderDescriptor(
        provider_id="syslog-authorized",
        name="Authorized Syslog Collector",
        provider_type="syslog",
        data_origin="authorized_provider",
        status="not_configured",
        configured=False,
        description="Contract for future authorized syslog forwarding integration (not configured).",
    ),
    "otlp-authorized": TelemetryProviderDescriptor(
        provider_id="otlp-authorized",
        name="Authorized OpenTelemetry (OTLP)",
        provider_type="otlp",
        data_origin="authorized_provider",
        status="not_configured",
        configured=False,
        description="Contract for future authorized OTLP log/event ingestion (not configured).",
    ),
}


def list_telemetry_providers() -> list[TelemetryProviderDescriptor]:
    return list(_PROVIDERS.values())


def get_telemetry_provider(provider_id: str) -> TelemetryProviderDescriptor | None:
    return _PROVIDERS.get(provider_id)

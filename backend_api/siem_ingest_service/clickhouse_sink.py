"""Optional external ClickHouse analytical event sink (offloaded from primary VPS)."""
from __future__ import annotations

import json
import os
import urllib.parse
import urllib.request
from typing import Iterable

from backend_api.siem_ingest_service.rule_engine import NormalizedSiemEvent

CLICKHOUSE_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS phantomnet_siem_events (
    tenant_id String,
    source_format LowCardinality(String),
    event_type LowCardinality(String),
    severity LowCardinality(String),
    timestamp DateTime64(3, 'UTC'),
    src_ip Nullable(String),
    actor Nullable(String),
    action Nullable(String),
    message String,
    attributes_json String
) ENGINE = MergeTree()
PARTITION BY toYYYYMM(timestamp)
ORDER BY (tenant_id, event_type, timestamp)
TTL toDateTime(timestamp) + INTERVAL 90 DAY;
""".strip()


class ClickHouseEventSink:
    """HTTP JSONEachRow writer for an external ClickHouse cluster."""

    def __init__(
        self,
        base_url: str | None = None,
        database: str | None = None,
        table: str = "phantomnet_siem_events",
        username: str | None = None,
        password: str | None = None,
        timeout: float = 3.0,
    ) -> None:
        self.base_url = (base_url or os.environ.get("PHANTOMNET_CLICKHOUSE_URL", "")).strip().rstrip("/")
        self.database = database or os.environ.get("PHANTOMNET_CLICKHOUSE_DB", "default")
        self.table = table
        self.username = username or os.environ.get("PHANTOMNET_CLICKHOUSE_USER", "default")
        self.password = password or os.environ.get("PHANTOMNET_CLICKHOUSE_PASSWORD", "")
        self.timeout = timeout

    @property
    def enabled(self) -> bool:
        return bool(self.base_url)

    def format_json_each_row(self, events: Iterable[NormalizedSiemEvent]) -> bytes:
        lines: list[str] = []
        for ev in events:
            row = {
                "tenant_id": ev.tenant_id,
                "source_format": ev.source_format,
                "event_type": ev.event_type,
                "severity": ev.severity,
                "timestamp": ev.timestamp.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3],
                "src_ip": ev.src_ip,
                "actor": ev.actor,
                "action": ev.action,
                "message": ev.message,
                "attributes_json": json.dumps(ev.attributes, default=str),
            }
            lines.append(json.dumps(row))
        return ("\n".join(lines) + "\n").encode("utf-8") if lines else b""

    def write_events(self, events: Iterable[NormalizedSiemEvent]) -> int:
        if not self.enabled:
            return 0
        event_list = list(events)
        payload = self.format_json_each_row(event_list)
        if not payload:
            return 0
        query = urllib.parse.urlencode(
            {
                "database": self.database,
                "query": f"INSERT INTO {self.table} FORMAT JSONEachRow",
            }
        )
        headers = {"Content-Type": "application/x-ndjson"}
        if self.username:
            headers["X-ClickHouse-User"] = self.username
        if self.password:
            headers["X-ClickHouse-Key"] = self.password
        req = urllib.request.Request(
            f"{self.base_url}/?{query}",
            data=payload,
            headers=headers,
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            if 200 <= resp.status < 300:
                return len(event_list)
        return 0

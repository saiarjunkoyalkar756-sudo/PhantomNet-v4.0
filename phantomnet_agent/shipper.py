"""Lightweight standard-library host telemetry & SIEM log shipper for PhantomNet-v4.0."""
from __future__ import annotations

import json
import os
import platform
import socket
import time
import urllib.request
from pathlib import Path


def collect_listening_ports(max_ports: int = 20) -> list[int]:
    """Read listening TCP ports from /proc/net/tcp without external dependencies."""
    proc_tcp = Path("/proc/net/tcp")
    if not proc_tcp.exists():
        return []
    ports: set[int] = set()
    try:
        for line in proc_tcp.read_text(encoding="utf-8", errors="replace").splitlines()[1:]:
            parts = line.split()
            if len(parts) >= 4 and parts[3] == "0A":  # TCP_LISTEN
                hex_port = parts[1].split(":")[1]
                ports.add(int(hex_port, 16))
    except (OSError, ValueError, IndexError):
        return []
    return sorted(ports)[:max_ports]


def collect_host_metadata() -> dict[str, object]:
    hostname = socket.gethostname()
    try:
        ip_addr = socket.gethostbyname(hostname)
    except OSError:
        ip_addr = "127.0.0.1"
    return {
        "agent_id": f"agent-{hostname}",
        "hostname": hostname,
        "os_family": platform.system().lower() or "linux",
        "agent_version": "4.0.0",
        "ip_address": ip_addr,
        "status": "online",
        "listening_ports": collect_listening_ports(),
    }


def read_recent_log_lines(log_path: str, max_lines: int = 20) -> list[str]:
    path = Path(log_path)
    if not path.exists() or not path.is_file():
        return []
    try:
        lines = [line for line in path.read_text(encoding="utf-8", errors="replace").splitlines() if line.strip()]
        return lines[-max_lines:]
    except OSError:
        return []


def post_json(url: str, payload: dict[str, object], headers: dict[str, str]) -> tuple[int, str]:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json", **headers},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        return resp.status, resp.read().decode("utf-8", errors="replace")


def run_shipper_cycle(
    *,
    gateway_url: str,
    tenant_id: str,
    ingest_key: str,
    log_path: str = "/var/log/auth.log",
) -> dict[str, object]:
    meta = collect_host_metadata()
    lines = read_recent_log_lines(log_path)
    heartbeat_event = json.dumps({"event_type": "agent_heartbeat", "severity": "info", **meta})
    records = [heartbeat_event] + lines
    status, body = post_json(
        f"{gateway_url.rstrip('/')}/api/enterprise/siem/ship",
        {"records": records, "persist": True},
        {"X-Tenant-ID": tenant_id, "X-PhantomNet-Ingest-Key": ingest_key},
    )
    return {"status": status, "shipped_count": len(records), "response": body}


def main() -> None:
    gateway_url = os.environ.get("PHANTOMNET_GATEWAY_URL", "http://127.0.0.1:8011")
    tenant_id = os.environ.get("PHANTOMNET_TENANT_ID", "default")
    ingest_key = os.environ["PHANTOMNET_INGEST_KEY"]
    log_path = os.environ.get("PHANTOMNET_LOG_PATH", "/var/log/auth.log")
    interval = int(os.environ.get("PHANTOMNET_SHIP_INTERVAL", "60"))
    once = os.environ.get("PHANTOMNET_RUN_ONCE", "false").lower() == "true"

    while True:
        try:
            res = run_shipper_cycle(
                gateway_url=gateway_url,
                tenant_id=tenant_id,
                ingest_key=ingest_key,
                log_path=log_path,
            )
            print(json.dumps(res), flush=True)
        except Exception as exc:
            print(json.dumps({"error": str(exc)}), flush=True)
        if once:
            break
        time.sleep(interval)


if __name__ == "__main__":
    main()

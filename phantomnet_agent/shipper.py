"""Lightweight standard-library host telemetry & SIEM log shipper for PhantomNet-v4.0."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import platform
import socket
import time
import urllib.request
import uuid
from pathlib import Path


DEFAULT_FIM_PATHS: tuple[str, ...] = (
    "/etc/passwd",
    "/etc/shadow",
    "/etc/sudoers",
    "/etc/ssh/sshd_config",
    "/etc/crontab",
)
_CRITICAL_FIM_FILES = frozenset({"/etc/shadow", "/etc/sudoers", "/etc/ssh/sshd_config"})
_SUSPICIOUS_CMDLINE_PATTERNS = (
    "curl ",
    "wget ",
    "nc -e",
    "ncat ",
    "/dev/tcp/",
    "base64 -d",
    "python -c",
    "python3 -c",
    "bash -i",
)


def _sha256_file(path: Path) -> str | None:
    try:
        if not path.is_file():
            return None
        h = hashlib.sha256()
        with path.open("rb") as fh:
            for chunk in iter(lambda: fh.read(65536), b""):
                h.update(chunk)
        return h.hexdigest()
    except OSError:
        return None


def collect_fim_events(
    *,
    watch_paths: list[str] | tuple[str, ...] = DEFAULT_FIM_PATHS,
    state_path: str | None = None,
) -> list[dict[str, object]]:
    """Compute SHA-256 hashes for critical files and emit fim_change events against baseline."""
    current: dict[str, str] = {}
    for raw_p in watch_paths:
        p = Path(raw_p)
        if p.is_dir():
            try:
                for child in sorted(p.iterdir()):
                    digest = _sha256_file(child)
                    if digest is not None:
                        current[str(child)] = digest
            except OSError:
                continue
        else:
            digest = _sha256_file(p)
            if digest is not None:
                current[str(p)] = digest

    if not state_path:
        return []

    sf = Path(state_path)
    previous: dict[str, str] | None = None
    if sf.exists():
        try:
            loaded = json.loads(sf.read_text(encoding="utf-8", errors="replace"))
            if isinstance(loaded, dict):
                previous = {str(k): str(v) for k, v in loaded.items()}
        except (OSError, json.JSONDecodeError):
            previous = None

    events: list[dict[str, object]] = []
    if previous is not None:
        all_paths = sorted(set(previous.keys()) | set(current.keys()))
        for fpath in all_paths:
            old_h = previous.get(fpath)
            new_h = current.get(fpath)
            if old_h == new_h:
                continue
            if old_h is None:
                change_type = "created"
            elif new_h is None:
                change_type = "deleted"
            else:
                change_type = "modified"
            sev = "critical" if fpath in _CRITICAL_FIM_FILES else "high"
            events.append(
                {
                    "event_type": "fim_change",
                    "severity": sev,
                    "path": fpath,
                    "change_type": change_type,
                    "sha256_before": old_h,
                    "sha256_after": new_h,
                    "message": f"FIM {change_type} detected on {fpath}",
                }
            )

    try:
        sf.parent.mkdir(parents=True, exist_ok=True)
        sf.write_text(json.dumps(current, sort_keys=True), encoding="utf-8")
    except OSError:
        pass
    return events


def collect_process_telemetry(
    *,
    max_processes: int = 50,
    proc_root: str = "/proc",
) -> list[dict[str, object]]:
    """Collect process creation, parent-child PIDs, executable paths, and cmdlines from /proc."""
    root = Path(proc_root)
    if not root.exists():
        return []
    processes: list[dict[str, object]] = []
    suspicious: list[dict[str, object]] = []
    try:
        pid_dirs = sorted((d for d in root.iterdir() if d.is_dir() and d.name.isdigit()), key=lambda d: int(d.name))
    except OSError:
        return []

    for pdir in pid_dirs:
        if len(processes) >= max_processes:
            break
        try:
            stat_raw = (pdir / "stat").read_text(encoding="utf-8", errors="replace").strip()
            rparen = stat_raw.rfind(")")
            if rparen == -1:
                continue
            comm = stat_raw[stat_raw.find("(") + 1 : rparen]
            rest = stat_raw[rparen + 2 :].split()
            ppid = int(rest[1]) if len(rest) > 1 else 0
            cmdline_raw = (pdir / "cmdline").read_bytes().replace(b"\x00", b" ").decode("utf-8", errors="replace").strip()
            try:
                exe_path = os.readlink(str(pdir / "exe"))
            except OSError:
                exe_path = ""
            entry = {
                "pid": int(pdir.name),
                "ppid": ppid,
                "comm": comm,
                "exe": exe_path,
                "cmdline": cmdline_raw[:256],
            }
            processes.append(entry)
            low_cmd = cmdline_raw.lower()
            if any(pat in low_cmd for pat in _SUSPICIOUS_CMDLINE_PATTERNS):
                suspicious.append(entry)
        except (OSError, ValueError, IndexError):
            continue

    events: list[dict[str, object]] = []
    for s in suspicious:
        events.append(
            {
                "event_type": "process_telemetry",
                "severity": "high",
                "pid": s["pid"],
                "ppid": s["ppid"],
                "exe": s["exe"],
                "cmdline": s["cmdline"],
                "message": f"Suspicious process cmdline pid={s['pid']} ppid={s['ppid']}: {s['cmdline']}",
            }
        )
    if processes and not suspicious:
        events.append(
            {
                "event_type": "process_telemetry",
                "severity": "info",
                "process_count": len(processes),
                "sample_processes": processes[:10],
                "message": f"Collected {len(processes)} active processes",
            }
        )
    return events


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


def _hex_ipv4(hex_ip: str) -> str:
    try:
        raw = bytes.fromhex(hex_ip)
        if len(raw) == 4:
            return ".".join(str(b) for b in reversed(raw))
    except ValueError:
        pass
    return "0.0.0.0"


def collect_network_traffic(listening_ports: list[int] | None = None) -> dict[str, object]:
    """Collect inbound/outbound ESTABLISHED TCP counts and RX/TX bytes from /proc/net."""
    listen_set = set(listening_ports or [])
    inbound = 0
    outbound = 0
    remote_ips: list[str] = []
    proc_tcp = Path("/proc/net/tcp")
    if proc_tcp.exists():
        try:
            for line in proc_tcp.read_text(encoding="utf-8", errors="replace").splitlines()[1:]:
                parts = line.split()
                if len(parts) < 4 or parts[3] != "01":  # 01 = TCP_ESTABLISHED
                    continue
                local_port = int(parts[1].split(":")[1], 16)
                rem_ip_hex = parts[2].split(":")[0]
                rem_ip = _hex_ipv4(rem_ip_hex)
                if rem_ip not in {"0.0.0.0", "127.0.0.1"} and len(remote_ips) < 10 and rem_ip not in remote_ips:
                    remote_ips.append(rem_ip)
                if local_port in listen_set:
                    inbound += 1
                else:
                    outbound += 1
        except (OSError, ValueError, IndexError):
            pass

    rx_bytes = 0
    tx_bytes = 0
    proc_dev = Path("/proc/net/dev")
    if proc_dev.exists():
        try:
            for line in proc_dev.read_text(encoding="utf-8", errors="replace").splitlines()[2:]:
                if ":" not in line:
                    continue
                iface, rest = line.split(":", 1)
                if iface.strip() == "lo":
                    continue
                cols = rest.split()
                if len(cols) >= 9:
                    rx_bytes += int(cols[0])
                    tx_bytes += int(cols[8])
        except (OSError, ValueError, IndexError):
            pass

    return {
        "inbound_connections": inbound,
        "outbound_connections": outbound,
        "rx_bytes": rx_bytes,
        "tx_bytes": tx_bytes,
        "top_remote_ips": remote_ips,
    }


def collect_host_metadata() -> dict[str, object]:
    hostname = socket.gethostname()
    try:
        ip_addr = socket.gethostbyname(hostname)
    except OSError:
        ip_addr = "127.0.0.1"
    ports = collect_listening_ports()
    traffic = collect_network_traffic(ports)
    return {
        "agent_id": f"agent-{hostname}",
        "hostname": hostname,
        "os_family": platform.system().lower() or "linux",
        "agent_version": "4.0.0",
        "ip_address": ip_addr,
        "status": "online",
        "listening_ports": ports,
        **traffic,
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


def build_signed_headers(
    *,
    tenant_id: str,
    ingest_key: str,
    payload: dict[str, object],
    batch_id: str | None = None,
) -> tuple[dict[str, str], str]:
    """Build authenticated, HMAC-SHA256-signed, replay-protected shipper headers."""
    bid = batch_id or uuid.uuid4().hex
    ts = str(int(time.time()))
    nonce = uuid.uuid4().hex
    body_bytes = json.dumps(payload).encode("utf-8")
    key_digest = hashlib.sha256(ingest_key.encode("utf-8")).hexdigest()
    signing_msg = f"{ts}.{nonce}.".encode("utf-8") + body_bytes
    sig = hmac.new(key_digest.encode("utf-8"), signing_msg, hashlib.sha256).hexdigest()
    headers = {
        "X-Tenant-ID": tenant_id,
        "X-PhantomNet-Ingest-Key": ingest_key,
        "X-PhantomNet-Timestamp": ts,
        "X-PhantomNet-Nonce": nonce,
        "X-PhantomNet-Signature": sig,
        "X-PhantomNet-Batch-ID": bid,
    }
    return headers, bid


def _append_dlq(dlq_path: str, batch_id: str, payload: dict[str, object]) -> None:
    p = Path(dlq_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"batch_id": batch_id, "payload": payload}) + "\n")


def _drain_dlq(
    *,
    url: str,
    tenant_id: str,
    ingest_key: str,
    dlq_path: str,
    max_items: int = 10,
) -> int:
    p = Path(dlq_path)
    if not p.exists():
        return 0
    lines = [ln for ln in p.read_text(encoding="utf-8", errors="replace").splitlines() if ln.strip()]
    if not lines:
        return 0
    replayed = 0
    remaining: list[str] = []
    for idx, ln in enumerate(lines):
        if replayed >= max_items:
            remaining.extend(lines[idx:])
            break
        try:
            entry = json.loads(ln)
            bid = str(entry["batch_id"])
            payload = dict(entry["payload"])
            headers, _ = build_signed_headers(
                tenant_id=tenant_id,
                ingest_key=ingest_key,
                payload=payload,
                batch_id=bid,
            )
            post_json(url, payload, headers)
            replayed += 1
        except Exception:
            remaining.extend(lines[idx:])
            break
    if remaining:
        p.write_text("\n".join(remaining) + "\n", encoding="utf-8")
    else:
        p.unlink(missing_ok=True)
    return replayed


def run_shipper_cycle(
    *,
    gateway_url: str,
    tenant_id: str,
    ingest_key: str,
    log_path: str = "/var/log/auth.log",
    eve_log_path: str | None = "/var/log/suricata/eve.json",
    dlq_path: str | None = None,
    fim_paths: list[str] | tuple[str, ...] = DEFAULT_FIM_PATHS,
    fim_state_path: str | None = None,
    proc_root: str | None = None,
    enable_windows: bool = False,
    max_retries: int = 3,
    retry_delay: float = 0.5,
) -> dict[str, object]:
    url = f"{gateway_url.rstrip('/')}/api/enterprise/siem/ship"
    dlq_replayed = 0
    if dlq_path:
        dlq_replayed = _drain_dlq(url=url, tenant_id=tenant_id, ingest_key=ingest_key, dlq_path=dlq_path)

    meta = collect_host_metadata()
    lines = read_recent_log_lines(log_path)
    eve_lines = read_recent_log_lines(eve_log_path) if eve_log_path else []
    fim_events = [json.dumps(ev) for ev in collect_fim_events(watch_paths=fim_paths, state_path=fim_state_path)] if fim_state_path else []
    proc_events = [json.dumps(ev) for ev in collect_process_telemetry(proc_root=proc_root)] if proc_root else []
    win_events: list[str] = []
    if enable_windows:
        from phantomnet_agent.windows_collector import collect_windows_processes, collect_windows_security_events

        win_events = [
            json.dumps(ev)
            for ev in (collect_windows_security_events() + collect_windows_processes())
        ]
    heartbeat_event = json.dumps({"event_type": "agent_heartbeat", "severity": "info", **meta})
    records = [heartbeat_event] + lines + eve_lines + fim_events + proc_events + win_events
    payload: dict[str, object] = {"records": records, "persist": True}
    batch_id = uuid.uuid4().hex

    last_exc: Exception | None = None
    for attempt in range(max(1, max_retries)):
        headers, _ = build_signed_headers(
            tenant_id=tenant_id,
            ingest_key=ingest_key,
            payload=payload,
            batch_id=batch_id,
        )
        try:
            status, body = post_json(url, payload, headers)
            return {
                "status": status,
                "shipped_count": len(records),
                "batch_id": batch_id,
                "dlq_replayed": dlq_replayed,
                "response": body,
            }
        except Exception as exc:
            last_exc = exc
            if attempt + 1 < max_retries and retry_delay > 0:
                time.sleep(retry_delay * (2**attempt))

    if dlq_path:
        _append_dlq(dlq_path, batch_id, payload)
        return {
            "status": 0,
            "shipped_count": 0,
            "batch_id": batch_id,
            "dlq_queued": True,
            "dlq_replayed": dlq_replayed,
            "error": str(last_exc),
        }
    assert last_exc is not None
    raise last_exc


def main() -> None:
    gateway_url = os.environ.get("PHANTOMNET_GATEWAY_URL", "http://127.0.0.1:8011")
    tenant_id = os.environ.get("PHANTOMNET_TENANT_ID", "default")
    ingest_key = os.environ["PHANTOMNET_INGEST_KEY"]
    log_path = os.environ.get("PHANTOMNET_LOG_PATH", "/var/log/auth.log")
    eve_log_path = os.environ.get("PHANTOMNET_EVE_LOG_PATH", "/var/log/suricata/eve.json")
    dlq_path = os.environ.get("PHANTOMNET_DLQ_PATH", "/var/spool/phantomnet/dlq.jsonl")
    fim_paths_raw = os.environ.get("PHANTOMNET_FIM_PATHS", "")
    fim_paths = tuple(p.strip() for p in fim_paths_raw.split(",") if p.strip()) or DEFAULT_FIM_PATHS
    fim_state_path = os.environ.get("PHANTOMNET_FIM_STATE_PATH", "/var/spool/phantomnet/fim_baseline.json")
    proc_root = os.environ.get("PHANTOMNET_PROC_ROOT", "/proc")
    enable_windows = os.environ.get(
        "PHANTOMNET_ENABLE_WINDOWS",
        "true" if platform.system() == "Windows" else "false",
    ).lower() == "true"
    interval = int(os.environ.get("PHANTOMNET_SHIP_INTERVAL", "60"))
    once = os.environ.get("PHANTOMNET_RUN_ONCE", "false").lower() == "true"

    while True:
        try:
            res = run_shipper_cycle(
                gateway_url=gateway_url,
                tenant_id=tenant_id,
                ingest_key=ingest_key,
                log_path=log_path,
                eve_log_path=eve_log_path,
                dlq_path=dlq_path,
                fim_paths=fim_paths,
                fim_state_path=fim_state_path,
                proc_root=proc_root,
                enable_windows=enable_windows,
            )
            print(json.dumps(res), flush=True)
        except Exception as exc:
            print(json.dumps({"error": str(exc)}), flush=True)
        if once:
            break
        time.sleep(interval)


if __name__ == "__main__":
    main()

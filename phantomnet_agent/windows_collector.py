"""Lightweight Windows endpoint telemetry & Event Log collector for PhantomNet-v4.0."""
from __future__ import annotations

import json
import platform
import subprocess
from typing import Callable

_SUSPICIOUS_WINDOWS_CMD_PATTERNS = (
    "powershell -enc",
    "powershell.exe -enc",
    "-encodedcommand",
    "certutil -urlcache",
    "mshta ",
    "rundll32 ",
    "regsvr32 ",
    "bitsadmin ",
    "invoke-expression",
    "iex(",
)

_HIGH_SEVERITY_EVENT_IDS = {
    4625: ("windows_failed_logon", "high", "Failed Windows logon (Event ID 4625)"),
    7045: ("windows_service_installed", "high", "New Windows service installed (Event ID 7045)"),
    4104: ("windows_powershell_scriptblock", "medium", "PowerShell script block execution (Event ID 4104)"),
    4688: ("windows_process_created", "info", "Windows process creation (Event ID 4688)"),
}


def _default_run_powershell(script: str, timeout: int = 10) -> str:
    proc = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )
    return proc.stdout or ""


def collect_windows_security_events(
    *,
    max_events: int = 20,
    runner: Callable[[str], str] | None = None,
    force_platform: bool = False,
) -> list[dict[str, object]]:
    """Collect key Windows Security/System Event Log records as normalized JSON events."""
    if not force_platform and platform.system() != "Windows":
        return []
    exec_fn = runner or _default_run_powershell
    ps_script = (
        f"Get-WinEvent -FilterHashtable @{{LogName='Security','System';ID=4625,7045,4688}} "
        f"-MaxEvents {int(max_events)} -ErrorAction SilentlyContinue | "
        f"Select-Object Id,TimeCreated,ProviderName,Message | ConvertTo-Json -Compress"
    )
    try:
        raw = exec_fn(ps_script).strip()
        if not raw:
            return []
        parsed = json.loads(raw)
        items = parsed if isinstance(parsed, list) else [parsed]
    except Exception:
        return []

    events: list[dict[str, object]] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        eid = int(item.get("Id", 0) or 0)
        ev_type, sev, default_msg = _HIGH_SEVERITY_EVENT_IDS.get(
            eid, ("windows_event", "info", f"Windows Event ID {eid}")
        )
        msg = str(item.get("Message") or default_msg)[:500]
        events.append(
            {
                "event_type": ev_type,
                "severity": sev,
                "os_family": "windows",
                "event_id": eid,
                "provider": str(item.get("ProviderName", "")),
                "message": msg,
            }
        )
    return events


def collect_windows_processes(
    *,
    max_processes: int = 50,
    runner: Callable[[str], str] | None = None,
    force_platform: bool = False,
) -> list[dict[str, object]]:
    """Collect Windows process parent-child and command-line metadata, flagging suspicious executions."""
    if not force_platform and platform.system() != "Windows":
        return []
    exec_fn = runner or _default_run_powershell
    ps_script = (
        f"Get-CimInstance Win32_Process | Select-Object -First {int(max_processes)} "
        f"ProcessId,ParentProcessId,Name,ExecutablePath,CommandLine | ConvertTo-Json -Compress"
    )
    try:
        raw = exec_fn(ps_script).strip()
        if not raw:
            return []
        parsed = json.loads(raw)
        items = parsed if isinstance(parsed, list) else [parsed]
    except Exception:
        return []

    events: list[dict[str, object]] = []
    for proc in items:
        if not isinstance(proc, dict):
            continue
        cmd = str(proc.get("CommandLine") or "")
        low_cmd = cmd.lower()
        if any(pat in low_cmd for pat in _SUSPICIOUS_WINDOWS_CMD_PATTERNS):
            events.append(
                {
                    "event_type": "process_telemetry",
                    "severity": "high",
                    "os_family": "windows",
                    "pid": int(proc.get("ProcessId", 0) or 0),
                    "ppid": int(proc.get("ParentProcessId", 0) or 0),
                    "exe": str(proc.get("ExecutablePath") or proc.get("Name") or ""),
                    "cmdline": cmd[:256],
                    "message": f"Suspicious Windows process cmdline pid={proc.get('ProcessId')}: {cmd[:200]}",
                }
            )
    return events

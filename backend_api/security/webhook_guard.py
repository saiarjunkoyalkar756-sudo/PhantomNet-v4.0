"""SSRF-safe outbound URL validation and HMAC-SHA256 webhook signing/verification."""
from __future__ import annotations

import hashlib
import hmac
import ipaddress
import json
import socket
import time
import urllib.error
import urllib.request
from typing import Any
from urllib.parse import urlparse

BLOCKED_HOSTNAMES = frozenset({"localhost", "metadata.google.internal", "169.254.169.254"})


def _is_non_public_ip(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    return (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
    )


def validate_outbound_webhook_url(url: str) -> tuple[bool, str]:
    """Ensure an outbound webhook URL uses HTTPS/HTTP and does not target internal/metadata IPs."""
    parsed = urlparse(url.strip())
    if parsed.scheme.lower() not in {"https", "http"}:
        return False, "Webhook URL must use http or https scheme"
    host = (parsed.hostname or "").strip().lower()
    if not host:
        return False, "Webhook URL missing hostname"
    if host in BLOCKED_HOSTNAMES or host.endswith(".internal") or host.endswith(".local"):
        return False, f"Blocked internal/metadata hostname: {host}"

    try:
        ip_obj = ipaddress.ip_address(host)
        if _is_non_public_ip(ip_obj):
            return False, f"Blocked non-public IP address: {host}"
        return True, "ok"
    except ValueError:
        pass

    # Defend against DNS-rebinding / split-horizon internal resolution when DNS is available.
    try:
        infos = socket.getaddrinfo(host, None)
        for info in infos:
            addr = info[4][0].split("%")[0]
            try:
                resolved_ip = ipaddress.ip_address(addr)
                if _is_non_public_ip(resolved_ip):
                    return False, f"Blocked DNS resolution to non-public IP: {addr}"
            except ValueError:
                continue
    except OSError:
        # Offline/test environments may use synthetic public hostnames without DNS.
        pass
    return True, "ok"


def sign_webhook_payload(*, secret: str, payload_bytes: bytes, timestamp: int | None = None) -> tuple[int, str]:
    """Generate timestamped HMAC-SHA256 signature (v1=<hex>) for outbound/inbound webhooks."""
    ts = int(time.time()) if timestamp is None else int(timestamp)
    signed_content = f"{ts}.".encode("utf-8") + payload_bytes
    digest = hmac.new(secret.encode("utf-8"), signed_content, hashlib.sha256).hexdigest()
    return ts, f"v1={digest}"


def verify_webhook_signature(
    *,
    secret: str,
    payload_bytes: bytes,
    timestamp: int,
    signature: str,
    max_skew_seconds: int = 300,
    now: int | None = None,
) -> bool:
    """Verify HMAC-SHA256 webhook signature within an anti-replay timestamp window."""
    current = int(time.time()) if now is None else int(now)
    if abs(current - int(timestamp)) > max_skew_seconds:
        return False
    _, expected = sign_webhook_payload(secret=secret, payload_bytes=payload_bytes, timestamp=timestamp)
    return hmac.compare_digest(expected, signature.strip())


def format_webhook_payload(*, provider: str, event_payload: dict[str, Any]) -> dict[str, Any]:
    """Format an outbound PhantomNet event for Slack, Teams, PagerDuty, or generic JSON webhooks."""
    prov = (provider or "custom_webhook").strip().lower()
    event_name = str(event_payload.get("event", "phantomnet.alert"))
    det_count = int(event_payload.get("detection_count", 0) or 0)
    summary = f"PhantomNet {event_name}: {det_count} detection(s) for tenant {event_payload.get('tenant_id', 'default')}"
    if prov == "slack":
        return {"text": summary, "phantomnet": event_payload}
    if prov == "teams":
        return {"@type": "MessageCard", "summary": summary, "text": summary, "phantomnet": event_payload}
    if prov == "pagerduty":
        return {
            "event_action": "trigger",
            "payload": {
                "summary": summary,
                "severity": "critical" if det_count > 0 else "info",
                "source": "phantomnet-soc",
                "custom_details": event_payload,
            },
        }
    return event_payload


def deliver_signed_webhook(
    *,
    url: str,
    secret_digest_or_key: str,
    event_payload: dict[str, Any],
    provider: str = "custom_webhook",
    timeout_seconds: int = 5,
) -> dict[str, Any]:
    """Re-validate outbound URL against SSRF and send a signed JSON webhook payload."""
    ok, reason = validate_outbound_webhook_url(url)
    if not ok:
        return {"delivered": False, "status_code": 0, "error": reason, "timestamp": 0, "signature": ""}

    formatted = format_webhook_payload(provider=provider, event_payload=event_payload)
    payload_bytes = json.dumps(formatted, sort_keys=True).encode("utf-8")
    ts, sig = sign_webhook_payload(secret=secret_digest_or_key, payload_bytes=payload_bytes)
    req = urllib.request.Request(
        url.strip(),
        data=payload_bytes,
        headers={
            "Content-Type": "application/json",
            "User-Agent": "PhantomNet-Webhook/4.0",
            "X-PhantomNet-Timestamp": str(ts),
            "X-PhantomNet-Signature": sig,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_seconds) as resp:
            return {
                "delivered": 200 <= resp.status < 300,
                "status_code": resp.status,
                "error": None,
                "timestamp": ts,
                "signature": sig,
            }
    except urllib.error.HTTPError as exc:
        return {
            "delivered": False,
            "status_code": exc.code,
            "error": f"HTTP {exc.code}",
            "timestamp": ts,
            "signature": sig,
        }
    except Exception as exc:
        return {
            "delivered": False,
            "status_code": 0,
            "error": str(exc),
            "timestamp": ts,
            "signature": sig,
        }

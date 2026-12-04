"""SSRF-safe outbound URL validation and HMAC-SHA256 webhook signing/verification."""
from __future__ import annotations

import hashlib
import hmac
import ipaddress
import time
from urllib.parse import urlparse

BLOCKED_HOSTNAMES = frozenset({"localhost", "metadata.google.internal", "169.254.169.254"})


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
        if (
            ip_obj.is_private
            or ip_obj.is_loopback
            or ip_obj.is_link_local
            or ip_obj.is_multicast
            or ip_obj.is_reserved
        ):
            return False, f"Blocked non-public IP address: {host}"
    except ValueError:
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

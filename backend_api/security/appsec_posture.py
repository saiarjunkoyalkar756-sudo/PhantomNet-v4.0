"""Backend development security posture & API risk engine.

Provides enterprise AppSec controls for:
1. API endpoint inventory auditing (unauthenticated sensitive routes, shadow APIs, missing tenant scope).
2. Request/response payload inspection (SSRF, JWT alg=none, SQLi/SSTI, secret leakage).
3. Continuous AppSec posture scoring with prioritized remediations.
"""
from __future__ import annotations

import base64
import json
import re
from dataclasses import dataclass
from typing import Iterable, Sequence

PUBLIC_ALLOWED_PATHS = frozenset({"/health", "/ready", "/metrics", "/openapi.json", "/docs", "/redoc", "/auth/token", "/auth/register"})

SSRF_TARGET_RE = re.compile(
    r"(?i)https?://(?:169\.254\.169\.254|127\.0\.0\.1|localhost|0\.0\.0\.0|\[::1\]|metadata\.google\.internal)"
)
SECRET_LEAK_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("aws_access_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("github_pat", re.compile(r"\bgh[pousr]_[A-Za-z0-9_]{20,}\b")),
    ("private_key_pem", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
)
INJECTION_RE = re.compile(
    r"(?i)(?:\bunion\s+select\b|\bdrop\s+table\b|\bor\s+1=1\b|\{\{.*?\}\}|\$\{.*?\})"
)


@dataclass(frozen=True)
class ApiEndpointSpec:
    """Metadata describing a registered backend API endpoint."""

    method: str
    path: str
    requires_auth: bool
    tenant_scoped: bool
    rate_limited: bool = True
    documented: bool = True


@dataclass(frozen=True)
class AppSecFinding:
    """Actionable security finding produced by the AppSec engine."""

    category: str
    severity: str
    target: str
    title: str
    remediation: str


@dataclass(frozen=True)
class AppSecPostureReport:
    """Aggregated backend security posture report."""

    score: int
    grade: str
    total_endpoints: int
    findings: tuple[AppSecFinding, ...]


def _has_jwt_alg_none(token: str) -> bool:
    parts = token.split(".")
    if len(parts) < 2:
        return False
    header_b64 = parts[0] + "=" * (-len(parts[0]) % 4)
    try:
        decoded = base64.urlsafe_b64decode(header_b64.encode("ascii"))
        header = json.loads(decoded.decode("utf-8"))
        return str(header.get("alg", "")).lower() == "none"
    except Exception:
        return False


class AppSecPostureEngine:
    """Evaluates backend API posture and inspects payloads for runtime security risks."""

    def audit_endpoints(self, endpoints: Sequence[ApiEndpointSpec]) -> AppSecPostureReport:
        findings: list[AppSecFinding] = []
        penalty = 0

        for ep in endpoints:
            target = f"{ep.method.upper()} {ep.path}"
            is_public_safe = ep.path in PUBLIC_ALLOWED_PATHS

            if not ep.requires_auth and not is_public_safe:
                findings.append(
                    AppSecFinding(
                        category="broken_authentication",
                        severity="critical",
                        target=target,
                        title="Unauthenticated non-public API endpoint exposed",
                        remediation="Attach server-side JWT/RBAC dependency before handler execution.",
                    )
                )
                penalty += 25

            if ep.requires_auth and not ep.tenant_scoped and "/admin" not in ep.path:
                findings.append(
                    AppSecFinding(
                        category="bola_tenant_isolation",
                        severity="high",
                        target=target,
                        title="Authenticated endpoint missing explicit tenant_id scope",
                        remediation="Enforce tenant_id scoping from verified token claims.",
                    )
                )
                penalty += 15

            if not ep.rate_limited and not is_public_safe:
                findings.append(
                    AppSecFinding(
                        category="missing_rate_limit",
                        severity="medium",
                        target=target,
                        title="Endpoint lacks rate-limiting protection",
                        remediation="Apply gateway Redis token-bucket or slowapi rate limit.",
                    )
                )
                penalty += 8

            if not ep.documented:
                findings.append(
                    AppSecFinding(
                        category="shadow_api",
                        severity="medium",
                        target=target,
                        title="Undocumented shadow API endpoint detected",
                        remediation="Register endpoint in OpenAPI schema or retire legacy route.",
                    )
                )
                penalty += 10

        score = max(0, 100 - penalty)
        grade = "A" if score >= 90 else "B" if score >= 75 else "C" if score >= 60 else "D" if score >= 40 else "F"
        return AppSecPostureReport(
            score=score,
            grade=grade,
            total_endpoints=len(endpoints),
            findings=tuple(findings),
        )

    def inspect_payload(self, *, target: str, payload: str, headers: dict[str, str] | None = None) -> list[AppSecFinding]:
        findings: list[AppSecFinding] = []

        if SSRF_TARGET_RE.search(payload):
            findings.append(
                AppSecFinding(
                    category="ssrf_risk",
                    severity="critical",
                    target=target,
                    title="Payload targets internal or cloud metadata address",
                    remediation="Block loopback, link-local, and metadata IPs in outbound HTTP allowlists.",
                )
            )

        if INJECTION_RE.search(payload):
            findings.append(
                AppSecFinding(
                    category="injection_risk",
                    severity="high",
                    target=target,
                    title="Potential SQL or template injection pattern detected",
                    remediation="Use parameterized queries and strict schema validation.",
                )
            )

        for secret_name, pattern in SECRET_LEAK_PATTERNS:
            if pattern.search(payload):
                findings.append(
                    AppSecFinding(
                        category="secret_exposure",
                        severity="critical",
                        target=target,
                        title=f"Credential or private key pattern ({secret_name}) detected in payload",
                        remediation="Redact secrets from payloads/logs and rotate exposed credentials.",
                    )
                )

        if headers:
            auth_header = headers.get("Authorization") or headers.get("authorization") or ""
            if auth_header.lower().startswith("bearer "):
                token = auth_header.split(" ", 1)[1].strip()
                if _has_jwt_alg_none(token):
                    findings.append(
                        AppSecFinding(
                            category="jwt_alg_none",
                            severity="critical",
                            target=target,
                            title="JWT using disallowed alg=none rejected",
                            remediation="Enforce explicit HS256/RS256 algorithm allowlist on verification.",
                        )
                    )

        return findings

"""Static behavioral & command-line analyzer for sandboxed artifact inspection."""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass

SIGNATURES: tuple[tuple[str, str, str, re.Pattern[str]], ...] = (
    ("powershell_encoded_cmd", "high", "T1059.001", re.compile(r"(?i)powershell(?:\.exe)?\s+.*-(?:enc|encodedcommand)\b")),
    ("curl_pipe_shell", "critical", "T1059.004", re.compile(r"(?i)(?:curl|wget)\s+[^|\n]+\|\s*(?:ba)?sh\b")),
    ("bash_dev_tcp", "critical", "T1059.004", re.compile(r"/dev/tcp/[0-9a-zA-Z.-]+/\d+")),
    ("certutil_download", "high", "T1105", re.compile(r"(?i)certutil(?:\.exe)?\s+.*-urlcache")),
    ("chmod_exec_tmp", "medium", "T1222.002", re.compile(r"(?i)chmod\s+\+x\s+/tmp/")),
)


@dataclass(frozen=True)
class SandboxStaticReport:
    """Deterministic static analysis verdict without executing untrusted code."""

    artifact_name: str
    sha256: str
    verdict: str  # suspicious | benign
    risk_score: int
    matched_behaviors: tuple[dict[str, str], ...]


def inspect_artifact_statically(*, artifact_name: str, content: str) -> SandboxStaticReport:
    """Inspect script/command text statically without spawning subprocesses."""
    digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
    matches: list[dict[str, str]] = []
    score = 0

    for sig_id, severity, mitre, pattern in SIGNATURES:
        if pattern.search(content):
            matches.append({"signature": sig_id, "severity": severity, "mitre_technique": mitre})
            score += 40 if severity == "critical" else 30 if severity == "high" else 15

    capped = min(100, score)
    verdict = "suspicious" if matches else "benign"
    return SandboxStaticReport(
        artifact_name=artifact_name,
        sha256=digest,
        verdict=verdict,
        risk_score=capped,
        matched_behaviors=tuple(matches),
    )

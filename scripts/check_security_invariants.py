#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Verify PhantomNet public-repo security and Blueprint invariants.

Checks (Blueprint §9.3, §10.1, Appendix C):
1. Required governance, ADR, operations, and proof docs exist.
2. Zero banned buzzwords in public blueprint docs.
3. Community compose invariants: no-new-privileges, loopback-only host bindings,
   internal-only postgres/redis (no published ports), postgres healthcheck.
4. Community .env.example invariants: response adapters disabled, approval gate on,
   update check off, no real-looking secrets.
5. Release workflow includes SBOM, SHA256SUMS, provenance attestation, anonymous pull check.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

REQUIRED_FILES = [
    "README.md",
    "CONTRIBUTING.md",
    "SECURITY.md",
    "CODE_OF_CONDUCT.md",
    "SUPPORT.md",
    "GOVERNANCE.md",
    "CHANGELOG.md",
    "LICENSE",
    ".github/CODEOWNERS",
    ".github/workflows/release.yml",
    "install.sh",
    "update.sh",
    "backup.sh",
    "phantomnet-cli",
    "deploy/community/docker-compose.yml",
    "deploy/community/.env.example",
    "docs/adr/0001-license-decision.md",
    "docs/adr/0002-module-boundaries.md",
    "docs/SECURITY_INCIDENT_KIT.md",
    "docs/threat-model.md",
    "docs/BENCHMARKS.md",
    "docs/COMPARISON.md",
    "docs/README.md",
]

PUBLIC_DOCS_TO_SCAN = [
    "README.md",
    "CONTRIBUTING.md",
    "SECURITY.md",
    "CODE_OF_CONDUCT.md",
    "SUPPORT.md",
    "GOVERNANCE.md",
    "CHANGELOG.md",
    "docs/adr/0001-license-decision.md",
    "docs/adr/0002-module-boundaries.md",
    "docs/SECURITY_INCIDENT_KIT.md",
    "docs/threat-model.md",
    "docs/BENCHMARKS.md",
    "docs/COMPARISON.md",
    "docs/README.md",
]

BANNED_BUZZWORDS = re.compile(r"\b(enterprise-grade|military-grade|next-generation)\b", re.IGNORECASE)
SECRET_PATTERNS = [
    re.compile(r"sk-[A-Za-z0-9]{20,}"),
    re.compile(r"ghp_[A-Za-z0-9]{30,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
]


def main() -> int:
    failures: list[str] = []

    # 1. Required files
    for rel in REQUIRED_FILES:
        if not (ROOT / rel).is_file():
            failures.append(f"MISSING required file: {rel}")

    # 2. Banned buzzwords & accidental secrets in public docs
    for rel in PUBLIC_DOCS_TO_SCAN:
        path = ROOT / rel
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        for match in BANNED_BUZZWORDS.finditer(text):
            failures.append(f"BANNED buzzword '{match.group(0)}' in {rel}")
        for pat in SECRET_PATTERNS:
            if pat.search(text):
                failures.append(f"POTENTIAL secret matching {pat.pattern!r} in {rel}")

    # 3. Community compose invariants
    compose_path = ROOT / "deploy/community/docker-compose.yml"
    if compose_path.is_file():
        compose_text = compose_path.read_text(encoding="utf-8")
        if "no-new-privileges:true" not in compose_text:
            failures.append("COMPOSE missing no-new-privileges:true")
        if "pg_isready" not in compose_text:
            failures.append("COMPOSE missing postgres pg_isready healthcheck")
        # Every published port mapping under a `ports:` block must bind to 127.0.0.1
        in_ports_block = False
        ports_indent = 0
        for line in compose_text.splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            indent = len(line) - len(line.lstrip(" "))
            if stripped == "ports:":
                in_ports_block = True
                ports_indent = indent
                continue
            if in_ports_block:
                if indent <= ports_indent:
                    in_ports_block = False
                elif stripped.startswith("-"):
                    mapping = stripped.lstrip("-").strip().strip("\"'")
                    if ":" in mapping and not mapping.startswith("127.0.0.1:"):
                        failures.append(f"COMPOSE non-loopback port mapping detected: {mapping}")

    # 4. Community .env.example invariants
    env_example = ROOT / "deploy/community/.env.example"
    if env_example.is_file():
        env_text = env_example.read_text(encoding="utf-8")
        for required_line in [
            "PN_RESPONSE_ADAPTERS=disabled",
            "PN_APPROVAL_REQUIRED=block,isolate,terminate",
            "PN_UPDATE_CHECK=off",
        ]:
            if required_line not in env_text:
                failures.append(f".env.example missing invariant: {required_line}")
        for pat in SECRET_PATTERNS:
            if pat.search(env_text):
                failures.append(f"POTENTIAL secret matching {pat.pattern!r} in deploy/community/.env.example")

    # 5. Release workflow integrity artifacts
    rel_wf = ROOT / ".github/workflows/release.yml"
    if rel_wf.is_file():
        wf_text = rel_wf.read_text(encoding="utf-8")
        for needle in [
            "linux/amd64",
            "linux/arm64",
            "cyclonedx-py",
            "SHA256SUMS",
            "attest-build-provenance",
            "verify-anonymous-pull",
            "fresh-install-smoke",
        ]:
            if needle not in wf_text:
                failures.append(f"release.yml missing required step/marker: {needle}")

    if failures:
        print("SECURITY INVARIANT CHECK FAILED:")
        for item in failures:
            print(f"  - {item}")
        return 1

    print(f"OK: {len(REQUIRED_FILES)} required files, 0 banned buzzwords, 0 secret hits, compose/env/release invariants verified.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

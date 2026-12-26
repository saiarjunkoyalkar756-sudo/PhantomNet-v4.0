# Security Policy — PhantomNet

## Supported Versions

| Version | Status |
|---|---|
| `v0.1.x` (current community release target) | Supported (security fixes) |
| Legacy pre-release branches (`2.0.x` docs stubs) | Unsupported — migrate to current community line |

## Reporting a Vulnerability

Do **not** create a public GitHub issue, pull request, or discussion post for suspected vulnerabilities.

Preferred reporting channels:
1. **GitHub Security Advisories** (Private Vulnerability Reporting on the repository's *Security* tab).
2. **Email:** `safereport.phantomnet@protonmail.com`

Please include:
- Affected component, commit SHA, or version
- Reproduction steps using synthetic or isolated lab data only
- Expected vs. actual security boundary behavior
- Impact assessment (e.g., approval bypass, tenant-isolation leak, secret exposure)

## Response & Fix Targets

| Severity | Initial Acknowledgement | Target Patch Release |
|---|---|---|
| Critical (e.g., approval bypass, RCE, cross-tenant leak) | Within 24–72 hours | Within 72 hours (emergency patch path) |
| High | Within 72 hours | Within 7–14 days |
| Medium | Within 72 hours | Next minor release (≤ 30 days) |
| Low | Within 7 days | Best effort / next planned release |

## Coordinated Disclosure & Incident Process

1. Maintainer confirms the report privately and reproduces it in an isolated environment.
2. Fix and regression test are developed on a private advisory branch.
3. For Critical/High issues, a patched tag and release notes are issued and a CVE is requested where applicable.
4. Public disclosure occurs after the fix is available (target: coordinated release or 90 days maximum).

## Responsible Disclosure Rules

- Test **only** against systems you own or are explicitly authorized to test.
- Do not disrupt live systems, destroy data, or access other users' data.
- Never paste production secrets, private keys, or customer logs into reports.

# Security Incident Kit — PhantomNet

Minimum viable process for handling a confirmed vulnerability in PhantomNet (Blueprint §9.4).

## 1. Roles & Channels

- **Private intake:** GitHub Security Advisories or `safereport.phantomnet@protonmail.com` (see [SECURITY.md](../SECURITY.md)).
- **Incident Lead:** Project maintainer (`@saiarjunkoyalkar756-sudo`).
- **Rule:** Do not discuss unpatched vulnerabilities in public issues, PRs, or community chats.

## 2. Timeline Targets

| Milestone | Critical | High |
|---|---|---|
| Acknowledge report | ≤ 24–72 h | ≤ 72 h |
| Triage & isolate reproducer (synthetic/lab only) | ≤ 24 h | ≤ 72 h |
| Patch release & advisory draft | ≤ 72 h | ≤ 7–14 days |
| Coordinated public disclosure | After fix release (max 90 days) | After fix release (max 90 days) |

## 3. Private Advisory Template

```markdown
### Summary
<One-sentence description of the vulnerability and affected boundary.>

### Affected Versions / Commits
- Affected: <version range>
- Fixed in: <tag>

### Impact
<e.g., approval bypass, secret exposure in logs, cross-tenant leak>

### Reproduction (Sanitized / Synthetic Only)
<Minimal steps in an isolated environment.>

### Mitigation / Workaround
<Temporary configuration safeguard until upgrade.>

### Credit
<Reporter handle or "Anonymous".>
```

## 4. Pre-Written Playbook Sketches (Top Two Risk Classes)

### A. Secret Exposure in Logs
1. Stop emitting the offending field immediately via redaction middleware/logger patch.
2. Rotate any potentially exposed secrets (`POSTGRES_PASSWORD`, `JWT_SECRET_KEY`, `PHANTOMNET_AUDIT_HMAC_KEY`, provider API keys).
3. Advise operators to inspect and purge affected log files.
4. Add a CI regression test asserting the secret value never appears in captured logs.

### B. Approval-Gate Bypass
1. Default all response adapters to disabled (`PN_RESPONSE_ADAPTERS=disabled`).
2. Patch the bypassed route/service to fail closed unless a valid, unused, matching-target approval and HMAC audit record exist.
3. Add a regression test verifying the bypass fails closed and no live adapter spy is called.
4. Release emergency patch tag and advise operators to verify HMAC audit chains.

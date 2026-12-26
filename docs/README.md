# PhantomNet Documentation Hub

Organized according to the 6-section docs architecture (Get Started / Configure / Integrate / Operate / Develop / Security).

## 1. Get Started
- [README.md](../README.md) — positioning, mirror map, 15-minute quick start, honest scope
- [OPEN_SOURCE_SELF_HOSTING.md](OPEN_SOURCE_SELF_HOSTING.md) — PostgreSQL-first community compose guide
- [PHANTOMNET_V1_ONBOARDING.md](PHANTOMNET_V1_ONBOARDING.md) — product walkthrough
- [BENCHMARKS.md](BENCHMARKS.md) — reproducible evaluation harnesses and baseline receipts
- [COMPARISON.md](COMPARISON.md) — PhantomNet vs. Wazuh, Elastic Security, and Security Onion

## 2. Configure
- [../deploy/community/.env.example](../deploy/community/.env.example) — annotated community environment reference
- [PROVIDERS.md](PROVIDERS.md) — optional AI provider configuration
- [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md) — environment preparation and rollout notes

## 3. Integrate
- [WAZUH_INTEGRATION_AND_MIGRATION_GUIDE.md](WAZUH_INTEGRATION_AND_MIGRATION_GUIDE.md) — telemetry-first Wazuh pairing
- [WAZUH_TELEMETRY_PILOT_DEPLOYMENT.md](WAZUH_TELEMETRY_PILOT_DEPLOYMENT.md) — Phase 1 pilot manifests
- [WAZUH_GOVERNED_RESPONSE_DRY_RUN.md](WAZUH_GOVERNED_RESPONSE_DRY_RUN.md) — isolated dry-run verification
- [aws-security-group-containment.md](aws-security-group-containment.md) — governed cloud containment adapter (disabled by default)

## 4. Operate
- [OPERATIONS.md](OPERATIONS.md) — monitoring, logs, recovery, and operator practices
- [runbook.md](runbook.md) — operational runbook
- [DOCKER_RECOVERY_VALIDATION.md](DOCKER_RECOVERY_VALIDATION.md) — broker/PostgreSQL restart validation
- [../install.sh](../install.sh), [../update.sh](../update.sh), [../backup.sh](../backup.sh), [../phantomnet-cli](../phantomnet-cli) — community lifecycle scripts

## 5. Develop
- [ARCHITECTURE.md](ARCHITECTURE.md) — component boundaries
- [EVENT_BUS_SCHEMA.md](EVENT_BUS_SCHEMA.md) — canonical event schema
- [API_DOCUMENTATION.md](API_DOCUMENTATION.md) — REST API reference
- [governed-correlation-engineering.md](governed-correlation-engineering.md) — rules and alert suppression
- [adr/0001-license-decision.md](adr/0001-license-decision.md) — license decision ADR
- [adr/0002-module-boundaries.md](adr/0002-module-boundaries.md) — module boundaries ADR
- [../CONTRIBUTING.md](../CONTRIBUTING.md) & [../GOVERNANCE.md](../GOVERNANCE.md)

## 6. Security
- [threat-model.md](threat-model.md) — 5-band STRIDE pass, adversaries, mitigation-to-test map
- [SECURITY_INCIDENT_KIT.md](SECURITY_INCIDENT_KIT.md) — advisory template and emergency playbooks
- [tenant-isolation-and-audit-integrity.md](tenant-isolation-and-audit-integrity.md) — tenant boundaries & HMAC audit chain
- [CREDIBILITY_AND_EXTERNAL_PROOF_BASELINE.md](CREDIBILITY_AND_EXTERNAL_PROOF_BASELINE.md) — evidence taxonomy & claims policy
- [../SECURITY.md](../SECURITY.md) — private vulnerability reporting

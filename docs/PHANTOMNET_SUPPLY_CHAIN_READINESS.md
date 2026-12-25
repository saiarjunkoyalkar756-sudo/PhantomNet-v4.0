# PhantomNet Supply-Chain Readiness

- **License:** MIT (PhantomNet); sibling `ARTEX` (AGPL-3.0) remains strictly isolated with zero code copied.
- **Lockfiles:** Frontend uses `package-lock.json` (`npm ci` clean); backend uses `requirements.txt` / `backend_api/gateway_service/requirements.txt`.
- **Planned pre-GA gates (not yet enabled in CI):**
  1. Automated SCA/CVE scanning (`pip-audit`, `npm audit --omit=dev`).
  2. SBOM generation (`CycloneDX` / `SPDX`) per release artifact.
  3. Signed container image provenance (Cosign / SLSA attestation).

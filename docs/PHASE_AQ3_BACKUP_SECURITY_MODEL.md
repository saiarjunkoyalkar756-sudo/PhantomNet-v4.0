# PhantomNet Phase AQ-3 — Backup Security & Governance Model

- **Encryption at rest:** Client-side encryption (e.g., `age` or envelope KMS encryption) before upload so object storage never holds plaintext dumps.
- **Credential separation:** Backup writer identity uses write-only/create permissions; separate read-only restore identity is used for drills. Application runtime credentials never hold backup deletion rights.
- **Immutability & retention:** Enable object versioning and optional WORM/Object Lock to prevent accidental or malicious deletion within retention window.
- **Restore governance:** Production restores require explicit operator approval and emit an append-only audit event recording actor, `backup_id`, target DB, and verification outcome.
- **Confidentiality:** Never log decryption keys, storage credentials, or raw row samples in backup manifests or CI output.
- **Ownership:** Assigned platform operator reviews weekly restore-drill status and responds to missed-backup alerts.

# PhantomNet Known Limitations

1. **Simulation-only defence posture:** All cyber-defence scenarios, telemetry, findings, evaluations, recovery verifications, and response outcomes are strictly synthetic/simulated. Simulation success does **not** prove real-world attack prevention.
2. **Retrieval mode:** Knowledge and memory retrieval uses deterministic hybrid keyword/tag overlap, recency decay, confidence weighting, and provenance scoring (`semantic_vector_enabled=false`). No external vector DB is required or enabled.
3. **Dispatch semantics:** Phase AC autonomous dispatch provides **`at_least_once_idempotent`** semantics backed by PostgreSQL idempotency keys — not network-level exactly-once message delivery.
4. **Shared runtime state (Phase AJ):** `SharedRuntimeState` is now wired into both `RuntimeMetrics` (`observability.py`) and `ProviderFailoverPool` (`provider_pool.py`), verified against a real disposable Redis 7 container across two independent OS processes with graceful `process_local_fallback` on outage.
5. **Contradiction detection:** Phase Y flags opposing polarity markers across records sharing a `subject_key`; full NLI contradiction detection is deferred.
6. **Exploration graph migration (`a7b8c9d0e1f2`):** Remains an untracked pre-existing local file preserved untouched per repository policy.
7. **Production hardening remaining:** Live automated scheduled off-host backups and independent external penetration testing remain required before any production GA claim (full 68-table Alembic PG16 backup/restore drill verified via `scripts/backup_restore_verify.sh`).

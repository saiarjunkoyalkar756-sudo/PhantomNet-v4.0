# PhantomNet Release Gate

## Pre-Release Checklist (Local Alpha → Pre-GA)
- [x] Branch clean except preserved protected/excluded files and approved docs
- [x] Alembic single head (`a7b8c9d0e1f2`) verified
- [x] Backend regression (49/49 at `4ce1e0b`) and Frontend (ESLint `0`, Vitest `18/18` / `53/53`, build `0`) verified
- [x] Live 2-process Redis 7 shared state & outage fallback verified (`88867af`)
- [x] Full 68-table Alembic PG16 backup/restore drill verified (`88867af`)
- [x] Simulation-only safeguard verified (`enforcement_enabled=false`, `0` violations)
- [ ] AQ-1 Distributed Redis rate limiting implemented & 2-process tested
- [ ] AQ-2 `SecretProvider` protocol & conditional `NEO4J_PASSWORD` validation implemented
- [ ] AQ-3 Off-host encrypted backup upload, catalog diff (`pg_indexes`, `table_constraints`, `pg_sequences`), and measured RPO/RTO
- [ ] Sustained multi-node PostgreSQL 16 load test executed
- [ ] Independent external penetration test completed & high/critical items remediated
- [ ] Explicit owner sign-off prior to any GitHub push, tag, release, or deployment

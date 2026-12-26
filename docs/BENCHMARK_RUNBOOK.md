# Linux Reference VM Benchmark Runbook

> **Policy:** Do not fabricate numbers. Record only measured outputs with exact hardware, OS, kernel, Docker version, and commit SHA.

## Reference Hardware Target
- **CPU / RAM / Disk:** 2 vCPU, 4 GB RAM, 20 GB SSD (laptop/small-VM community baseline)
- **OS:** Ubuntu 24.04 LTS (`linux/amd64`)
- **Profile:** `deploy/community/docker-compose.yml` (PostgreSQL-first, adapters disabled)

## Commands to Run

```bash
./phantomnet-cli doctor
python3 scripts/benchmark_canonical_soc.py
python3 scripts/run_resilience_stress.py --events 500
python3 scripts/evaluate_v07_independent.py
./scripts/run_docker_recovery_validation.sh
```

## Results Table Template (Fill After Running on Linux VM)

| Metric | Measured Value | Harness / Command | Environment (CPU/RAM/OS/SHA) | Date (UTC) |
|---|---|---|---|---|
| Ingestion throughput (events/sec) | _TBD_ | `benchmark_canonical_soc.py` | _TBD_ | _TBD_ |
| Detection latency p50 / p95 (ms) | _TBD_ | `benchmark_canonical_soc.py` | _TBD_ | _TBD_ |
| Resilience stress (500 events) | _TBD_ | `run_resilience_stress.py --events 500` | _TBD_ | _TBD_ |
| Restart recovery time (sec) | _TBD_ | `run_docker_recovery_validation.sh` | _TBD_ | _TBD_ |
| Community stack cold start (sec) | _TBD_ | `./install.sh` | _TBD_ | _TBD_ |
| V0.7 independent synthetic eval | `14/14` (local Win dev, `9609f65`) | `evaluate_v07_independent.py` | Windows dev / SQLite / `9609f65` | 2026-12-26 |

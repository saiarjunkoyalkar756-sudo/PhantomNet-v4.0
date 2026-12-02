# PhantomNet v4.0 Health Matrix

**Date:** 2026-12-02  
**Commit:** `f358499` / `66a3bfe` (VPS `3.27.169.179`)

| Service | `/health` | `/ready` | `/metrics` | Latency | Dependency States | Failure Reason |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `gateway-service` | `200` | `200` | `200` | `0.015s` | `database: healthy`, `kafka: healthy`, `redis: healthy`, `neo4j: healthy` | None |
| `postgres` | Healthy (Docker) | N/A | N/A | N/A | Up 28h+ | None |
| `redis` | Healthy (Docker) | N/A | N/A | N/A | Up 28h+ | None |
| `neo4j` | Healthy (Docker) | N/A | N/A | N/A | Up 28h+ (`bolt_port_reachable`) | None |
| `redpanda` | Healthy (Docker) | N/A | N/A | N/A | Up 28h+ (`9092/tcp`) | None |
| `prometheus` | Up (Docker) | N/A | N/A | N/A | Up | None |
| `phantomnet-frontend` | Up (Docker) | N/A | N/A | N/A | Nginx serving `dist/` | None |

#!/usr/bin/env bash
# Phase AH: Disposable PostgreSQL 16 Backup & Restore Verification Drill
# Never accesses existing development or production databases/volumes.
set -euo pipefail

CN="phantomnet-ah-backup"
DUMP="/tmp/phantomnet_ah_dump.pgdump"
docker rm -f "$CN" >/dev/null 2>&1 || true
trap 'docker rm -f "$CN" >/dev/null 2>&1 || true' EXIT

docker run -d --rm --name "$CN" \
  -e POSTGRES_DB=phantomnet_src \
  -e POSTGRES_USER=pn_test \
  -e POSTGRES_PASSWORD=pn-ephemeral-pass \
  postgres:16-alpine >/dev/null

for i in $(seq 1 30); do
  if docker exec "$CN" pg_isready -U pn_test -d phantomnet_src >/dev/null 2>&1; then
    break
  fi
  sleep 1
done

echo "STEP=seed_source_db"
docker exec -i "$CN" psql -U pn_test -d phantomnet_src <<'SQL'
CREATE TABLE tenants (id TEXT PRIMARY KEY, name TEXT NOT NULL);
CREATE TABLE task_sessions (id TEXT PRIMARY KEY, tenant_id TEXT NOT NULL REFERENCES tenants(id), title TEXT NOT NULL, status TEXT NOT NULL);
CREATE TABLE graph_nodes (id TEXT PRIMARY KEY, tenant_id TEXT NOT NULL REFERENCES tenants(id), graph_scope TEXT NOT NULL, label TEXT NOT NULL, provenance TEXT NOT NULL);
INSERT INTO tenants VALUES ('t-1', 'Tenant One'), ('t-2', 'Tenant Two');
INSERT INTO task_sessions VALUES ('tsk-1', 't-1', 'Synthetic investigation', 'completed'), ('tsk-2', 't-2', 'Other tenant task', 'pending');
INSERT INTO graph_nodes VALUES ('knw-1', 't-1', 'knowledge_meta', 'Verified synthetic fact', 'telemetry_ledger');
SQL

echo "STEP=pg_dump"
docker exec "$CN" pg_dump -U pn_test -Fc phantomnet_src -f "$DUMP"

echo "STEP=create_clean_restore_db"
docker exec "$CN" createdb -U pn_test phantomnet_restored

echo "STEP=pg_restore"
docker exec "$CN" pg_restore -U pn_test -d phantomnet_restored --no-owner "$DUMP"

echo "STEP=verify_integrity_and_tenant_isolation"
TENANT_COUNT=$(docker exec "$CN" psql -U pn_test -d phantomnet_restored -tAc "SELECT count(*) FROM tenants;")
T1_TASKS=$(docker exec "$CN" psql -U pn_test -d phantomnet_restored -tAc "SELECT count(*) FROM task_sessions WHERE tenant_id='t-1';")
T2_TASKS=$(docker exec "$CN" psql -U pn_test -d phantomnet_restored -tAc "SELECT count(*) FROM task_sessions WHERE tenant_id='t-2';")
PROVENANCE=$(docker exec "$CN" psql -U pn_test -d phantomnet_restored -tAc "SELECT provenance FROM graph_nodes WHERE id='knw-1';")

test "$TENANT_COUNT" = "2"
test "$T1_TASKS" = "1"
test "$T2_TASKS" = "1"
test "$PROVENANCE" = "telemetry_ledger"

echo "TENANTS=$TENANT_COUNT T1_TASKS=$T1_TASKS T2_TASKS=$T2_TASKS PROVENANCE=$PROVENANCE"
echo "BACKUP_RESTORE_DRILL=PASS"

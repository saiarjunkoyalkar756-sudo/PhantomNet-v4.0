#!/usr/bin/env bash
# Phase AJ: Full Alembic-Schema Disposable PostgreSQL 16 Backup & Restore Drill
# Never accesses existing development or production databases/volumes.
set -euo pipefail

CN="phantomnet-aj-backup"
DUMP="/tmp/phantomnet_aj_full.pgdump"
REPO="/mnt/c/Users/koyal/Downloads/phantomnet/PhantomNet-v4.0"
docker rm -f "$CN" >/dev/null 2>&1 || true
trap 'docker rm -f "$CN" >/dev/null 2>&1 || true' EXIT

docker run -d --rm --name "$CN" \
  -e POSTGRES_DB=phantomnet_src \
  -e POSTGRES_USER=pn_test \
  -e POSTGRES_PASSWORD=pn-ephemeral-pass \
  -p 127.0.0.1:55433:5432 \
  postgres:16-alpine >/dev/null

for i in $(seq 1 30); do
  if docker exec "$CN" pg_isready -U pn_test -d phantomnet_src >/dev/null 2>&1; then
    break
  fi
  sleep 1
done

echo "STEP=alembic_upgrade_head"
docker run --rm --network host \
  -v "$REPO:/app" \
  -w /app \
  -e PYTHONPATH=. \
  -e ENVIRONMENT=testing \
  -e DATABASE_URL=postgresql+asyncpg://pn_test:pn-ephemeral-pass@127.0.0.1:55433/phantomnet_src \
  -e DB_PASSWORD=pn-ephemeral-pass \
  -e REDIS_URL=redis://127.0.0.1:6379/0 \
  -e JWT_SECRET_KEY=ci-ephemeral-jwt-secret-key-at-least-32-chars \
  python:3.12-slim bash -lc '
    set -euo pipefail
    pip install --quiet alembic "sqlalchemy[asyncio]" greenlet asyncpg "psycopg[binary]" pydantic pydantic-settings python-dotenv loguru cryptography >/dev/null
    python -m alembic -c backend_api/alembic.ini upgrade head
    HEAD=$(python -m alembic -c backend_api/alembic.ini current | awk "{print \$1}")
    echo "ALEMBIC_HEAD=$HEAD"
    test "$HEAD" = "a7b8c9d0e1f2"
  '

echo "STEP=seed_full_schema_two_tenants"
docker exec -i "$CN" psql -U pn_test -d phantomnet_src <<'SQL'
INSERT INTO tenants (id, name, is_active) VALUES
  ('11111111-1111-1111-1111-111111111111', 'aj-tenant-1', true),
  ('22222222-2222-2222-2222-222222222222', 'aj-tenant-2', true);

INSERT INTO task_sessions (id, tenant_id, title, priority, status, progress, agent_key, summary, checkpoint, created_at, updated_at) VALUES
  ('aaaaaaa1-1111-1111-1111-111111111111', '11111111-1111-1111-1111-111111111111', 'AJ T1 Synthetic Investigation', 'high', 'completed', 100, 'investigation', 'ok', '{"trace_id":"trc_aj_1"}'::jsonb, now(), now()),
  ('aaaaaaa2-2222-2222-2222-222222222222', '22222222-2222-2222-2222-222222222222', 'AJ T2 Isolated Task', 'low', 'pending', 0, 'planner', 'ok', '{"trace_id":"trc_aj_2"}'::jsonb, now(), now());

INSERT INTO graph_nodes (id, tenant_id, graph_scope, node_key, node_type, label, evidence_ids, attributes, created_at, updated_at) VALUES
  ('bbbbbbb1-1111-1111-1111-111111111111', '11111111-1111-1111-1111-111111111111', 'knowledge_meta', 'knw:aj-1', 'knowledge_record', 'Verified AJ fact', '["ev-aj-1"]'::jsonb, '{"provenance":"telemetry_ledger","knowledge_type":"verified_fact"}'::jsonb, now(), now());

INSERT INTO execution_events (id, tenant_id, task_id, level, actor, action, message, payload, created_at) VALUES
  ('ccccccc1-1111-1111-1111-111111111111', '11111111-1111-1111-1111-111111111111', 'aaaaaaa1-1111-1111-1111-111111111111', 'info', 'aj-verifier', 'investigation.created', 'Seeded AJ event', '{"trace_id":"trc_aj_1"}'::jsonb, now());
SQL

SRC_TABLES=$(docker exec "$CN" psql -U pn_test -d phantomnet_src -tAc "SELECT count(*) FROM information_schema.tables WHERE table_schema='public';")
SRC_INDEXES=$(docker exec "$CN" psql -U pn_test -d phantomnet_src -tAc "SELECT count(*) FROM pg_indexes WHERE schemaname='public';")
SRC_CONSTRAINTS=$(docker exec "$CN" psql -U pn_test -d phantomnet_src -tAc "SELECT count(*) FROM information_schema.table_constraints WHERE table_schema='public';")
SRC_SEQUENCES=$(docker exec "$CN" psql -U pn_test -d phantomnet_src -tAc "SELECT count(*) FROM pg_sequences WHERE schemaname='public';")

echo "STEP=pg_dump_custom"
docker exec "$CN" pg_dump -U pn_test -Fc phantomnet_src -f "$DUMP"
DUMP_SHA256=$(docker exec "$CN" sha256sum "$DUMP" | awk '{print $1}')
echo "DUMP_SHA256=$DUMP_SHA256"

echo "STEP=create_clean_restore_db"
docker exec "$CN" createdb -U pn_test phantomnet_restored

echo "STEP=pg_restore"
docker exec "$CN" pg_restore -U pn_test -d phantomnet_restored --no-owner "$DUMP"

echo "STEP=verify_full_schema_and_data"
DST_TABLES=$(docker exec "$CN" psql -U pn_test -d phantomnet_restored -tAc "SELECT count(*) FROM information_schema.tables WHERE table_schema='public';")
DST_INDEXES=$(docker exec "$CN" psql -U pn_test -d phantomnet_restored -tAc "SELECT count(*) FROM pg_indexes WHERE schemaname='public';")
DST_CONSTRAINTS=$(docker exec "$CN" psql -U pn_test -d phantomnet_restored -tAc "SELECT count(*) FROM information_schema.table_constraints WHERE table_schema='public';")
DST_SEQUENCES=$(docker exec "$CN" psql -U pn_test -d phantomnet_restored -tAc "SELECT count(*) FROM pg_sequences WHERE schemaname='public';")
VER=$(docker exec "$CN" psql -U pn_test -d phantomnet_restored -tAc "SELECT version_num FROM alembic_version;")
TENANTS=$(docker exec "$CN" psql -U pn_test -d phantomnet_restored -tAc "SELECT count(*) FROM tenants WHERE name LIKE 'aj-tenant-%';")
T1_TASKS=$(docker exec "$CN" psql -U pn_test -d phantomnet_restored -tAc "SELECT count(*) FROM task_sessions WHERE tenant_id='11111111-1111-1111-1111-111111111111';")
T2_TASKS=$(docker exec "$CN" psql -U pn_test -d phantomnet_restored -tAc "SELECT count(*) FROM task_sessions WHERE tenant_id='22222222-2222-2222-2222-222222222222';")
PROV=$(docker exec "$CN" psql -U pn_test -d phantomnet_restored -tAc "SELECT attributes->>'provenance' FROM graph_nodes WHERE node_key='knw:aj-1';")
EVS=$(docker exec "$CN" psql -U pn_test -d phantomnet_restored -tAc "SELECT count(*) FROM execution_events WHERE action='investigation.created';")

test "$SRC_TABLES" = "$DST_TABLES"
test "$SRC_INDEXES" = "$DST_INDEXES"
test "$SRC_CONSTRAINTS" = "$DST_CONSTRAINTS"
test "$SRC_SEQUENCES" = "$DST_SEQUENCES"
test "$VER" = "a7b8c9d0e1f2"
test "$TENANTS" = "2"
test "$T1_TASKS" = "1"
test "$T2_TASKS" = "1"
test "$PROV" = "telemetry_ledger"
test "$EVS" = "1"

echo "SRC_TABLES=$SRC_TABLES DST_TABLES=$DST_TABLES INDEXES=$DST_INDEXES CONSTRAINTS=$DST_CONSTRAINTS SEQUENCES=$DST_SEQUENCES ALEMBIC=$VER TENANTS=$TENANTS T1=$T1_TASKS T2=$T2_TASKS PROV=$PROV EVS=$EVS"
echo "FULL_SCHEMA_BACKUP_RESTORE=PASS"

#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# PhantomNet Community Profile Updater
# Blueprint Section 7.5:
#   - Pre-flight check preventing incompatible PostgreSQL major-version upgrades.
#   - Pulls pinned images / rebuilds local image.
#   - Applies Alembic migrations on restart (restart-is-the-upgrade).
#   - Verifies backend health endpoint post-update.

set -euo pipefail

DRY_RUN=0
if [[ "${1:-}" == "--dry-run" ]]; then
  DRY_RUN=1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
COMPOSE_FILE="${SCRIPT_DIR}/deploy/community/docker-compose.yml"
ENV_FILE="${SCRIPT_DIR}/deploy/community/.env"

if [[ "${DRY_RUN}" -eq 1 ]]; then
  echo "[dry-run] Would check PostgreSQL major version compatibility against postgres:16"
  echo "[dry-run] Would run: docker compose -f ${COMPOSE_FILE} --env-file ${ENV_FILE} pull"
  echo "[dry-run] Would run: docker compose -f ${COMPOSE_FILE} --env-file ${ENV_FILE} up -d --build"
  echo "[dry-run] Would verify /health endpoint"
  exit 0
fi

if [[ ! -f "${ENV_FILE}" ]]; then
  echo "ERROR: Missing ${ENV_FILE}. Run ./install.sh first." >&2
  exit 1
fi

if ! command -v docker >/dev/null 2>&1 || ! docker compose version >/dev/null 2>&1; then
  echo "ERROR: Docker Engine and Compose v2 are required." >&2
  exit 1
fi

EXPECTED_PG_MAJOR="16"
CURRENT_PG_VERSION="$(docker compose -f "${COMPOSE_FILE}" --env-file "${ENV_FILE}" exec -T postgres cat /var/lib/postgresql/data/PG_VERSION 2>/dev/null | tr -d '[:space:]' || true)"
if [[ -n "${CURRENT_PG_VERSION}" && "${CURRENT_PG_VERSION}" != "${EXPECTED_PG_MAJOR}" ]]; then
  echo "ERROR: Refusing update: data volume is PostgreSQL ${CURRENT_PG_VERSION}, expected ${EXPECTED_PG_MAJOR}. Back up and migrate PostgreSQL manually first." >&2
  exit 1
fi

echo "INFO: Updating PhantomNet community stack..."
docker compose -f "${COMPOSE_FILE}" --env-file "${ENV_FILE}" pull --ignore-buildable || true
docker compose -f "${COMPOSE_FILE}" --env-file "${ENV_FILE}" up -d --build

API_PORT="$(grep -E '^PHANTOMNET_API_PORT=' "${ENV_FILE}" | cut -d= -f2- || echo 8001)"
for _ in $(seq 1 45); do
  if curl -fsS "http://127.0.0.1:${API_PORT}/health" >/dev/null 2>&1; then
    echo "INFO: Update complete. Backend health OK on http://127.0.0.1:${API_PORT}/health"
    exit 0
  fi
  sleep 2
done

echo "ERROR: Post-update health verification failed on http://127.0.0.1:${API_PORT}/health" >&2
exit 1

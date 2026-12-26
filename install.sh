#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# PhantomNet Community Profile Installer
# Contract (Blueprint Section 7.2 & Appendix C.3):
#   1. Refuse root by default (--allow-root only for isolated CI runners).
#   2. Detect Docker + Compose v2 + openssl with actionable errors.
#   3. Generate fresh secrets via openssl; NEVER print secrets except the one-time bootstrap claim token.
#   4. Write deploy/community/.env with mode 0600 and pinned PN_VERSION.
#   5. Start deploy/community/docker-compose.yml and wait for readiness.
#   6. On failure/timeout, emit sanitized diagnostics (no secret values) and exit non-zero.
#   7. Print portal URL, docs URL, and stop/update/backup commands.

set -euo pipefail

ALLOW_ROOT=0
DRY_RUN=0
for arg in "$@"; do
  case "$arg" in
    --allow-root) ALLOW_ROOT=1 ;;
    --dry-run) DRY_RUN=1 ;;
    --help|-h)
      echo "Usage: ./install.sh [--dry-run] [--allow-root]"
      exit 0
      ;;
    *)
      echo "Unknown option: $arg" >&2
      exit 2
      ;;
  esac
done

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
COMPOSE_FILE="${SCRIPT_DIR}/deploy/community/docker-compose.yml"
ENV_FILE="${SCRIPT_DIR}/deploy/community/.env"
DIAG_DIR="${SCRIPT_DIR}/.phantomnet-diagnostics"

if [[ "$(id -u)" -eq 0 && "${ALLOW_ROOT}" -ne 1 ]]; then
  echo "ERROR: Refusing to run install.sh as root. Re-run as a regular user in the docker group (or pass --allow-root inside an isolated CI runner)." >&2
  exit 1
fi

require_cmd() {
  local cmd="$1"
  local hint="$2"
  if ! command -v "$cmd" >/dev/null 2>&1; then
    echo "ERROR: Missing required tool '$cmd'. $hint" >&2
    exit 1
  fi
}

if [[ "${DRY_RUN}" -eq 0 ]]; then
  require_cmd docker "Install Docker Engine: https://docs.docker.com/engine/install/"
  require_cmd openssl "Install openssl (e.g. apt install openssl / brew install openssl)."
  if ! docker compose version >/dev/null 2>&1; then
    echo "ERROR: Docker Compose v2 ('docker compose') is required." >&2
    exit 1
  fi
  if [[ ! -f "${COMPOSE_FILE}" ]]; then
    echo "ERROR: Missing compose file: ${COMPOSE_FILE}" >&2
    exit 1
  fi
fi

VERSION="$(git -C "${SCRIPT_DIR}" describe --tags --abbrev=0 2>/dev/null || echo "v0.1.0")"

if [[ "${DRY_RUN}" -eq 1 ]]; then
  echo "[dry-run] Would generate ${ENV_FILE} (mode 0600) with pinned PN_VERSION=${VERSION}"
  echo "[dry-run] Would keep PN_RESPONSE_ADAPTERS=disabled, PN_APPROVAL_REQUIRED=block,isolate,terminate, PN_UPDATE_CHECK=off"
  echo "[dry-run] Would run: docker compose -f ${COMPOSE_FILE} --env-file ${ENV_FILE} up -d --build"
  exit 0
fi

if [[ -f "${ENV_FILE}" ]]; then
  echo "INFO: Existing ${ENV_FILE} detected; preserving existing secrets."
else
  DB_PASS="$(openssl rand -hex 24)"
  REDIS_PASS="$(openssl rand -hex 24)"
  JWT_SECRET="$(openssl rand -hex 32)"
  CLAIM_TOKEN="$(openssl rand -hex 16)"
  AUDIT_HMAC_KEY="$(openssl rand -hex 32)"
  CONTAINMENT_HMAC_KEY="$(openssl rand -hex 32)"

  umask 077
  cat > "${ENV_FILE}" <<EOF
ENVIRONMENT=development
PHANTOMNET_SAFE_MODE=false
PHANTOMNET_WEB_PORT=3000
PHANTOMNET_API_PORT=8001
CORS_ORIGINS=http://localhost:3000,http://127.0.0.1:3000

POSTGRES_DB=phantomnet
POSTGRES_USER=phantomnet
POSTGRES_PASSWORD=${DB_PASS}
REDIS_PASSWORD=${REDIS_PASS}
JWT_SECRET_KEY=${JWT_SECRET}

PHANTOMNET_GRAPH_BACKEND=postgres
PHANTOMNET_REQUIRE_REDIS=true
PHANTOMNET_ENABLE_KAFKA=false
PHANTOMNET_ENABLE_NEO4J=false

PHANTOMNET_BOOTSTRAP_TOKEN=${CLAIM_TOKEN}
PHANTOMNET_AUDIT_HMAC_KEY=${AUDIT_HMAC_KEY}
PHANTOMNET_CONTAINMENT_AUDIT_HMAC_KEY=${CONTAINMENT_HMAC_KEY}
PHANTOMNET_CONTAINMENT_AUDIT_HMAC_KEY_ID=community-local-1

PN_VERSION=${VERSION}
PN_RESPONSE_ADAPTERS=disabled
PN_APPROVAL_REQUIRED=block,isolate,terminate
PN_UPDATE_CHECK=off
EOF
  chmod 600 "${ENV_FILE}"
  echo "INFO: Generated ${ENV_FILE} (mode 0600) with fresh random secrets."
  echo "One-time admin bootstrap claim token: ${CLAIM_TOKEN}"
  echo "(Store this token securely and clear PHANTOMNET_BOOTSTRAP_TOKEN after creating the first admin.)"
fi

echo "INFO: Starting PhantomNet community stack (${VERSION})..."
if ! docker compose -f "${COMPOSE_FILE}" --env-file "${ENV_FILE}" up -d --build; then
  mkdir -p "${DIAG_DIR}"
  DIAG_FILE="${DIAG_DIR}/install-failure-$(date -u +%Y%m%dT%H%M%SZ).log"
  docker compose -f "${COMPOSE_FILE}" --env-file "${ENV_FILE}" ps > "${DIAG_FILE}" 2>&1 || true
  echo "ERROR: Compose startup failed. Sanitized diagnostics written to: ${DIAG_FILE}" >&2
  exit 1
fi

API_PORT="$(grep -E '^PHANTOMNET_API_PORT=' "${ENV_FILE}" | cut -d= -f2- || echo 8001)"
WEB_PORT="$(grep -E '^PHANTOMNET_WEB_PORT=' "${ENV_FILE}" | cut -d= -f2- || echo 3000)"

echo "INFO: Waiting for backend healthcheck on http://127.0.0.1:${API_PORT}/health ..."
READY=0
for _ in $(seq 1 60); do
  if curl -fsS "http://127.0.0.1:${API_PORT}/health" >/dev/null 2>&1; then
    READY=1
    break
  fi
  sleep 2
done

if [[ "${READY}" -ne 1 ]]; then
  mkdir -p "${DIAG_DIR}"
  DIAG_FILE="${DIAG_DIR}/readiness-timeout-$(date -u +%Y%m%dT%H%M%SZ).log"
  docker compose -f "${COMPOSE_FILE}" --env-file "${ENV_FILE}" ps > "${DIAG_FILE}" 2>&1 || true
  echo "ERROR: Backend did not become healthy in time. Diagnostics: ${DIAG_FILE}" >&2
  exit 1
fi

echo ""
echo "PhantomNet community profile is running (response adapters: disabled)."
echo "  Dashboard: http://127.0.0.1:${WEB_PORT}"
echo "  API health: http://127.0.0.1:${API_PORT}/health"
echo "  Docs: docs/OPEN_SOURCE_SELF_HOSTING.md"
echo "  Stop: docker compose -f deploy/community/docker-compose.yml --env-file deploy/community/.env down"
echo "  Update: ./update.sh"
echo "  Backup: ./backup.sh"

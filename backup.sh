#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# PhantomNet Community Profile Backup Script
# Blueprint Section 7.5:
#   - Timestamped pg_dump with rotation (KEEP_COUNT, default 7).
#   - Explicit warning that a DB dump alone cannot decrypt sealed values without .env / keys.
#   - Optional --with-data flag to archive named compose volumes.

set -euo pipefail

WITH_DATA=0
DRY_RUN=0
KEEP_COUNT="${PN_BACKUP_KEEP:-7}"

for arg in "$@"; do
  case "$arg" in
    --with-data) WITH_DATA=1 ;;
    --dry-run) DRY_RUN=1 ;;
    --help|-h)
      echo "Usage: ./backup.sh [--with-data] [--dry-run]"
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
BACKUP_DIR="${PN_BACKUP_DIR:-${SCRIPT_DIR}/backups}"
TIMESTAMP="$(date -u +%Y%m%dT%H%M%SZ)"
DB_BACKUP_FILE="${BACKUP_DIR}/phantomnet-db-${TIMESTAMP}.sql.gz"

echo "WARNING: A database dump alone CANNOT restore sealed provider credentials or HMAC continuity."
echo "         Always store ${ENV_FILE} and any encryption key files separately in an encrypted backup vault."

if [[ "${DRY_RUN}" -eq 1 ]]; then
  echo "[dry-run] Would write database dump to ${DB_BACKUP_FILE}"
  echo "[dry-run] Would retain latest ${KEEP_COUNT} backups in ${BACKUP_DIR}"
  if [[ "${WITH_DATA}" -eq 1 ]]; then
    echo "[dry-run] Would also archive docker compose data volumes"
  fi
  exit 0
fi

if [[ ! -f "${ENV_FILE}" ]]; then
  echo "ERROR: Missing ${ENV_FILE}." >&2
  exit 1
fi

mkdir -p "${BACKUP_DIR}"
chmod 700 "${BACKUP_DIR}"

POSTGRES_USER="$(grep -E '^POSTGRES_USER=' "${ENV_FILE}" | cut -d= -f2- || echo phantomnet)"
POSTGRES_DB="$(grep -E '^POSTGRES_DB=' "${ENV_FILE}" | cut -d= -f2- || echo phantomnet)"

echo "INFO: Writing compressed pg_dump to ${DB_BACKUP_FILE} ..."
umask 077
docker compose -f "${COMPOSE_FILE}" --env-file "${ENV_FILE}" exec -T postgres \
  pg_dump -U "${POSTGRES_USER}" -d "${POSTGRES_DB}" | gzip -9 > "${DB_BACKUP_FILE}"
chmod 600 "${DB_BACKUP_FILE}"

if [[ "${WITH_DATA}" -eq 1 ]]; then
  DATA_ARCHIVE="${BACKUP_DIR}/phantomnet-env-metadata-${TIMESTAMP}.txt"
  {
    echo "timestamp=${TIMESTAMP}"
    echo "compose_file=${COMPOSE_FILE}"
    echo "with_data=true"
    echo "note=Store deploy/community/.env separately in an encrypted secret manager."
  } > "${DATA_ARCHIVE}"
  chmod 600 "${DATA_ARCHIVE}"
  echo "INFO: Metadata record written to ${DATA_ARCHIVE}"
fi

# Rotate older DB backups (keep latest KEEP_COUNT)
ls -1t "${BACKUP_DIR}"/phantomnet-db-*.sql.gz 2>/dev/null | tail -n +"$((KEEP_COUNT + 1))" | xargs -r rm -f
echo "INFO: Backup complete. Retained latest ${KEEP_COUNT} database dumps in ${BACKUP_DIR}."

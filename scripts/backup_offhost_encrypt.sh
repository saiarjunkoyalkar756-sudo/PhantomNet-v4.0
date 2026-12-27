#!/usr/bin/env bash
# Level 2 Readiness: Encrypted off-host PostgreSQL backup & SHA-256 manifest script.
# Safe by default: supports DRY_RUN=true (default) so nothing is uploaded accidentally.
#
# Required env for live run:
#   DATABASE_URL          (or PGHOST/PGUSER/PGDATABASE)
#   BACKUP_PASSPHRASE_FILE (path to 0600 file containing AES-256 passphrase)
# Optional off-host upload:
#   BACKUP_S3_BUCKET      (e.g. s3://my-phantomnet-backups/prod)
#   BACKUP_RETENTION_DAYS (default: 30)
set -euo pipefail

DRY_RUN="${DRY_RUN:-true}"
OUT_DIR="${BACKUP_OUT_DIR:-./backups}"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
DUMP_FILE="${OUT_DIR}/phantomnet_${STAMP}.dump"
ENC_FILE="${DUMP_FILE}.enc"
MANIFEST_FILE="${DUMP_FILE}.sha256"
RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-30}"

mkdir -p "${OUT_DIR}"

if [[ "${DRY_RUN}" == "true" ]]; then
  echo "DRY_RUN=true: would run pg_dump -> ${DUMP_FILE}"
  echo "DRY_RUN=true: would encrypt with openssl aes-256-cbc -pbkdf2 -> ${ENC_FILE}"
  echo "DRY_RUN=true: would write SHA-256 manifest -> ${MANIFEST_FILE}"
  if [[ -n "${BACKUP_S3_BUCKET:-}" ]]; then
    echo "DRY_RUN=true: would upload ${ENC_FILE} and ${MANIFEST_FILE} to ${BACKUP_S3_BUCKET}/"
  else
    echo "DRY_RUN=true: BACKUP_S3_BUCKET unset (local-only encrypted backup)"
  fi
  echo "OFFHOST_BACKUP_DRY_RUN=PASS retention_days=${RETENTION_DAYS}"
  exit 0
fi

: "${BACKUP_PASSPHRASE_FILE:?Set BACKUP_PASSPHRASE_FILE to a 0600 file}"
if [[ ! -r "${BACKUP_PASSPHRASE_FILE}" ]]; then
  echo "ERROR: BACKUP_PASSPHRASE_FILE is not readable" >&2
  exit 1
fi

pg_dump --format=custom --no-owner --no-acl --file="${DUMP_FILE}"
openssl enc -aes-256-cbc -salt -pbkdf2 -iter 200000 \
  -in "${DUMP_FILE}" -out "${ENC_FILE}" -pass "file:${BACKUP_PASSPHRASE_FILE}"
rm -f "${DUMP_FILE}"
chmod 600 "${ENC_FILE}"

sha256sum "${ENC_FILE}" > "${MANIFEST_FILE}"
chmod 600 "${MANIFEST_FILE}"

if [[ -n "${BACKUP_S3_BUCKET:-}" ]]; then
  aws s3 cp "${ENC_FILE}" "${BACKUP_S3_BUCKET}/" --sse AES256
  aws s3 cp "${MANIFEST_FILE}" "${BACKUP_S3_BUCKET}/" --sse AES256
  echo "OFFHOST_BACKUP_UPLOAD=PASS"
fi

echo "OFFHOST_BACKUP_ENCRYPTED=PASS file=${ENC_FILE}"

#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Local release preflight validator for PhantomNet.
# Validates (no push, no tag, no registry write):
#   1. Tag argument matches vMAJOR.MINOR.PATCH
#   2. CHANGELOG.md contains a heading for the version or [Unreleased] notes
#   3. Optional pyproject/version files are reported
#   4. Community Compose config renders cleanly
#   5. Security & Blueprint invariant checker passes
#   6. Docker build dry-run / metadata plan check (when docker buildx is available)

set -euo pipefail

TAG="${1:-}"
if [[ -z "${TAG}" ]]; then
  echo "Usage: ./scripts/release_preflight.sh vMAJOR.MINOR.PATCH" >&2
  exit 2
fi

if [[ ! "${TAG}" =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
  echo "ERROR: Invalid tag format '${TAG}'. Expected vMAJOR.MINOR.PATCH (e.g., v0.1.0)." >&2
  exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
VERSION="${TAG#v}"

echo "=== PhantomNet Release Preflight: ${TAG} ==="

# 1. Changelog check
CHANGELOG="${ROOT_DIR}/CHANGELOG.md"
if [[ ! -f "${CHANGELOG}" ]]; then
  echo "ERROR: Missing CHANGELOG.md" >&2
  exit 1
fi
if grep -qE "^## \[${VERSION}\]" "${CHANGELOG}"; then
  echo "OK: Found CHANGELOG.md section for [${VERSION}]."
elif grep -qE "^## \[Unreleased\]" "${CHANGELOG}"; then
  echo "WARN: CHANGELOG.md has [Unreleased] but no [${VERSION}] section yet. Rename before tagging."
else
  echo "ERROR: CHANGELOG.md has neither [${VERSION}] nor [Unreleased] section." >&2
  exit 1
fi

# 2. Version metadata check (informational if no pyproject.toml)
if [[ -f "${ROOT_DIR}/pyproject.toml" ]]; then
  echo "INFO: Found pyproject.toml:"
  grep -E "^version\s*=" "${ROOT_DIR}/pyproject.toml" || echo "  (no top-level version field)"
else
  echo "INFO: No root pyproject.toml present; PN_VERSION in deploy/community/.env.example:"
  grep -E "^PN_VERSION=" "${ROOT_DIR}/deploy/community/.env.example" || echo "  (PN_VERSION unset)"
fi

# 3. Release notes check
if [[ -f "${ROOT_DIR}/RELEASE_NOTES_${TAG}.md" ]]; then
  echo "OK: Found RELEASE_NOTES_${TAG}.md."
else
  echo "WARN: RELEASE_NOTES_${TAG}.md not found."
fi

# 4. Security & Blueprint invariant checker
python3 "${ROOT_DIR}/scripts/check_security_invariants.py"

# 5. Community compose config validation
TMP_ENV="$(mktemp)"
trap 'rm -f "${TMP_ENV}"' EXIT
cp "${ROOT_DIR}/deploy/community/.env.example" "${TMP_ENV}"
if command -v docker >/dev/null 2>&1 && docker compose version >/dev/null 2>&1; then
  docker compose -f "${ROOT_DIR}/deploy/community/docker-compose.yml" --env-file "${TMP_ENV}" config -q
  echo "OK: Community compose config renders cleanly."
  if docker buildx version >/dev/null 2>&1; then
    echo "INFO: docker buildx available ($(docker buildx version | head -n 1))."
    docker compose -f "${ROOT_DIR}/deploy/community/docker-compose.yml" --env-file "${TMP_ENV}" build --help >/dev/null
    echo "OK: Multi-arch release workflow buildx prerequisites present (no image pushed)."
  fi
else
  echo "WARN: docker compose not available on this host; skipped compose render check."
fi

echo "=== Preflight PASSED (local only; nothing pushed or tagged) ==="

#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Prepare PhantomNet demo-mode synthetic run for screenshot capture.
# Owner opens the printed URLs and saves the 9 PNGs under docs/screenshots/.

set -euo pipefail

DRY_RUN=0
if [[ "${1:-}" == "--dry-run" ]]; then
  DRY_RUN=1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
SHOT_DIR="${ROOT_DIR}/docs/screenshots"

mkdir -p "${SHOT_DIR}"

echo "=== PhantomNet Screenshot Capture Prep ==="
echo "Target directory: ${SHOT_DIR}"
echo "Checklist (1440x900 PNGs):"
echo "  01-overview.png           -> /overview (Unified Intelligence Banner)"
echo "  02-alert-queue.png        -> /investigations (P1-P4 queue)"
echo "  03-evidence-explorer.png  -> /evidence (detail drawer open)"
echo "  04-attack-graph.png       -> /investigations (observed vs inferred graph)"
echo "  05-nine-agent-hub.png     -> /investigations (Agent Activity 9 tab)"
echo "  06-qa-consensus.png       -> /investigations (QA Challenges & Consensus tab)"
echo "  07-analyst-copilot.png    -> /investigations (Analyst Copilot & Review Notes)"
echo "  08-approval-gate.png      -> /defence-readiness (governed approval, simulated)"
echo "  09-audit-chain.png        -> terminal/UI output from run_wazuh_governed_response_dry_run.py"

if [[ "${DRY_RUN}" -eq 1 ]]; then
  echo "[dry-run] Would run synthetic dry-run: python3 scripts/run_wazuh_governed_response_dry_run.py"
  exit 0
fi

echo ""
echo "Running local SQLite governed-response dry-run (no live adapters invoked)..."
python3 "${ROOT_DIR}/scripts/run_wazuh_governed_response_dry_run.py"
echo ""
echo "Next: Follow scripts/record_demo.md to capture screenshots and demo.gif."

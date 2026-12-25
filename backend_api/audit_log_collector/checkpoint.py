"""External file-backed pinned audit checkpoint store (Stage 3 hardening).

Stores signed `(record_count, tail_hash)` checkpoints in a separate path
(configured via `PHANTOMNET_AUDIT_CHECKPOINT_FILE` or explicit constructor path)
so operators can mount it on append-only/off-host storage to detect tail truncation
of the primary audit chain.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from backend_api.audit_log_collector.integrity import create_audit_checkpoint, verify_audit_checkpoint


class FileAuditCheckpointStore:
    def __init__(self, path: str | Path | None = None) -> None:
        raw = path or os.getenv("PHANTOMNET_AUDIT_CHECKPOINT_FILE", "")
        self._path = Path(raw) if raw else None

    @property
    def configured(self) -> bool:
        return self._path is not None

    def save(
        self,
        records: list[dict[str, Any]],
        *,
        scope: str,
        signing_key: str | bytes | None = None,
        signature_key_id: str | None = None,
    ) -> dict[str, Any]:
        if self._path is None:
            raise RuntimeError("PHANTOMNET_AUDIT_CHECKPOINT_FILE is not configured.")
        cp = create_audit_checkpoint(records, signing_key=signing_key, signature_key_id=signature_key_id)
        data: dict[str, Any] = {}
        if self._path.is_file():
            data = json.loads(self._path.read_text(encoding="utf-8"))
        data[scope] = cp
        self._path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self._path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, sort_keys=True, indent=2), encoding="utf-8")
        tmp.replace(self._path)
        return cp

    def load(
        self,
        *,
        scope: str,
        signing_key: str | bytes | None = None,
        expected_key_id: str | None = None,
    ) -> dict[str, Any] | None:
        if self._path is None or not self._path.is_file():
            return None
        data = json.loads(self._path.read_text(encoding="utf-8"))
        cp = data.get(scope)
        if not isinstance(cp, dict):
            return None
        if not verify_audit_checkpoint(cp, signing_key=signing_key, expected_key_id=expected_key_id):
            raise ValueError(f"Audit checkpoint verification failed for scope '{scope}'.")
        return cp

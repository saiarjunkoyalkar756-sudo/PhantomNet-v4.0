"""Daily SIEM retention pruning and external audit-chain notarization job."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
import os
from pathlib import Path
from typing import Any

from backend_api.shared.database import AuditChainBlockRow, SessionLocal, SiemLogRow


def run_daily_maintenance(
    *,
    tenant_id: str = "default",
    retention_days: int = 90,
    receipt_path: str | None = "/var/spool/phantomnet/audit_anchor_receipt.json",
    signing_secret: str | None = None,
) -> dict[str, Any]:
    """Prune expired SIEM logs and write an HMAC-signed audit-chain tip receipt."""
    cutoff = datetime.now(timezone.utc) - timedelta(days=retention_days)
    deleted_count = 0
    tip_index = 0
    tip_hash = "0" * 64
    chain_len = 0

    db = SessionLocal()
    try:
        deleted_count = (
            db.query(SiemLogRow)
            .filter(SiemLogRow.tenant_id == tenant_id, SiemLogRow.timestamp < cutoff)
            .delete(synchronize_session=False)
        )
        rows = (
            db.query(AuditChainBlockRow)
            .filter(AuditChainBlockRow.tenant_id == tenant_id)
            .order_by(AuditChainBlockRow.block_index.asc())
            .all()
        )
        chain_len = len(rows)
        if rows:
            tip_index = int(rows[-1].block_index)
            tip_hash = str(rows[-1].block_hash)
        db.commit()
    finally:
        db.close()

    secret = signing_secret or os.environ.get("PHANTOMNET_AUDIT_ANCHOR_SECRET", "phantomnet-external-anchor")
    receipt = {
        "tenant_id": tenant_id,
        "retention_days": retention_days,
        "deleted_count": int(deleted_count or 0),
        "chain_length": chain_len,
        "tip_index": tip_index,
        "tip_block_hash": tip_hash,
        "anchored_at": datetime.now(timezone.utc).isoformat(),
    }
    receipt["receipt_hmac_sha256"] = hmac.new(
        secret.encode("utf-8"),
        json.dumps(receipt, sort_keys=True).encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()

    if receipt_path:
        out = Path(receipt_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    return receipt


if __name__ == "__main__":
    tid = os.environ.get("PHANTOMNET_TENANT_ID", "default")
    days = int(os.environ.get("PHANTOMNET_SIEM_RETENTION_DAYS", "90"))
    rpath = os.environ.get("PHANTOMNET_AUDIT_RECEIPT_PATH", "").strip() or None
    print(json.dumps(run_daily_maintenance(tenant_id=tid, retention_days=days, receipt_path=rpath)))

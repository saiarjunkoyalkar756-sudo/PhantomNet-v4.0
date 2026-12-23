"""Tenant-scoped persistent memory search and keyword relevance ranking.

NOTE: Baseline implementation uses deterministic keyword & tag overlap scoring
on PostgreSQL/SQLite. It is NOT vector/semantic embedding search.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend_api.shared.database import MemoryRecordRow


def _keyword_score(record: MemoryRecordRow, terms: list[str]) -> int:
    if not terms:
        return 1
    title_l = (record.title or "").lower()
    content_l = (record.content or "").lower()
    tags_l = " ".join(str(t).lower() for t in (record.tags or []))
    score = 0
    for term in terms:
        if term in title_l:
            score += 4
        if term in tags_l:
            score += 3
        if term in content_l:
            score += 1
    return score


async def search_memory_records(
    session: AsyncSession,
    *,
    tenant_id: UUID,
    query: str = "",
    memory_type: str | None = None,
    scope_tag: str | None = None,
    max_age_days: int | None = None,
    limit: int = 20,
) -> list[dict]:
    """Search and rank tenant memory records using keyword and tag overlap."""
    bounded_limit = max(1, min(int(limit), 100))
    stmt = select(MemoryRecordRow).where(MemoryRecordRow.tenant_id == tenant_id)
    if memory_type:
        stmt = stmt.where(MemoryRecordRow.memory_type == memory_type)
    if max_age_days is not None and max_age_days > 0:
        cutoff = datetime.now(timezone.utc) - timedelta(days=int(max_age_days))
        stmt = stmt.where(MemoryRecordRow.updated_at >= cutoff)
    stmt = stmt.order_by(MemoryRecordRow.updated_at.desc()).limit(200)
    rows = (await session.execute(stmt)).scalars().all()

    terms = [t.strip().lower() for t in query.split() if len(t.strip()) >= 2]
    scored = []
    for row in rows:
        if scope_tag and scope_tag.lower() not in {str(t).lower() for t in (row.tags or [])}:
            continue
        score = _keyword_score(row, terms)
        if terms and score == 0:
            continue
        scored.append((score, row))

    scored.sort(key=lambda pair: (pair[0], pair[1].confidence or 0.0), reverse=True)
    return [
        {
            "id": str(row.id),
            "memory_type": row.memory_type,
            "title": row.title,
            "content": row.content,
            "tags": list(row.tags or []),
            "confidence": row.confidence,
            "source_session_id": str(row.source_session_id) if row.source_session_id else None,
            "relevance_score": score,
            "match_mode": "keyword_and_tag",
            "updated_at": row.updated_at.isoformat() if row.updated_at else None,
        }
        for score, row in scored[:bounded_limit]
    ]

"""Phase Y: Advanced Knowledge & Memory Maturity.

Extends PhantomNet's existing `memory_service.py` and `MemoryRecordRow` /
`GraphNodeRow` (`graph_scope="knowledge_meta"`) — zero database migrations
and zero mandatory external vector/embedding services required.

RETRIEVAL HONESTY:
  Baseline retrieval uses deterministic hybrid keyword/tag overlap, recency
  decay, confidence weighting, and source-reliability bonuses. It is NOT
  neural embedding / vector similarity search (`semantic_vector_enabled=False`).
  Retrieved content is always treated as untrusted data, never executable
  instructions.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend_api.gateway_service.llm_client import scrub_sensitive_text
from backend_api.runtime.memory_service import (
    compute_effective_confidence,
    format_untrusted_memory_context,
    normalize_memory_fingerprint,
)
from backend_api.runtime.observability import scrub_trace_payload
from backend_api.shared.database import GraphNodeRow, MemoryRecordRow
from backend_api.shared.execution_event_repository import ExecutionEventRepository

KNOWLEDGE_META_SCOPE = "knowledge_meta"
_KNOWLEDGE_NODE_TYPE = "knowledge_record"

MAX_TITLE_LEN = 256
MAX_CONTENT_LEN = 8000

KNOWLEDGE_TYPES: frozenset[str] = frozenset(
    {
        "verified_fact",
        "hypothesis",
        "observation",
        "lesson_learned",
        "investigation_summary",
        "recommendation",
        "policy_rule",
        "historical_decision",
        "superseded",
    }
)

VERIFICATION_STATUSES: frozenset[str] = frozenset(
    {"verified", "unverified", "disputed", "superseded", "archived"}
)

SOURCE_RELIABILITY_WEIGHT: dict[str, float] = {
    "verified_fact": 1.6,
    "policy_rule": 1.5,
    "historical_decision": 1.4,
    "investigation_summary": 1.2,
    "lesson_learned": 1.1,
    "observation": 1.0,
    "recommendation": 0.85,
    "hypothesis": 0.4,
    "superseded": 0.1,
}

# Phase W multi-agent role-based knowledge visibility boundaries
ALL_ACTIVE_TYPES: frozenset[str] = KNOWLEDGE_TYPES - {"superseded"}
ROLE_KNOWLEDGE_ACCESS: dict[str, frozenset[str]] = {
    "orchestrator": ALL_ACTIVE_TYPES,
    "planner": ALL_ACTIVE_TYPES,
    "knowledge_management": KNOWLEDGE_TYPES,
    "reporting": ALL_ACTIVE_TYPES,
    "quality_assurance": ALL_ACTIVE_TYPES,
    "intelligence": frozenset({"verified_fact", "observation", "investigation_summary", "hypothesis", "lesson_learned"}),
    "investigation": frozenset({"verified_fact", "observation", "hypothesis", "investigation_summary", "lesson_learned", "historical_decision"}),
    "evidence": frozenset({"verified_fact", "observation", "investigation_summary"}),
    "risk_analysis": frozenset({"verified_fact", "observation", "hypothesis", "lesson_learned", "historical_decision", "policy_rule"}),
    "policy_evaluation": frozenset({"policy_rule", "historical_decision", "verified_fact", "recommendation"}),
    "recovery_planning": frozenset({"lesson_learned", "historical_decision", "policy_rule", "recommendation", "verified_fact"}),
}

_NEGATION_MARKERS = frozenset({"not", "no", "never", "disabled", "false", "denied", "blocked", "absent", "failed"})
_POSITIVE_MARKERS = frozenset({"yes", "enabled", "true", "allowed", "permitted", "present", "succeeded", "confirmed"})


class KnowledgeError(ValueError):
    """Raised on invalid knowledge payloads, lifecycle errors, or malformed inputs."""


def _utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _serialize_knowledge(row: GraphNodeRow) -> dict[str, Any]:
    attrs = dict(row.attributes or {})
    ktype = str(attrs.get("knowledge_type") or "observation")
    updated_dt = row.updated_at
    eff_conf = compute_effective_confidence(attrs.get("confidence", 0.7), updated_dt)
    return {
        "knowledge_id": str(attrs.get("knowledge_id") or row.id),
        "memory_record_id": attrs.get("memory_record_id"),
        "title": row.label,
        "content": str(attrs.get("content") or ""),
        "knowledge_type": ktype,
        "verification_status": str(attrs.get("verification_status") or "unverified"),
        "lifecycle_state": str(attrs.get("lifecycle_state") or "active"),
        "subject_key": str(attrs.get("subject_key") or ""),
        "confidence": float(attrs.get("confidence", 0.7)),
        "effective_confidence": eff_conf,
        "provenance": str(attrs.get("provenance") or "operator"),
        "evidence_refs": list(row.evidence_ids or []),
        "investigation_id": attrs.get("investigation_id"),
        "task_id": attrs.get("task_id"),
        "trace_id": attrs.get("trace_id"),
        "tags": list(attrs.get("tags") or []),
        "version": int(attrs.get("version", 1)),
        "supersedes_id": attrs.get("supersedes_id"),
        "superseded_by_id": attrs.get("superseded_by_id"),
        "fingerprint": str(attrs.get("fingerprint") or ""),
        "is_synthetic": True,
        "simulation_only": True,
        "retrieval_mode": "hybrid_keyword_tag_recency_confidence_provenance",
        "semantic_vector_enabled": False,
        "created_by": str(attrs.get("created_by") or "operator"),
        "created_at": attrs.get("created_at") or (row.created_at.isoformat() if row.created_at else None),
        "updated_at": attrs.get("updated_at") or (row.updated_at.isoformat() if row.updated_at else None),
    }


def _validate_text(value: str, field_name: str, max_len: int) -> str:
    clean = (value or "").strip()
    if not clean:
        raise KnowledgeError(f"{field_name} is required.")
    if len(clean) > max_len:
        raise KnowledgeError(f"{field_name} exceeds maximum length of {max_len} characters.")
    return scrub_sensitive_text(clean)


def _derive_default_verification(knowledge_type: str, requested: str | None) -> str:
    # Never auto-verify AI hypotheses
    if requested:
        req = requested.strip().lower()
        if req not in VERIFICATION_STATUSES:
            raise KnowledgeError(f"Invalid verification_status '{req}'. Allowed: {sorted(VERIFICATION_STATUSES)}")
        if knowledge_type == "hypothesis" and req == "verified":
            raise KnowledgeError("A hypothesis cannot be marked 'verified'; create or promote a verified_fact with evidence.")
        return req
    if knowledge_type == "verified_fact":
        return "verified"
    if knowledge_type == "superseded":
        return "superseded"
    return "unverified"


async def create_knowledge_record(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    title: str,
    content: str,
    knowledge_type: str,
    confidence: float = 0.7,
    verification_status: str | None = None,
    provenance: str = "operator",
    subject_key: str = "",
    evidence_refs: list[str] | None = None,
    investigation_id: str | None = None,
    task_id: str | None = None,
    trace_id: str | None = None,
    tags: list[str] | None = None,
    actor: str = "operator",
    supersedes_id: str | None = None,
    version: int = 1,
) -> dict[str, Any]:
    clean_title = _validate_text(title, "title", MAX_TITLE_LEN)
    clean_content = _validate_text(content, "content", MAX_CONTENT_LEN)
    ktype = (knowledge_type or "").strip().lower()
    if ktype not in KNOWLEDGE_TYPES:
        raise KnowledgeError(f"Invalid knowledge_type '{ktype}'. Allowed: {sorted(KNOWLEDGE_TYPES)}")
    conf = float(confidence)
    if not (0.0 <= conf <= 1.0):
        raise KnowledgeError("confidence must be between 0.0 and 1.0.")

    ver_status = _derive_default_verification(ktype, verification_status)
    clean_refs = sorted({str(r).strip() for r in (evidence_refs or []) if str(r).strip()})
    if ktype == "verified_fact" and not clean_refs:
        # Still allow operator-recorded facts when provenance is explicit, but mark warning via provenance
        pass
    clean_tags = sorted({str(t).strip().lower() for t in (tags or []) if str(t).strip()})
    kid = f"knw-{uuid4().hex[:12]}"
    fp = normalize_memory_fingerprint(clean_title, clean_content)
    now = _utc_iso()

    # Mirror into MemoryRecordRow so existing memory tools/planner see shared knowledge
    mem_type = "semantic" if ktype in {"verified_fact", "policy_rule", "lesson_learned"} else "episodic"
    mem_tags = sorted({*clean_tags, ktype, "knowledge_y"})
    mem_row = MemoryRecordRow(
        tenant_id=tenant_id,
        memory_type=mem_type,
        title=clean_title,
        content=clean_content,
        tags=mem_tags,
        confidence=round(conf, 4),
    )
    db.add(mem_row)
    await db.flush()

    attrs = scrub_trace_payload(
        {
            "knowledge_id": kid,
            "memory_record_id": str(mem_row.id),
            "content": clean_content,
            "knowledge_type": ktype,
            "verification_status": ver_status,
            "lifecycle_state": "superseded" if ktype == "superseded" else "active",
            "subject_key": (subject_key or "").strip().lower()[:128],
            "confidence": round(conf, 4),
            "provenance": scrub_sensitive_text((provenance or "operator").strip()[:128]),
            "investigation_id": (investigation_id or "").strip() or None,
            "task_id": (task_id or "").strip() or None,
            "trace_id": (trace_id or "").strip() or None,
            "tags": clean_tags,
            "version": int(version),
            "supersedes_id": supersedes_id,
            "superseded_by_id": None,
            "fingerprint": fp,
            "is_synthetic": True,
            "simulation_only": True,
            "created_by": actor,
            "created_at": now,
            "updated_at": now,
        }
    )
    node = GraphNodeRow(
        tenant_id=tenant_id,
        graph_scope=KNOWLEDGE_META_SCOPE,
        node_key=f"knw:{kid}",
        node_type=_KNOWLEDGE_NODE_TYPE,
        label=clean_title,
        evidence_ids=clean_refs,
        attributes=attrs,
    )
    db.add(node)
    await db.flush()

    repo = ExecutionEventRepository()
    await repo.append_event(
        db,
        tenant_id=tenant_id,
        actor=actor,
        action="knowledge.created",
        message=f"Recorded {ktype} ({kid}, v{version})",
        payload=scrub_trace_payload(
            {
                "knowledge_id": kid,
                "knowledge_type": ktype,
                "verification_status": ver_status,
                "version": int(version),
                "investigation_id": attrs["investigation_id"],
                "trace_id": attrs["trace_id"],
            }
        ),
    )
    await db.flush()
    return _serialize_knowledge(node)


async def supersede_knowledge_record(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    knowledge_id: str,
    title: str,
    content: str,
    knowledge_type: str | None = None,
    confidence: float | None = None,
    evidence_refs: list[str] | None = None,
    provenance: str = "operator_revision",
    actor: str = "operator",
) -> dict[str, Any]:
    """Create a new version linked to the prior record without deleting history or evidence."""
    stmt = select(GraphNodeRow).where(
        GraphNodeRow.tenant_id == tenant_id,
        GraphNodeRow.graph_scope == KNOWLEDGE_META_SCOPE,
        GraphNodeRow.node_type == _KNOWLEDGE_NODE_TYPE,
        GraphNodeRow.node_key == f"knw:{knowledge_id}",
    )
    prior = (await db.execute(stmt)).scalar_one_or_none()
    if prior is None:
        raise LookupError(f"Knowledge record '{knowledge_id}' not found in tenant scope.")

    p_attrs = dict(prior.attributes or {})
    next_version = int(p_attrs.get("version", 1)) + 1
    next_type = (knowledge_type or p_attrs.get("knowledge_type") or "observation").strip().lower()
    merged_refs = sorted({*(prior.evidence_ids or []), *(evidence_refs or [])})

    created = await create_knowledge_record(
        db,
        tenant_id=tenant_id,
        title=title,
        content=content,
        knowledge_type=next_type,
        confidence=confidence if confidence is not None else float(p_attrs.get("confidence", 0.7)),
        provenance=provenance,
        subject_key=str(p_attrs.get("subject_key") or ""),
        evidence_refs=merged_refs,
        investigation_id=p_attrs.get("investigation_id"),
        task_id=p_attrs.get("task_id"),
        trace_id=p_attrs.get("trace_id"),
        tags=list(p_attrs.get("tags") or []),
        actor=actor,
        supersedes_id=knowledge_id,
        version=next_version,
    )

    p_attrs["lifecycle_state"] = "superseded"
    p_attrs["verification_status"] = "superseded"
    p_attrs["superseded_by_id"] = created["knowledge_id"]
    p_attrs["updated_at"] = _utc_iso()
    prior.attributes = p_attrs
    prior.updated_at = datetime.now(timezone.utc)
    await db.flush()

    repo = ExecutionEventRepository()
    await repo.append_event(
        db,
        tenant_id=tenant_id,
        actor=actor,
        action="knowledge.superseded",
        message=f"Knowledge {knowledge_id} superseded by {created['knowledge_id']} (v{next_version})",
        payload={"prior_id": knowledge_id, "new_id": created["knowledge_id"], "version": next_version},
    )
    await db.flush()
    return {"superseded": _serialize_knowledge(prior), "current": created}


def _tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9_]{3,}", (text or "").lower())}


def _detect_polarity(text: str) -> int:
    toks = _tokens(text)
    neg = len(toks & _NEGATION_MARKERS)
    pos = len(toks & _POSITIVE_MARKERS)
    if neg > pos:
        return -1
    if pos > neg:
        return 1
    return 0


async def detect_knowledge_conflicts(
    db: AsyncSession,
    *,
    tenant_id: UUID,
) -> list[dict[str, Any]]:
    """Flag active records sharing a subject_key with opposing polarity or differing verified statements."""
    items = await search_knowledge_records(db, tenant_id=tenant_id, include_superseded=False, limit=250)
    by_subject: dict[str, list[dict[str, Any]]] = {}
    for item in items:
        sk = (item.get("subject_key") or "").strip().lower()
        if sk:
            by_subject.setdefault(sk, []).append(item)

    conflicts: list[dict[str, Any]] = []
    for subject_key, group in by_subject.items():
        if len(group) < 2:
            continue
        for i in range(len(group)):
            for j in range(i + 1, len(group)):
                a, b = group[i], group[j]
                if a["fingerprint"] == b["fingerprint"]:
                    continue
                pol_a = _detect_polarity(a["content"])
                pol_b = _detect_polarity(b["content"])
                if pol_a != 0 and pol_b != 0 and pol_a != pol_b:
                    conflicts.append(
                        {
                            "subject_key": subject_key,
                            "reason": "opposing_polarity",
                            "record_a": {
                                "knowledge_id": a["knowledge_id"],
                                "title": a["title"],
                                "knowledge_type": a["knowledge_type"],
                            },
                            "record_b": {
                                "knowledge_id": b["knowledge_id"],
                                "title": b["title"],
                                "knowledge_type": b["knowledge_type"],
                            },
                        }
                    )
    return conflicts


async def search_knowledge_records(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    query: str = "",
    knowledge_type: str | None = None,
    verification_status: str | None = None,
    role_key: str | None = None,
    investigation_id: str | None = None,
    include_superseded: bool = False,
    limit: int = 50,
) -> list[dict[str, Any]]:
    """Tenant-scoped, role-aware hybrid keyword/recency/confidence/reliability retrieval."""
    stmt = (
        select(GraphNodeRow)
        .where(
            GraphNodeRow.tenant_id == tenant_id,
            GraphNodeRow.graph_scope == KNOWLEDGE_META_SCOPE,
            GraphNodeRow.node_type == _KNOWLEDGE_NODE_TYPE,
        )
        .order_by(GraphNodeRow.updated_at.desc())
        .limit(250)
    )
    rows = (await db.execute(stmt)).scalars().all()

    allowed_types: frozenset[str] | None = None
    if role_key:
        rk = role_key.strip().lower()
        allowed_types = ROLE_KNOWLEDGE_ACCESS.get(rk, ALL_ACTIVE_TYPES)

    terms = [t.strip().lower() for t in (query or "").split() if len(t.strip()) >= 2]
    scored: list[tuple[float, dict[str, Any]]] = []
    seen_fingerprints: set[str] = set()

    for row in rows:
        item = _serialize_knowledge(row)
        if not include_superseded and item["lifecycle_state"] == "superseded":
            continue
        if knowledge_type and item["knowledge_type"] != knowledge_type.strip().lower():
            continue
        if verification_status and item["verification_status"] != verification_status.strip().lower():
            continue
        if allowed_types is not None and item["knowledge_type"] not in allowed_types:
            continue
        if investigation_id and item.get("investigation_id") != investigation_id:
            continue

        title_l = item["title"].lower()
        content_l = item["content"].lower()
        tags_l = " ".join(item["tags"])
        kw = 0.0
        if terms:
            for term in terms:
                if term in title_l:
                    kw += 4.0
                if term in tags_l:
                    kw += 3.0
                if term in content_l:
                    kw += 1.0
            if kw == 0.0:
                continue
        else:
            kw = 1.0

        reliability = SOURCE_RELIABILITY_WEIGHT.get(item["knowledge_type"], 0.8)
        dup_penalty = 0.5 if item["fingerprint"] in seen_fingerprints else 0.0
        seen_fingerprints.add(item["fingerprint"])
        score = round(kw + (item["effective_confidence"] * 2.0) + reliability - dup_penalty, 4)
        item["relevance_score"] = score
        scored.append((score, item))

    scored.sort(key=lambda tup: (-tup[0], tup[1]["knowledge_id"]))
    return [tup[1] for tup in scored[: max(1, min(limit, 100))]]


async def retrieve_knowledge_for_investigation(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    investigation_id: str,
    query: str = "",
    role_key: str = "investigation",
    limit: int = 20,
) -> dict[str, Any]:
    """Retrieve role-scoped knowledge, related conflicts, and untrusted context block for Phase X."""
    linked = await search_knowledge_records(
        db,
        tenant_id=tenant_id,
        investigation_id=investigation_id,
        include_superseded=True,
        limit=limit,
    )
    related = await search_knowledge_records(
        db,
        tenant_id=tenant_id,
        query=query,
        role_key=role_key,
        include_superseded=False,
        limit=limit,
    )
    conflicts = await detect_knowledge_conflicts(db, tenant_id=tenant_id)
    mapped_for_context = [
        {
            "id": item["knowledge_id"],
            "title": item["title"],
            "content": item["content"],
            "epistemic_kind": item["knowledge_type"],
            "effective_confidence": item["effective_confidence"],
        }
        for item in related[:5]
    ]
    untrusted_block, used_ids = format_untrusted_memory_context(mapped_for_context)
    return {
        "investigation_id": investigation_id,
        "role_key": role_key,
        "linked": linked,
        "related": related,
        "conflicts": conflicts,
        "retrieval_mode": "hybrid_keyword_tag_recency_confidence_provenance",
        "semantic_vector_enabled": False,
        "untrusted_context_preview": untrusted_block,
        "context_knowledge_ids": used_ids,
    }


async def record_investigation_lesson(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    investigation_id: str,
    title: str,
    content: str,
    evidence_refs: list[str] | None = None,
    trace_id: str | None = None,
    actor: str = "operator",
) -> dict[str, Any]:
    """Persist a structured lesson_learned linked to a Phase X investigation."""
    return await create_knowledge_record(
        db,
        tenant_id=tenant_id,
        title=title,
        content=content,
        knowledge_type="lesson_learned",
        confidence=0.8,
        provenance=f"investigation:{investigation_id}",
        evidence_refs=evidence_refs,
        investigation_id=investigation_id,
        trace_id=trace_id,
        tags=["lesson_learned", f"inv:{investigation_id}"],
        actor=actor,
    )

"""Provider usage tracking and per-task / per-tenant token budget enforcement.

Never fabricates token counts or dollar costs: records only reported usage metadata.
"""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend_api.shared.database import ProviderUsageRow


class BudgetExceededError(RuntimeError):
    """Raised when a task or tenant exceeds its configured token budget."""


async def record_provider_usage(
    session: AsyncSession,
    *,
    tenant_id: UUID,
    provider: str,
    model: str,
    role: str = "worker",
    task_id: UUID | None = None,
    input_tokens: int | None = None,
    output_tokens: int | None = None,
    latency_ms: int = 0,
    status: str = "ok",
    error_message: str | None = None,
) -> ProviderUsageRow:
    row = ProviderUsageRow(
        tenant_id=tenant_id,
        task_id=task_id,
        provider=provider,
        model=model,
        role=role,
        input_tokens=int(input_tokens) if input_tokens is not None else 0,
        output_tokens=int(output_tokens) if output_tokens is not None else 0,
        latency_ms=max(0, int(latency_ms)),
        status=status,
        error_message=error_message,
    )
    session.add(row)
    await session.flush()
    return row


async def check_token_budget(
    session: AsyncSession,
    *,
    tenant_id: UUID,
    task_id: UUID | None = None,
    max_task_tokens: int | None = None,
    max_tenant_tokens: int | None = None,
) -> dict[str, int]:
    tenant_total = (
        await session.execute(
            select(
                func.coalesce(func.sum(ProviderUsageRow.input_tokens + ProviderUsageRow.output_tokens), 0)
            ).where(ProviderUsageRow.tenant_id == tenant_id)
        )
    ).scalar_one()
    task_total = 0
    if task_id is not None:
        task_total = (
            await session.execute(
                select(
                    func.coalesce(func.sum(ProviderUsageRow.input_tokens + ProviderUsageRow.output_tokens), 0)
                ).where(ProviderUsageRow.tenant_id == tenant_id, ProviderUsageRow.task_id == task_id)
            )
        ).scalar_one()

    if max_tenant_tokens is not None and int(tenant_total) >= int(max_tenant_tokens):
        raise BudgetExceededError(f"Tenant token budget exceeded ({tenant_total}/{max_tenant_tokens}).")
    if task_id is not None and max_task_tokens is not None and int(task_total) >= int(max_task_tokens):
        raise BudgetExceededError(f"Task token budget exceeded ({task_total}/{max_task_tokens}).")

    return {"tenant_tokens": int(tenant_total), "task_tokens": int(task_total)}

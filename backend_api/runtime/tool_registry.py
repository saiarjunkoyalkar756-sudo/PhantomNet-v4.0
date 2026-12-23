"""Permission-controlled general-purpose productivity tool registry.

Strictly limited to harmless document/data productivity operations. No external
shell execution, network probing, or security-operation execution tools.
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from typing import Any, Awaitable, Callable
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from backend_api.shared.database import ToolExecutionRow


class ToolPermissionError(PermissionError):
    """Raised when a tenant or role lacks permission to invoke a tool."""


class TextStatsInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(min_length=1, max_length=20000)


class ExtractBulletsInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(min_length=1, max_length=20000)
    max_items: int = Field(default=10, ge=1, le=50)


class FormatReportInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1, max_length=256)
    items: list[str] = Field(default_factory=list, max_length=50)


@dataclass(frozen=True)
class RegisteredTool:
    tool_id: str
    name: str
    description: str
    required_capability: str
    timeout_sec: float
    input_model: type[BaseModel]
    handler: Callable[[BaseModel], Awaitable[dict[str, Any]]]


async def _handle_text_stats(data: TextStatsInput) -> dict[str, Any]:
    lines = [ln for ln in data.text.splitlines() if ln.strip()]
    words = data.text.split()
    return {"char_count": len(data.text), "word_count": len(words), "line_count": len(lines)}


async def _handle_extract_bullets(data: ExtractBulletsInput) -> dict[str, Any]:
    parts = [p.strip(" -*\t") for p in data.text.replace("\n", ".").split(".") if len(p.strip(" -*\t")) > 3]
    selected = parts[: data.max_items]
    return {"items": selected, "count": len(selected)}


async def _handle_format_report(data: FormatReportInput) -> dict[str, Any]:
    body = "\n".join(f"- {item}" for item in data.items) or "- (no items)"
    return {"markdown": f"# {data.title}\n\n{body}\n"}


class ProductivityToolRegistry:
    """In-memory registry of authorized, audited productivity tools."""

    def __init__(self) -> None:
        self._tools: dict[str, RegisteredTool] = {}
        self.register(
            RegisteredTool(
                tool_id="text.stats",
                name="Text Statistics",
                description="Counts characters, words, and non-empty lines in provided text.",
                required_capability="alerts:read",
                timeout_sec=2.0,
                input_model=TextStatsInput,
                handler=_handle_text_stats,
            )
        )
        self.register(
            RegisteredTool(
                tool_id="text.extract_bullets",
                name="Extract Bullet Points",
                description="Splits document text into structured bullet items.",
                required_capability="cases:write",
                timeout_sec=3.0,
                input_model=ExtractBulletsInput,
                handler=_handle_extract_bullets,
            )
        )
        self.register(
            RegisteredTool(
                tool_id="report.format_markdown",
                name="Format Markdown Report",
                description="Formats a structured title and list of findings into Markdown.",
                required_capability="cases:write",
                timeout_sec=3.0,
                input_model=FormatReportInput,
                handler=_handle_format_report,
            )
        )

    def register(self, tool: RegisteredTool) -> None:
        self._tools[tool.tool_id] = tool

    def list_tools(self) -> list[dict[str, Any]]:
        return [
            {
                "tool_id": t.tool_id,
                "name": t.name,
                "description": t.description,
                "required_capability": t.required_capability,
                "timeout_sec": t.timeout_sec,
                "input_schema": t.input_model.model_json_schema(),
            }
            for t in self._tools.values()
        ]

    async def invoke(
        self,
        session: AsyncSession,
        *,
        tenant_id: UUID,
        tool_id: str,
        raw_input: dict[str, Any],
        granted_capabilities: frozenset[str],
        task_id: UUID | None = None,
        intent_id: UUID | None = None,
    ) -> dict[str, Any]:
        tool = self._tools.get(tool_id)
        if tool is None:
            raise LookupError(f"Tool '{tool_id}' is not registered.")
        if tool.required_capability not in granted_capabilities:
            raise ToolPermissionError(
                f"Missing required capability '{tool.required_capability}' for tool '{tool_id}'."
            )

        started = time.monotonic()
        try:
            validated = tool.input_model.model_validate(raw_input)
        except ValidationError as exc:
            raise ValueError(str(exc)) from exc

        status = "completed"
        output: dict[str, Any] = {}
        err: str | None = None
        try:
            output = await asyncio.wait_for(tool.handler(validated), timeout=tool.timeout_sec)
        except Exception as exc:
            status = "failed"
            err = f"{type(exc).__name__}: {exc}"

        duration_ms = int((time.monotonic() - started) * 1000)
        audit = ToolExecutionRow(
            tenant_id=tenant_id,
            task_id=task_id,
            intent_id=intent_id,
            tool_id=tool.tool_id,
            status=status,
            duration_ms=duration_ms,
            input_payload=validated.model_dump(),
            output_payload=output,
            error_message=err,
        )
        session.add(audit)
        await session.flush()

        if status == "failed":
            raise RuntimeError(err or "Tool execution failed.")
        return {"execution_id": str(audit.id), "tool_id": tool.tool_id, "output": output, "duration_ms": duration_ms}

# Productivity Tool Registry

Safe, permission-controlled productivity tools live in `backend_api/runtime/tool_registry.py` and are exposed via:
- `GET /api/platform/tools`
- `POST /api/platform/tools/{tool_id}/invoke`

All invocations validate input schemas, enforce tenant scoping and permissions, execute with bounded behavior, and persist history in `tool_executions`.

## Safety Boundary
Built-in tools are restricted to harmless productivity utilities (text statistics, bullet extraction, Markdown formatting). Arbitrary shell execution, unrestricted filesystem access, arbitrary network requests, and offensive cybersecurity tools are explicitly excluded.

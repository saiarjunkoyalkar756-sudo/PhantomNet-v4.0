# Agent Studio & Versioning Guide

PhantomNet stores tenant-scoped agent definitions in PostgreSQL (`agent_definitions`, `agent_versions`, `agent_templates`, `agent_conversations`, `agent_messages`).

## Capabilities
- **Create, edit, duplicate, archive** agents at `/agent-management` (`GET/POST/PATCH/DELETE /api/platform/agents`).
- **Version history & restore:** Every edit increments `current_version` and creates a snapshot in `agent_versions`; previous versions can be restored cleanly.
- **Pinned runtime snapshots:** Creating a task with `agent_id` pins the active agent snapshot (`system_instructions`, `model_provider`, `model_name`, `configuration`, `version_number`) into `task.checkpoint["agent_snapshot"]`, so later edits never silently mutate in-flight tasks.
- **Conversations:** Persistent messages with `offset`/`total` pagination, `client_message_id` idempotency, optional `generate_reply`, Stop (`AbortController`), and Retry (`POST /api/platform/conversations/{id}/messages/{message_id}/retry`).
- **Per-agent usage:** `GET /api/platform/agents/{id}/usage` reports real persisted conversation, message, and task counts.

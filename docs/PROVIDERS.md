# Model Providers Guide

Implemented adapters in `backend_api/gateway_service/llm_client.py`:
- **Google Gemini** (`PHANTOMNET_AI_PROVIDER=gemini`, default `gemini-2.5-flash`, requires `PHANTOMNET_AI_API_KEY`)
- **OpenAI** (`PHANTOMNET_AI_PROVIDER=openai`, default `gpt-4o-mini`, requires `PHANTOMNET_AI_API_KEY`)
- **Ollama (Local)** (`PHANTOMNET_AI_PROVIDER=ollama`, default `llama3.2`, uses `PHANTOMNET_OLLAMA_URL`)

## Secret Safety & Error Normalization
- API keys are never returned to the frontend or echoed in logs/errors.
- Errors are normalized into: `not_configured`, `unsupported_provider`, `missing_api_key`, `invalid_credentials` (401/403), `model_unavailable` (404), `rate_limited` (429), `timeout`, `network_error`, `invalid_response`, `provider_error`.
- Token usage is reported **only** when returned by the provider (`usage=None` otherwise).
- **Testing note:** All three adapters and error paths are tested via deterministic unit mocks (`tests/test_studio_phase2.py`); live external API calls require your own configured provider keys.

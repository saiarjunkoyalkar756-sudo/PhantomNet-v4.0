# Real LLM Intelligence Evaluation

- **Status:** **`NOT_OPERATIONALLY_VERIFIED`**
- **Date:** 2026-12-26

## Local Environment Check (Variable Names Only — No Values Inspected or Logged)
| Environment Variable | Status |
|---|---|
| `PHANTOMNET_AI_PROVIDER` | `UNSET` |
| `PHANTOMNET_AI_MODEL` | `UNSET` |
| `PHANTOMNET_AI_BASE_URL` | `UNSET` |
| `PHANTOMNET_AI_API_KEY` | `UNSET` |
| `OPENAI_API_KEY` | `UNSET` |
| `GEMINI_API_KEY` | `UNSET` |
| `PHANTOMNET_ACCOUNT_TOKEN_HMAC_KEY` | `UNSET` |

## Why Marked `NOT_OPERATIONALLY_VERIFIED`
- No real LLM provider credentials are configured in the local offline execution environment.
- Per milestone rules, **no mock LLM response was substituted** for a real model, and no external API keys pasted in chat were called or stored.
- The tunneled VPS dashboard (`http://127.0.0.1:3000/providers`) previously displayed an env-configured `openai_compatible` provider (`deepseek-v4.1-flash:free`, key masked), which was not exercised for benchmark calls from this local offline harness.

## Deterministic Baseline Verified Instead
- `evaluate_v07_independent.py`: `14/14` passed (`synthetic_only: true`).
- `evaluate_v05_suite.py`: `TP=4, FP=0, TN=4, FN=0` (`is_synthetic: true`).

## Unmeasured Metrics (Require Real Configured Provider + Explicit Approval)
- LLM vs. deterministic correctness delta
- Hallucination rate & unsupported claim rate on model-written explanations
- Latency (p50/p95), token consumption, and actual USD cost per investigation
- Multi-run response consistency and contradiction handling

# Agent timing traces

The Reasoning Copilot (`POST /api/v1/control-plane/agent/stream`) emits timing metadata for each run.

## Response fields

- `trace_summary`: roll-up with `total_ms`, `llm_ms`, `tool_ms`, `tool_call_count`, `model`, and `cache` (`agent`, `rag_hs_hits`, `tool_hits`).
- `trace`: full span list (`intent`, `llm`, `tool`, `policy_block`).

SSE events (streaming): `llm_start`, `llm_end`, `trace_summary`, plus existing `tool_*` events.

## Logs

Structured INFO lines: `component=agent-trace` with `trace_id`, `llm_ms`, `tool_ms`, and `agent_cache`.

## Benchmark

```bash
python backend/scripts/benchmark_agent_traces.py --base-url http://127.0.0.1:30801
```

Use `skip_cache=true` on `/agent` for cold runs. Compare `llm_ms` vs `tool_ms` before changing chat models.

## Fast first-query latency

Set `LLM_CHAT_MODEL` (or gateway `llm/chat-model` in SSM) to a fast chat model. Keep a slower model only for offline enrichment if needed.
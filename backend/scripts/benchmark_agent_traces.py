#!/usr/bin/env python3
"""
Golden questions for ReAct agent latency. POSTs with skip_cache=true and prints CSV.

Usage:
  python scripts/benchmark_agent_traces.py --base-url http://127.0.0.1:30801
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import time
import urllib.error
import urllib.request

GOLDEN = [
    "What happens if I increase a customer credit limit by more than 15%?",
    "Which system is the source of truth for customer credit limit?",
    "What workflows are triggered when a new enterprise customer is created?",
    "Who is authorized to override customer credit block?",
    "If I deactivate a customer in Salesforce, what is impacted in Oracle ERP?",
]


def post_agent(base: str, question: str, max_steps: int = 8) -> dict:
    url = f"{base.rstrip('/')}/api/v1/control-plane/agent"
    body = json.dumps({
        "question": question,
        "max_steps": max_steps,
        "skip_cache": True,
    }).encode()
    req = urllib.request.Request(
        url, data=body, headers={"Content-Type": "application/json"}, method="POST",
    )
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=600) as resp:
        data = json.loads(resp.read().decode())
    wall_ms = round((time.perf_counter() - t0) * 1000, 1)
    ts = data.get("trace_summary") or {}
    return {
        "question": question,
        "wall_ms": wall_ms,
        "total_ms": ts.get("total_ms", wall_ms),
        "llm_ms": ts.get("llm_ms", ""),
        "tool_ms": ts.get("tool_ms", ""),
        "steps": data.get("total_steps", ""),
        "tool_calls": ts.get("tool_call_count", ""),
        "model": ts.get("model", ""),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Benchmark agent traces (cold runs)")
    parser.add_argument("--base-url", default="http://127.0.0.1:30801")
    parser.add_argument("--max-steps", type=int, default=8)
    args = parser.parse_args()

    writer = csv.DictWriter(
        sys.stdout,
        fieldnames=["question", "wall_ms", "total_ms", "llm_ms", "tool_ms", "steps", "tool_calls", "model"],
    )
    writer.writeheader()
    for q in GOLDEN:
        try:
            row = post_agent(args.base_url, q, max_steps=args.max_steps)
            writer.writerow(row)
        except urllib.error.HTTPError as e:
            writer.writerow({
                "question": q,
                "wall_ms": f"HTTP_{e.code}",
                "total_ms": "",
                "llm_ms": "",
                "tool_ms": "",
                "steps": "",
                "tool_calls": "",
                "model": "",
            })
        except Exception as e:
            writer.writerow({
                "question": q,
                "wall_ms": f"ERR:{e}",
                "total_ms": "",
                "llm_ms": "",
                "tool_ms": "",
                "steps": "",
                "tool_calls": "",
                "model": "",
            })
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
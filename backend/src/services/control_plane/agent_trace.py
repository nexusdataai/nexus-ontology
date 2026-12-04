"""
Timing trace for ReAct agent runs (LLM vs tools vs cache).
"""

from __future__ import annotations

import hashlib
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


class AgentTrace:
    """In-memory waterfall for one agent question."""

    def __init__(self, question: str, *, agent_cache: str = "miss"):
        self.trace_id = uuid.uuid4().hex[:16]
        self.question_hash = hashlib.sha256(question.strip().lower().encode()).hexdigest()[:16]
        self.started_at = datetime.now(timezone.utc).isoformat()
        self._t0 = time.monotonic()
        self.ended_at: Optional[str] = None
        self.total_ms: float = 0
        self.cache: Dict[str, Any] = {
            "agent": agent_cache,
            "rag_hs_hits": 0,
            "tool_hits": 0,
        }
        self.spans: List[Dict[str, Any]] = []
        self._llm_ms: float = 0
        self._tool_ms: float = 0
        self._other_ms: float = 0
        self.step_count: int = 0
        self.tool_call_count: int = 0
        self.model: Optional[str] = None

    @classmethod
    def for_cache_hit(cls, question: str) -> "AgentTrace":
        tr = cls(question, agent_cache="hit")
        tr.finish()
        return tr

    def note_rag_hs_hit(self) -> None:
        self.cache["rag_hs_hits"] = int(self.cache.get("rag_hs_hits", 0)) + 1

    def note_tool_cache_hit(self) -> None:
        self.cache["tool_hits"] = int(self.cache.get("tool_hits", 0)) + 1

    def add_span(
        self,
        kind: str,
        name: str,
        duration_ms: float,
        *,
        step: Optional[int] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        span = {
            "kind": kind,
            "step": step,
            "name": name,
            "duration_ms": round(duration_ms, 1),
            "metadata": metadata or {},
        }
        self.spans.append(span)
        if kind == "llm":
            self._llm_ms += duration_ms
            if metadata and metadata.get("model"):
                self.model = metadata["model"]
        elif kind == "tool":
            self._tool_ms += duration_ms
            self.tool_call_count += 1
        elif kind in ("intent", "finalize", "policy_block"):
            self._other_ms += duration_ms
        return span

    def finish(self) -> None:
        self.ended_at = datetime.now(timezone.utc).isoformat()
        self.total_ms = round((time.monotonic() - self._t0) * 1000, 1)

    def summary(self) -> Dict[str, Any]:
        total = self.total_ms or round((time.monotonic() - self._t0) * 1000, 1)
        llm = round(self._llm_ms, 1)
        tool = round(self._tool_ms, 1)
        other = round(max(0, total - llm - tool), 1)
        return {
            "trace_id": self.trace_id,
            "total_ms": total,
            "llm_ms": llm,
            "tool_ms": tool,
            "other_ms": other,
            "step_count": self.step_count,
            "tool_call_count": self.tool_call_count,
            "model": self.model,
            "cache": dict(self.cache),
        }

    def to_dict(self) -> Dict[str, Any]:
        return {
            "trace_id": self.trace_id,
            "question_hash": self.question_hash,
            "started_at": self.started_at,
            "ended_at": self.ended_at,
            "total_ms": self.total_ms,
            "cache": dict(self.cache),
            "spans": list(self.spans),
            "summary": self.summary(),
        }
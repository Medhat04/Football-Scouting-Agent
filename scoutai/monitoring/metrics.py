"""Thread-safe in-process request counters and deterministic latency summary."""

from __future__ import annotations

import threading
from collections import Counter
from typing import Any


def percentile(values: list[float], pct: float) -> float | None:
    """Nearest-rank percentile; returns None for an empty sample."""
    if not values:
        return None
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round((pct / 100.0) * (len(ordered) - 1))))
    return round(ordered[index], 2)


class RequestMetrics:
    """Counts requests/errors and keeps deterministic latencies for p95."""

    def __init__(self, max_samples: int = 2000) -> None:
        self._lock = threading.Lock()
        self._max_samples = max_samples
        self._total = 0
        self._errors = 0
        self._by_path: Counter[str] = Counter()
        self._by_status: Counter[int] = Counter()
        self._deterministic_ms: list[float] = []
        self._llm_ms: list[float] = []

    def record(
        self,
        path: str,
        status_code: int,
        duration_ms: float,
        *,
        deterministic: bool = True,
    ) -> None:
        with self._lock:
            self._total += 1
            if status_code >= 400:
                self._errors += 1
            self._by_path[path] += 1
            self._by_status[status_code] += 1
            samples = self._deterministic_ms if deterministic else self._llm_ms
            if len(samples) >= self._max_samples:
                samples.pop(0)
            samples.append(round(float(duration_ms), 2))

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            det = list(self._deterministic_ms)
            llm = list(self._llm_ms)
            return {
                "requests_total": self._total,
                "errors_total": self._errors,
                "by_path": dict(self._by_path),
                "by_status": {str(code): count for code, count in self._by_status.items()},
                "deterministic_latency_ms": {
                    "count": len(det),
                    "p50": percentile(det, 50),
                    "p95": percentile(det, 95),
                },
                "llm_latency_ms": {
                    "count": len(llm),
                    "p50": percentile(llm, 50),
                    "p95": percentile(llm, 95),
                },
                "targets": {"deterministic_p95_ms": 300, "llm_p95_ms": 10000},
            }

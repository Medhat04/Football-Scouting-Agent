"""Lightweight, dependency-free monitoring and evaluation records.

No trained model exists in v1: these helpers track config/data versions,
deterministic endpoint latency and error rates, and drift against the pinned
runtime snapshot.
"""

from scoutai.monitoring.drift import compare_with_snapshot
from scoutai.monitoring.eval import build_eval_record
from scoutai.monitoring.metrics import RequestMetrics

__all__ = ["RequestMetrics", "build_eval_record", "compare_with_snapshot"]

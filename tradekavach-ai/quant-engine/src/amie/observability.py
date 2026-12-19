"""Structured JSON logging and lightweight latency/error telemetry for AMIE."""

from __future__ import annotations

import json
import logging
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from threading import Lock
from typing import Any, Dict, Iterator, List


class JSONLogFormatter(logging.Formatter):
    """Formats log records as single-line structured JSON."""

    def format(self, record: logging.LogRecord) -> str:
        payload: Dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        extra = getattr(record, "structured", None)
        if isinstance(extra, dict):
            payload.update(extra)
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


def get_structured_logger(name: str = "amie") -> logging.Logger:
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(JSONLogFormatter())
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False
    return logger


class TelemetryRegistry:
    """Thread-safe in-memory latency & error counter for engine operations."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._counts: Dict[str, int] = {}
        self._errors: Dict[str, int] = {}
        self._latencies_ms: Dict[str, List[float]] = {}

    @contextmanager
    def track(self, operation: str) -> Iterator[None]:
        start = time.perf_counter()
        try:
            yield
        except Exception:
            with self._lock:
                self._errors[operation] = self._errors.get(operation, 0) + 1
            raise
        finally:
            elapsed_ms = (time.perf_counter() - start) * 1000.0
            with self._lock:
                self._counts[operation] = self._counts.get(operation, 0) + 1
                bucket = self._latencies_ms.setdefault(operation, [])
                bucket.append(elapsed_ms)
                if len(bucket) > 500:
                    del bucket[:-500]

    def snapshot(self) -> Dict[str, Any]:
        with self._lock:
            out: Dict[str, Any] = {}
            for op, count in self._counts.items():
                lats = sorted(self._latencies_ms.get(op, []))
                avg_ms = sum(lats) / len(lats) if lats else 0.0
                p95_ms = lats[min(len(lats) - 1, int(len(lats) * 0.95))] if lats else 0.0
                out[op] = {
                    "count": count,
                    "errors": self._errors.get(op, 0),
                    "avg_ms": round(avg_ms, 3),
                    "p95_ms": round(p95_ms, 3),
                }
            return out

    def reset(self) -> None:
        with self._lock:
            self._counts.clear()
            self._errors.clear()
            self._latencies_ms.clear()


telemetry = TelemetryRegistry()

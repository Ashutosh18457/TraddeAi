"""Regression tests for rate-limiter enforcement, reset isolation, and thread safety (F-05)."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi import HTTPException

from app.core.rate_limit import RateLimiter


def test_rate_limiter_enforces_limit_and_resets():
    rl = RateLimiter()
    rl.reset()
    key = "ip:test-enforcement"

    # First 3 requests succeed
    for _ in range(3):
        rl.check(key, limit=3, window_seconds=60)

    # 4th request MUST be rejected with 429
    with pytest.raises(HTTPException) as exc:
        rl.check(key, limit=3, window_seconds=60)
    assert exc.value.status_code == 429

    # Reset restores clean bucket
    rl.reset(key)
    rl.check(key, limit=3, window_seconds=60)


def test_rate_limiter_independent_keys_isolated():
    rl = RateLimiter()
    rl.reset()

    for _ in range(2):
        rl.check("ip:client-a", limit=2, window_seconds=60)

    # client-a is throttled; client-b is unaffected
    with pytest.raises(HTTPException):
        rl.check("ip:client-a", limit=2, window_seconds=60)
    rl.check("ip:client-b", limit=2, window_seconds=60)


def test_rate_limiter_concurrent_requests():
    rl = RateLimiter()
    rl.reset()
    key = "ip:concurrent-test"
    limit = 5

    def _hit(_: int) -> int:
        try:
            rl.check(key, limit=limit, window_seconds=60)
            return 200
        except HTTPException as exc:
            return exc.status_code

    with ThreadPoolExecutor(max_workers=10) as pool:
        results = list(pool.map(_hit, range(12)))

    assert results.count(200) == limit
    assert results.count(429) == 12 - limit

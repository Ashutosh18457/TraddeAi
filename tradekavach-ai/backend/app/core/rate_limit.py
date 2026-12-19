import time
from collections import defaultdict
from threading import Lock
from fastapi import HTTPException, Request, status

from app.core.config import settings

try:
    import redis
except ImportError:
    redis = None


class RateLimiter:
    """Sliding-window rate limiter backed by Redis with safe in-memory fallback."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._memory_buckets: dict[str, list[float]] = defaultdict(list)
        self._redis = None
        if redis is not None and settings.app_env != "test":
            try:
                client = redis.Redis.from_url(settings.redis_url, decode_responses=True, socket_timeout=1)
                client.ping()
                self._redis = client
            except Exception:
                self._redis = None

    def check(self, key: str, limit: int | None = None, window_seconds: int = 60) -> None:
        max_req = limit or settings.rate_limit_requests_per_minute
        now = time.time()

        if self._redis is not None:
            try:
                pipe = self._redis.pipeline()
                redis_key = f"rl:{key}"
                pipe.zremrangebyscore(redis_key, 0, now - window_seconds)
                pipe.zadd(redis_key, {str(now): now})
                pipe.zcard(redis_key)
                pipe.expire(redis_key, window_seconds)
                _, _, count, _ = pipe.execute()
                if count > max_req:
                    raise HTTPException(
                        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                        detail="Rate limit exceeded. Please wait before retrying.",
                    )
                return
            except HTTPException:
                raise
            except Exception:
                pass

        with self._lock:
            bucket = [ts for ts in self._memory_buckets[key] if ts > now - window_seconds]
            bucket.append(now)
            self._memory_buckets[key] = bucket
            if len(bucket) > max_req:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Rate limit exceeded. Please wait before retrying.",
                )

    def reset(self, key: str | None = None) -> None:
        """Clear in-memory rate-limit buckets (for isolated test suites only)."""
        with self._lock:
            if key is None:
                self._memory_buckets.clear()
            else:
                self._memory_buckets.pop(key, None)


rate_limiter = RateLimiter()


async def rate_limit_dependency(request: Request) -> None:
    client_ip = request.client.host if request.client else "unknown"
    rate_limiter.check(f"ip:{client_ip}")

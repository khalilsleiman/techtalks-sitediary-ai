import hashlib
import math
import time
from collections import deque
from threading import Lock

from fastapi import HTTPException, status

ACCOUNT_LIMIT = 5
IP_LIMIT = 20
WINDOW_SECONDS = 60


class SlidingWindowLimiter:
    """Thread-safe rate limits within this API process."""

    def __init__(self):
        self._attempts: dict[str, deque[float]] = {}
        self._lock = Lock()

    def _remove_expired(self, now: float) -> None:
        cutoff = now - WINDOW_SECONDS

        for key in list(self._attempts):
            attempts = self._attempts[key]

            while attempts and attempts[0] <= cutoff:
                attempts.popleft()

            if not attempts:
                del self._attempts[key]

    def check_limits(self, limits: tuple[tuple[str, int], ...], message: str) -> None:
        with self._lock:
            now = time.monotonic()

            self._remove_expired(now)

            retry_after = 0

            for key, limit in limits:
                attempts = self._attempts.get(key)

                if attempts and len(attempts) >= limit:
                    remaining = math.ceil(WINDOW_SECONDS - (now - attempts[0]))

                    retry_after = max(
                        retry_after,
                        remaining,
                        1,
                    )

            if retry_after:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=message,
                    headers={
                        "Retry-After": str(retry_after),
                    },
                )

            for key, _ in limits:
                self._attempts.setdefault(key, deque()).append(now)

    def reset(self) -> None:
        """Clear rate-limiting state for automated tests."""

        with self._lock:
            self._attempts.clear()


class LoginRateLimiter(SlidingWindowLimiter):
    def check(self, email: str, ip_address: str) -> None:
        normalized = email.strip().casefold()
        account_hash = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
        self.check_limits(
            ((f"account:{account_hash}", ACCOUNT_LIMIT), (f"ip:{ip_address}", IP_LIMIT)),
            "Too many login attempts. Please try again later.",
        )


login_rate_limiter = LoginRateLimiter()
upload_rate_limiter = SlidingWindowLimiter()

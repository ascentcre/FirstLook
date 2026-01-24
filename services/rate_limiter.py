"""
Rate limiter for external API calls (HubSpot, etc.)
Implements token bucket algorithm for rate limiting
"""

import time
import threading
from typing import Optional
import logging

logger = logging.getLogger(__name__)


class RateLimiter:
    """
    Token bucket rate limiter for API calls

    HubSpot API limits: 100 requests per 10 seconds
    We use 90 requests per 10 seconds for safety margin
    """

    def __init__(self, max_requests: int = 90, time_window: float = 10.0):
        """
        Initialize rate limiter

        Args:
            max_requests: Maximum requests allowed in time window
            time_window: Time window in seconds (default 10s for HubSpot)
        """
        self.max_requests = max_requests
        self.time_window = time_window
        self.tokens = max_requests
        self.last_update = time.time()
        self.lock = threading.Lock()

        logger.info(
            f"Rate limiter initialized: {max_requests} requests per {time_window}s"
        )

    def _refill_tokens(self):
        """Refill tokens based on elapsed time"""
        now = time.time()
        elapsed = now - self.last_update

        # Calculate tokens to add based on elapsed time
        tokens_to_add = (elapsed / self.time_window) * self.max_requests
        self.tokens = min(self.max_requests, self.tokens + tokens_to_add)
        self.last_update = now

    def acquire(self, tokens: int = 1, timeout: Optional[float] = None) -> bool:
        """
        Acquire tokens before making API call

        Args:
            tokens: Number of tokens to acquire (default 1 for single request)
            timeout: Maximum seconds to wait (None = wait indefinitely)

        Returns:
            True if tokens acquired, False if timeout reached
        """
        start_time = time.time()

        with self.lock:
            while True:
                self._refill_tokens()

                if self.tokens >= tokens:
                    self.tokens -= tokens
                    return True

                # Check timeout
                if timeout is not None:
                    elapsed = time.time() - start_time
                    if elapsed >= timeout:
                        logger.warning(
                            f"Rate limit timeout after {elapsed:.2f}s "
                            f"(needed {tokens} tokens, have {self.tokens:.2f})"
                        )
                        return False

                # Calculate wait time until next token available
                tokens_needed = tokens - self.tokens
                wait_time = (tokens_needed / self.max_requests) * self.time_window

                # Release lock during sleep
                self.lock.release()
                try:
                    time.sleep(min(wait_time, 0.1))  # Sleep in small increments
                finally:
                    self.lock.acquire()

    def wait_if_needed(self, tokens: int = 1):
        """
        Wait if needed to acquire tokens (blocking)

        Args:
            tokens: Number of tokens to acquire
        """
        self.acquire(tokens=tokens, timeout=None)

    def get_current_rate(self) -> float:
        """
        Get current request rate (requests per second)

        Returns:
            Current rate in requests/second
        """
        with self.lock:
            self._refill_tokens()
            return (self.tokens / self.max_requests) * (self.max_requests / self.time_window)

    def get_available_tokens(self) -> float:
        """
        Get number of available tokens

        Returns:
            Number of tokens available
        """
        with self.lock:
            self._refill_tokens()
            return self.tokens

    def reset(self):
        """Reset rate limiter to full capacity"""
        with self.lock:
            self.tokens = self.max_requests
            self.last_update = time.time()
            logger.info("Rate limiter reset")


# Global HubSpot rate limiter instance
# HubSpot API: 100 requests per 10 seconds, use 90 for safety
hubspot_rate_limiter = RateLimiter(max_requests=90, time_window=10.0)

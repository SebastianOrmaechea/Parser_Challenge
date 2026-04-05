"""
Exponential backoff decorator for handling transient API errors (e.g. HTTP 429).

Usage:
    @exponential_backoff(max_retries=5, base_delay=1.0, max_delay=60.0)
    def my_api_call():
        ...
"""
from __future__ import annotations

import functools
import logging
import random
import time
from typing import Callable, Iterable, Type

logger = logging.getLogger(__name__)

# Exceptions that indicate a rate-limit or transient error worth retrying
_DEFAULT_RETRYABLE: tuple[Type[Exception], ...] = (
    # google.api_core.exceptions.ResourceExhausted → HTTP 429
    # We import lazily so the module is usable even without google-cloud installed
)


def exponential_backoff(
    max_retries:       int                          = 5,
    base_delay:        float                        = 1.0,
    max_delay:         float                        = 60.0,
    jitter:            bool                         = True,
    retryable_exc:     Iterable[Type[Exception]]    = (),
) -> Callable:
    """
    Decorator that retries the wrapped function with exponential backoff.

    Parameters
    ----------
    max_retries:   Maximum number of retry attempts (not counting first call).
    base_delay:    Initial wait time in seconds.
    max_delay:     Cap on wait time in seconds.
    jitter:        Add random jitter to avoid thundering herd.
    retryable_exc: Additional exception types to treat as retryable.
                   google.api_core.exceptions.ResourceExhausted and
                   google.api_core.exceptions.ServiceUnavailable are always
                   included if google-cloud is installed.
    """
    def decorator(fn: Callable) -> Callable:
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            retryable = _build_retryable(retryable_exc)
            last_exc: Exception | None = None

            for attempt in range(max_retries + 1):
                try:
                    return fn(*args, **kwargs)
                except Exception as exc:
                    if not isinstance(exc, retryable):
                        raise  # non-retryable → propagate immediately

                    last_exc = exc
                    if attempt == max_retries:
                        break

                    delay = min(base_delay * (2 ** attempt), max_delay)
                    if jitter:
                        delay *= (0.5 + random.random())  # ±50 %

                    logger.warning(
                        "Retryable error on attempt %d/%d: %s. Retrying in %.2fs…",
                        attempt + 1, max_retries, exc, delay,
                    )
                    time.sleep(delay)

            raise RuntimeError(
                f"Max retries ({max_retries}) exceeded. Last error: {last_exc}"
            ) from last_exc

        return wrapper
    return decorator


def _build_retryable(extra: Iterable[Type[Exception]]) -> tuple[Type[Exception], ...]:
    """Collect the full set of retryable exception classes."""
    base: list[Type[Exception]] = list(extra)
    try:
        from google.api_core import exceptions as gexc
        base += [gexc.ResourceExhausted, gexc.ServiceUnavailable, gexc.DeadlineExceeded]
    except ImportError:
        pass
    # Always retry on plain connection errors
    base += [ConnectionError, TimeoutError]
    return tuple(base) if base else (Exception,)

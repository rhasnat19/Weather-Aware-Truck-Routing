"""Outbound HTTP for the adapters: a lazy client each, one retry, one log line per attempt."""

import functools
import json
import logging
import random
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import httpx
from django.conf import settings

from apps.routing.exceptions import (
    ProviderBadResponseError,
    ProviderTimeoutError,
    ProviderUnavailableError,
)

logger = logging.getLogger(__name__)

type Sleep = Callable[[float], None]
type QueryParams = Mapping[str, str | Sequence[str]]

MAX_ATTEMPTS = 2
RETRY_PAUSE_S = (0.2, 0.6)
# A retry only fits the plan's 20 s outbound budget when the first attempt failed fast.
RETRY_ONLY_WITHIN_S = 5.0
# Each call ends by then, both attempts included, inside the 20 s plan budget; routing reads to it.
MAX_CALL_S = 15.0
# Attempts run on these threads, so a call can stop waiting even while a read is stalled.
ATTEMPT_WORKERS = 32
UNAVAILABLE_STATUSES = frozenset({403, 408, 429})

CONNECT_ERROR = "connect_error"
# The provider took too long: a read timed out, or a started attempt reached the call's end.
TIMEOUT = "timeout"
TOO_SLOW = "too_slow"
# Our side ran out of room or time before or while sending; the provider was not slow.
NOT_STARTED = "not_started"
POOL_TIMEOUT = "pool_timeout"
WRITE_TIMEOUT = "write_timeout"
TRANSPORT_ERROR = "transport_error"
TOO_LARGE = "too_large"


@dataclass(frozen=True, slots=True)
class Reply:
    status: int
    # Parsed JSON, or None when the body was not JSON.
    body: object


@dataclass(frozen=True, slots=True)
class _Attempt:
    status: int | None
    body: bytes
    failure: str | None
    # The exception's type name only: a transport's message may quote the keyed URL.
    error: str


class LazyClient:
    """Builds one httpx.Client on first use, shared safely across threads."""

    def __init__(self, transport_factory: Callable[[], httpx.BaseTransport]) -> None:
        self._transport_factory = transport_factory
        self._client: httpx.Client | None = None
        self._lock = threading.Lock()

    def get(self) -> httpx.Client:
        with self._lock:
            if self._client is None:
                timeout = httpx.Timeout(
                    settings.PROVIDER_READ_TIMEOUT_S, connect=settings.PROVIDER_CONNECT_TIMEOUT_S
                )
                self._client = httpx.Client(
                    transport=self._transport_factory(),
                    timeout=timeout,
                    follow_redirects=False,
                    headers={"Accept": "application/json"},
                )
            return self._client


def default_transport() -> httpx.BaseTransport:
    return httpx.HTTPTransport(verify=True)


def is_unavailable_status(status: int) -> bool:
    return status in UNAVAILABLE_STATUSES or status >= 500


def _is_retryable_status(status: int) -> bool:
    return status == 429 or status >= 500


def fetch_json(
    client: httpx.Client,
    url: str,
    *,
    params: QueryParams,
    provider: str,
    operation: str,
    sleep: Sleep,
    max_bytes: int,
    read_timeout_s: float | None = None,
) -> Reply:
    """GET with one retry on 429, 5xx or a connect failure; never lets a transport error out."""
    call_ends = time.monotonic() + MAX_CALL_S
    attempt = 1
    while True:
        started = time.monotonic()
        result = _attempt_until(client, url, params, call_ends, max_bytes, read_timeout_s)
        elapsed = time.monotonic() - started

        retryable = result.failure == CONNECT_ERROR or (
            result.failure is None
            and result.status is not None
            and _is_retryable_status(result.status)
        )
        will_retry = (
            retryable
            and attempt < MAX_ATTEMPTS
            and elapsed < RETRY_ONLY_WITHIN_S
            and time.monotonic() + RETRY_PAUSE_S[1] < call_ends
        )
        ok = result.failure is None and result.status == 200
        logger.log(
            logging.INFO if ok else logging.WARNING,
            "provider=%s op=%s attempt=%d outcome=%s error=%s elapsed=%.2fs retry=%s",
            provider,
            operation,
            attempt,
            result.failure or str(result.status),
            result.error or "-",
            elapsed,
            "yes" if will_retry else "no",
        )
        if will_retry:
            sleep(random.uniform(*RETRY_PAUSE_S))
            attempt += 1
            continue
        if result.failure == TOO_LARGE:
            raise ProviderBadResponseError(f"{provider} {operation}: {TOO_LARGE}")
        if result.failure in (TIMEOUT, TOO_SLOW):
            raise ProviderTimeoutError(f"{provider} {operation}: {result.failure}")
        if result.failure is not None or result.status is None:
            raise ProviderUnavailableError(f"{provider} {operation}: {result.failure}")
        return Reply(status=result.status, body=_json_or_none(result.body))


@functools.cache
def _attempt_pool() -> ThreadPoolExecutor:
    return ThreadPoolExecutor(max_workers=ATTEMPT_WORKERS, thread_name_prefix="provider-http")


def _attempt_until(
    client: httpx.Client,
    url: str,
    params: QueryParams,
    call_ends: float,
    max_bytes: int,
    read_timeout_s: float | None,
) -> _Attempt:
    """The attempt's result, or a failure at the call's end; a late one stops at its next chunk."""
    future = _attempt_pool().submit(
        _attempt, client, url, params, call_ends, max_bytes, read_timeout_s
    )
    try:
        return future.result(timeout=max(0.0, call_ends - time.monotonic()))
    except TimeoutError:
        # Cancelled means it was still queued: the provider was never asked.
        if future.cancel():
            return _Attempt(status=None, body=b"", failure=NOT_STARTED, error="")
    if future.done():
        return future.result()
    return _Attempt(status=None, body=b"", failure=TOO_SLOW, error="")


def _attempt(
    client: httpx.Client,
    url: str,
    params: QueryParams,
    call_ends: float,
    max_bytes: int,
    read_timeout_s: float | None,
) -> _Attempt:
    """One streamed request; every exception becomes a failure name, none is re-raised."""
    remaining = call_ends - time.monotonic()
    if remaining <= 0:
        return _Attempt(status=None, body=b"", failure=NOT_STARTED, error="")
    read_s = settings.PROVIDER_READ_TIMEOUT_S if read_timeout_s is None else read_timeout_s
    timeout = httpx.Timeout(
        min(read_s, remaining),
        connect=min(settings.PROVIDER_CONNECT_TIMEOUT_S, remaining),
    )
    status: int | None = None
    body = b""
    failure: str | None = None
    error = ""
    try:
        with client.stream("GET", url, params=params, timeout=timeout) as response:
            status = response.status_code
            body, failure = _read_capped(response, call_ends, max_bytes)
    except (httpx.ConnectError, httpx.ConnectTimeout) as err:
        failure, error = CONNECT_ERROR, type(err).__name__
    except httpx.ReadTimeout as err:
        failure, error = TIMEOUT, type(err).__name__
    except httpx.PoolTimeout as err:
        failure, error = POOL_TIMEOUT, type(err).__name__
    except httpx.WriteTimeout as err:
        failure, error = WRITE_TIMEOUT, type(err).__name__
    except Exception as err:
        # Other httpx errors, and anything a transport raises; only the type name is kept.
        failure, error = TRANSPORT_ERROR, type(err).__name__
    return _Attempt(status=status, body=body, failure=failure, error=error)


def _read_capped(
    response: httpx.Response, call_ends: float, max_bytes: int
) -> tuple[bytes, str | None]:
    """The decoded body, or a failure once it passes the size cap or the call's end."""
    chunks: list[bytes] = []
    size = 0
    for chunk in response.iter_bytes():
        size += len(chunk)
        if size > max_bytes:
            return b"", TOO_LARGE
        if time.monotonic() > call_ends:
            return b"", TOO_SLOW
        chunks.append(chunk)
    return b"".join(chunks), None


def _json_or_none(body: bytes) -> object:
    try:
        parsed: object = json.loads(body)
    except (ValueError, RecursionError):
        return None
    return parsed


def log_bad_reply(provider: str, operation: str, detail: str) -> None:
    """One line naming the failed check; never the reply itself."""
    logger.warning("provider=%s op=%s outcome=bad_response check=%s", provider, operation, detail)

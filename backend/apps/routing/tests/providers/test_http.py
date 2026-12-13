import gzip
import json
import ssl
import time
from collections.abc import Iterator

import httpx
import pytest
from pytest_django import Settings

from apps.routing.exceptions import (
    ProviderBadResponseError,
    ProviderTimeoutError,
    ProviderUnavailableError,
)
from apps.routing.providers import http as provider_http
from apps.routing.providers.http import LazyClient, Reply, default_transport, fetch_json
from apps.routing.tests.providers.doubles import (
    BlockingProvider,
    BusyPool,
    ScriptedProvider,
    SleepRecorder,
    raw_reply,
)

SENTINEL = "sentinel-key-do-not-log"


def _fetch(provider: ScriptedProvider, max_bytes: int = 1_000_000) -> Reply:
    client = LazyClient(lambda: provider.transport).get()
    return fetch_json(
        client,
        "https://api.example.test/data",
        params={"q": "x"},
        provider="test",
        operation="fetch",
        sleep=SleepRecorder(),
        max_bytes=max_bytes,
    )


class Drip(httpx.SyncByteStream):
    """A body sent one byte at a time, as a stalling server would."""

    def __iter__(self) -> Iterator[bytes]:
        for _ in range(200):
            time.sleep(0.02)
            yield b"0"


def _json_of_length(size: int) -> bytes:
    return b'"' + b"a" * (size - 2) + b'"'


# Size cap


@pytest.mark.parametrize(
    ("size", "accepted"), [(1000, True), (1001, False)], ids=["at-cap", "over"]
)
def test_the_reply_size_cap_is_inclusive(size: int, accepted: bool) -> None:
    provider = ScriptedProvider(httpx.Response(200, content=_json_of_length(size)))

    if accepted:
        assert _fetch(provider, max_bytes=1000).body == "a" * (size - 2)
    else:
        with pytest.raises(ProviderBadResponseError, match="too_large"):
            _fetch(provider, max_bytes=1000)
    assert len(provider.requests) == 1


def test_the_cap_counts_decoded_bytes_of_a_compressed_reply() -> None:
    bomb = gzip.compress(b"0" * 2_000_000)
    assert len(bomb) < 1_000_000
    provider = ScriptedProvider(
        httpx.Response(200, content=bomb, headers={"Content-Encoding": "gzip"})
    )

    with pytest.raises(ProviderBadResponseError, match="too_large"):
        _fetch(provider, max_bytes=1_000_000)


def test_a_compressed_reply_under_the_cap_is_read() -> None:
    body = gzip.compress(json.dumps({"results": [1, 2, 3]}).encode())
    provider = ScriptedProvider(
        httpx.Response(200, content=body, headers={"Content-Encoding": "gzip"})
    )

    assert _fetch(provider) == Reply(status=200, body={"results": [1, 2, 3]})


def test_the_call_limit_is_15_s() -> None:
    assert provider_http.MAX_CALL_S == 15.0


# Total time per call


def test_a_dripping_reply_is_cut_at_the_call_time_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(provider_http, "MAX_CALL_S", 0.3)
    provider = ScriptedProvider(httpx.Response(200, stream=Drip()))
    started = time.monotonic()

    with pytest.raises(ProviderUnavailableError, match="too_slow"):
        _fetch(provider)

    assert time.monotonic() - started < 1.5
    assert len(provider.requests) == 1


class Stall(httpx.SyncByteStream):
    """One chunk, then a read that blocks well past the call's end."""

    def __iter__(self) -> Iterator[bytes]:
        yield b"["
        time.sleep(2.0)
        yield b"]"


def test_a_read_stalled_past_the_call_time_limit_is_abandoned_at_the_limit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(provider_http, "MAX_CALL_S", 0.3)
    provider = ScriptedProvider(httpx.Response(200, stream=Stall()))
    started = time.monotonic()

    with pytest.raises(ProviderUnavailableError, match="too_slow"):
        _fetch(provider)

    assert time.monotonic() - started < 1.0


class CountingDrip(httpx.SyncByteStream):
    def __init__(self) -> None:
        self.sent = 0

    def __iter__(self) -> Iterator[bytes]:
        for _ in range(200):
            time.sleep(0.02)
            self.sent += 1
            yield b"0"


def test_an_abandoned_attempt_stops_reading_at_its_next_chunk(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(provider_http, "MAX_CALL_S", 0.3)
    stream = CountingDrip()

    with pytest.raises(ProviderUnavailableError, match="too_slow"):
        _fetch(ScriptedProvider(httpx.Response(200, stream=stream)))
    time.sleep(0.3)
    read_by_then = stream.sent
    time.sleep(0.3)

    assert stream.sent == read_by_then < 200


def test_no_retry_when_the_time_left_cannot_fit_the_pause(monkeypatch: pytest.MonkeyPatch) -> None:
    # The 503 comes back after 0.2 s of a 0.5 s call, leaving less than the 0.6 s longest pause.
    monkeypatch.setattr(provider_http, "MAX_CALL_S", 0.5)
    calls: list[httpx.Request] = []

    def slow_503(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        time.sleep(0.2)
        return httpx.Response(503)

    client = LazyClient(lambda: httpx.MockTransport(slow_503)).get()

    reply = fetch_json(
        client,
        "https://api.example.test/",
        params={},
        provider="t",
        operation="o",
        sleep=SleepRecorder(),
        max_bytes=1_000_000,
    )

    assert reply.status == 503
    assert len(calls) == 1


def test_an_attempt_waits_3_s_to_connect_and_10_s_for_each_read() -> None:
    provider = ScriptedProvider(raw_reply(200, "{}"))

    _fetch(provider)

    timeouts = provider.last.extensions["timeout"]
    assert (timeouts["connect"], timeouts["read"]) == (3.0, 10.0)


def test_each_attempt_waits_no_longer_than_the_time_left(
    monkeypatch: pytest.MonkeyPatch, settings: Settings
) -> None:
    monkeypatch.setattr(provider_http, "MAX_CALL_S", 2.0)
    provider = ScriptedProvider(raw_reply(200, "{}"))

    _fetch(provider)

    timeouts = provider.last.extensions["timeout"]
    assert 0 < timeouts["read"] <= 2.0
    assert 0 < timeouts["connect"] <= min(2.0, settings.PROVIDER_CONNECT_TIMEOUT_S)


# Errors that are not httpx's own


def test_any_other_transport_exception_is_unavailable_and_logged_by_type_only(
    caplog: pytest.LogCaptureFixture,
) -> None:
    provider = ScriptedProvider(RuntimeError(f"GET https://api.example.test/?key={SENTINEL}"))

    with pytest.raises(ProviderUnavailableError, match="transport_error") as caught:
        _fetch(provider)

    assert "error=RuntimeError" in caplog.text
    assert SENTINEL not in caplog.text
    assert caught.value.__context__ is None
    assert caught.value.__cause__ is None
    assert len(provider.requests) == 1


# Redirects and TLS


def test_redirects_are_not_followed() -> None:
    provider = ScriptedProvider(
        httpx.Response(302, headers={"Location": "https://elsewhere.example.test/"})
    )
    client = LazyClient(lambda: provider.transport).get()

    reply = fetch_json(
        client,
        "https://api.example.test/",
        params={},
        provider="t",
        operation="o",
        sleep=SleepRecorder(),
        max_bytes=1_000_000,
    )

    assert client.follow_redirects is False
    assert reply.status == 302
    assert [r.url.host for r in provider.requests] == ["api.example.test"]


def test_tls_certificates_and_host_names_are_verified() -> None:
    transport = default_transport()
    assert isinstance(transport, httpx.HTTPTransport)

    context = transport._pool._ssl_context

    assert context is not None
    assert context.verify_mode == ssl.CERT_REQUIRED
    assert context.check_hostname is True


# Which outcomes mean the provider itself was too slow


def test_a_started_attempt_that_reaches_the_call_limit_is_a_timeout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(provider_http, "MAX_CALL_S", 0.2)
    blocking = BlockingProvider()
    client = LazyClient(lambda: blocking.transport).get()

    try:
        with pytest.raises(ProviderTimeoutError, match="too_slow"):
            fetch_json(
                client,
                "https://api.example.test/",
                params={},
                provider="t",
                operation="o",
                sleep=SleepRecorder(),
                max_bytes=1_000,
            )
    finally:
        blocking.release.set()

    assert len(blocking.requests) == 1


def test_an_attempt_that_never_left_the_queue_is_unavailable_not_a_timeout(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    busy = BusyPool()
    monkeypatch.setattr(provider_http, "_attempt_pool", lambda: busy.pool)
    monkeypatch.setattr(provider_http, "MAX_CALL_S", 0.05)
    provider = ScriptedProvider()

    try:
        with pytest.raises(ProviderUnavailableError, match="not_started") as caught:
            _fetch(provider)
    finally:
        busy.close()

    assert not isinstance(caught.value, ProviderTimeoutError)
    assert provider.requests == []
    assert "outcome=not_started" in caplog.text


@pytest.mark.parametrize(
    ("failure", "outcome"),
    [
        (httpx.PoolTimeout("no free connection"), "pool_timeout"),
        (httpx.WriteTimeout("slow send"), "write_timeout"),
    ],
    ids=["pool-timeout", "write-timeout"],
)
def test_pool_and_write_timeouts_are_unavailable_not_a_timeout(
    caplog: pytest.LogCaptureFixture, failure: Exception, outcome: str
) -> None:
    provider = ScriptedProvider(failure)

    with pytest.raises(ProviderUnavailableError, match=outcome) as caught:
        _fetch(provider)

    assert not isinstance(caught.value, ProviderTimeoutError)
    assert len(provider.requests) == 1
    assert f"outcome={outcome}" in caplog.text


def test_an_attempt_that_starts_after_the_call_has_ended_asks_nothing() -> None:
    provider = ScriptedProvider()
    client = LazyClient(lambda: provider.transport).get()

    result = provider_http._attempt(
        client, "https://api.example.test/", {}, time.monotonic() - 1, 1_000, None
    )

    assert result.failure == provider_http.NOT_STARTED
    assert provider.requests == []


def test_a_read_timeout_is_a_timeout() -> None:
    with pytest.raises(ProviderTimeoutError, match="timeout"):
        _fetch(ScriptedProvider(httpx.ReadTimeout("no answer")))


class _FinishedAsTheLimitPassed:
    """A future that times out on the first wait, cannot be cancelled, and has in fact finished."""

    def __init__(self, attempt: object) -> None:
        self.attempt = attempt
        self.waits = 0

    def result(self, timeout: float | None = None) -> object:
        self.waits += 1
        if self.waits == 1:
            raise TimeoutError
        return self.attempt

    def cancel(self) -> bool:
        return False

    def done(self) -> bool:
        return True


class _StubPool:
    def __init__(self, future: _FinishedAsTheLimitPassed) -> None:
        self.future = future

    def submit(self, *args: object) -> _FinishedAsTheLimitPassed:
        return self.future


def test_an_attempt_that_finished_as_the_limit_passed_keeps_its_real_result(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    finished = provider_http._Attempt(status=200, body=b'{"ok": true}', failure=None, error="")
    future = _FinishedAsTheLimitPassed(finished)
    monkeypatch.setattr(provider_http, "_attempt_pool", lambda: _StubPool(future))

    reply = _fetch(ScriptedProvider())

    assert reply == Reply(status=200, body={"ok": True})
    assert future.waits == 2

import json
import threading
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures"

type Scripted = httpx.Response | Exception


def fixture_text(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def fixture_json(name: str) -> object:
    loaded: object = json.loads(fixture_text(name))
    return loaded


def json_reply(status: int, body: object) -> httpx.Response:
    return raw_reply(status, json.dumps(body))


def raw_reply(status: int, text: str) -> httpx.Response:
    return httpx.Response(
        status, content=text.encode(), headers={"Content-Type": "application/json"}
    )


class ScriptedProvider:
    """A MockTransport handler: replays scripted replies or errors in order and records requests."""

    def __init__(self, *script: Scripted) -> None:
        self._script = list(script)
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if not self._script:
            raise AssertionError("more requests than scripted replies")
        step = self._script.pop(0)
        if isinstance(step, Exception):
            raise step
        return step

    @property
    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self)

    @property
    def last(self) -> httpx.Request:
        return self.requests[-1]


class SleepRecorder:
    def __init__(self) -> None:
        self.pauses: list[float] = []

    def __call__(self, seconds: float) -> None:
        self.pauses.append(seconds)


def param_names(request: httpx.Request) -> set[str]:
    return set(request.url.params.keys())


def path_without_query(request: httpx.Request) -> bytes:
    return request.url.raw_path.split(b"?", 1)[0]


def query_values(request: httpx.Request, name: str) -> Sequence[str]:
    return request.url.params.get_list(name)


class BlockingProvider:
    """A transport handler that holds every request until released: an attempt that started."""

    def __init__(self) -> None:
        self.release = threading.Event()
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        self.release.wait(2.0)
        return httpx.Response(200, content=b"{}")

    @property
    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self)


class BusyPool:
    """An attempt pool whose only worker is busy until released, so new attempts stay queued."""

    def __init__(self) -> None:
        self.release = threading.Event()
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.pool.submit(self.release.wait, 2.0)

    def close(self) -> None:
        self.release.set()
        self.pool.shutdown(wait=True)

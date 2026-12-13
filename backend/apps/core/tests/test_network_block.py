import socket
from collections.abc import Callable

import httpx
import pytest


def _raw_socket_connect() -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.connect(("127.0.0.1", 9))


@pytest.mark.parametrize(
    "attempt",
    [
        _raw_socket_connect,
        lambda: socket.create_connection(("127.0.0.1", 9), timeout=1),
        lambda: httpx.get("http://127.0.0.1:9/", timeout=1),
    ],
    ids=["socket-connect", "create-connection", "httpx"],
)
def test_outbound_connections_are_blocked(attempt: Callable[[], object]) -> None:
    with pytest.raises(RuntimeError, match="Network access is blocked in tests"):
        attempt()

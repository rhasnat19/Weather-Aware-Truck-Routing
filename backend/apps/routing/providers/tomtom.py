"""TomTom plumbing shared by routing and search; the key is added as the bytes leave."""

import functools

import httpx
from django.conf import settings
from django.views.decorators.debug import sensitive_variables

from apps.routing.domain.plan import Attribution
from apps.routing.providers.http import LazyClient, default_transport

TOMTOM_HOST = "api.tomtom.com"
TOMTOM_ATTRIBUTION = Attribution(label="Routes and places © TomTom", url="https://www.tomtom.com/")


def tomtom_key_configured() -> bool:
    return bool(settings.TOMTOM_API_KEY)


def tomtom_client(transport: httpx.BaseTransport | None) -> LazyClient:
    """The process-wide TomTom client, or a separate one around a test transport."""
    if transport is None:
        return _shared_tomtom_client()
    return LazyClient(lambda: KeyTransport(transport))


@functools.cache
def _shared_tomtom_client() -> LazyClient:
    return LazyClient(lambda: KeyTransport(default_transport()))


class KeyTransport(httpx.BaseTransport):
    """Adds the key per request, for the TomTom host only; httpx's own objects never hold it."""

    def __init__(self, inner: httpx.BaseTransport) -> None:
        self._inner = inner

    @sensitive_variables("key", "keyed")
    def handle_request(self, request: httpx.Request) -> httpx.Response:
        url = request.url
        # httpx reports the default port as None, so 443 written out also passes.
        if url.scheme != "https" or url.host != TOMTOM_HOST or url.port is not None or url.userinfo:
            raise httpx.InvalidURL("refusing to send the TomTom key to another host")
        key = settings.TOMTOM_API_KEY
        keyed = httpx.Request(
            request.method,
            request.url.copy_set_param("key", key),
            headers=request.headers,
            stream=request.stream,
            extensions=request.extensions,
        )
        return self._inner.handle_request(keyed)

    def close(self) -> None:
        self._inner.close()

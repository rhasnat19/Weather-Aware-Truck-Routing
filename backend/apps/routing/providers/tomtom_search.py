# Docs, checked 2026-12-13: https://docs.tomtom.com/search-api/documentation/search-service/fuzzy-search
"""TomTom Fuzzy Search in the US, Canada and Mexico; never cached or stored (terms, 11.4)."""

import logging
import time
import unicodedata
from urllib.parse import quote

import httpx

from apps.routing.domain.places import MAX_PLACE_SUGGESTIONS, PlaceSuggestion
from apps.routing.exceptions import (
    ProviderBadResponseError,
    ProviderPayloadError,
    ProviderUnavailableError,
)
from apps.routing.providers.http import (
    QueryParams,
    Reply,
    Sleep,
    fetch_json,
    is_unavailable_status,
    log_bad_reply,
)
from apps.routing.providers.payload import list_at, mapping_at, number_or_none, str_or_empty
from apps.routing.providers.tomtom import TOMTOM_HOST, tomtom_client, tomtom_key_configured

logger = logging.getLogger(__name__)

PROVIDER = "tomtom"
OPERATION = "search"
SEARCH_URL_PREFIX = f"https://{TOMTOM_HOST}/search/2/search/"
SEARCH_URL_SUFFIX = ".json"
MIN_TEXT_LENGTH = 3
MAX_TEXT_LENGTH = 80
MAX_LABEL_LENGTH = 200
# Decoded bytes; five results measure about 2.5 KiB.
MAX_REPLY_BYTES = 1024 * 1024
DROPPED_CATEGORIES = frozenset({"Cc", "Cf", "Cs", "Co", "Cn"})
SEARCH_PARAMS: QueryParams = {
    "countrySet": "US,CA,MX",
    # Geographies, point addresses, address ranges and streets; no POIs.
    "idxSet": "Geo,PAD,Addr,Str",
    "typeahead": "true",
    "language": "en-US",
}


class TomTomPlaceSearch:
    def __init__(
        self, *, transport: httpx.BaseTransport | None = None, sleep: Sleep = time.sleep
    ) -> None:
        self._client = tomtom_client(transport)
        self._sleep = sleep

    def search(self, *, text: str, limit: int) -> tuple[PlaceSuggestion, ...]:
        if not 1 <= limit <= MAX_PLACE_SUGGESTIONS:
            raise ValueError("limit must be between 1 and 5")
        url = search_url(text)
        if not tomtom_key_configured():
            logger.warning("provider=%s op=%s outcome=no_key", PROVIDER, OPERATION)
            raise ProviderUnavailableError("tomtom search: no key configured")
        reply = fetch_json(
            self._client.get(),
            url,
            params={**SEARCH_PARAMS, "limit": str(limit)},
            provider=PROVIDER,
            operation=OPERATION,
            sleep=self._sleep,
            max_bytes=MAX_REPLY_BYTES,
        )
        return _suggestions_from_reply(reply, limit)


def search_url(text: str) -> str:
    """The text as one fully escaped path segment; raises ValueError without echoing it."""
    query = text.strip()
    if not MIN_TEXT_LENGTH <= len(query) <= MAX_TEXT_LENGTH:
        raise ValueError("search text must be 3 to 80 characters")
    if any(unicodedata.category(ch) == "Cc" for ch in query):
        raise ValueError("search text must not contain control characters")
    return SEARCH_URL_PREFIX + encode_query(query) + SEARCH_URL_SUFFIX


def encode_query(query: str) -> str:
    # Slashes become spaces, then nothing is left unescaped but unreserved characters.
    return quote(query.replace("/", " "), safe="")


def parse_suggestions(body: object, limit: int) -> tuple[PlaceSuggestion, ...]:
    results = list_at(mapping_at(body, "body").get("results"), "results")
    suggestions: list[PlaceSuggestion] = []
    seen: set[str] = set()
    for value in results:
        suggestion = _suggestion(value)
        if suggestion is None or suggestion.label in seen:
            continue
        seen.add(suggestion.label)
        suggestions.append(suggestion)
        if len(suggestions) == limit:
            break
    return tuple(suggestions)


def _suggestions_from_reply(reply: Reply, limit: int) -> tuple[PlaceSuggestion, ...]:
    if reply.status == 200:
        try:
            return parse_suggestions(reply.body, limit)
        except ProviderPayloadError as err:
            log_bad_reply(PROVIDER, OPERATION, err.path)
            raise
    if is_unavailable_status(reply.status):
        raise ProviderUnavailableError(f"tomtom search: status {reply.status}")
    log_bad_reply(PROVIDER, OPERATION, f"status {reply.status}")
    raise ProviderBadResponseError(f"tomtom search: status {reply.status}")


def _suggestion(value: object) -> PlaceSuggestion | None:
    """One result, or None when it lacks a usable label or position (skipped, not fatal)."""
    if not isinstance(value, dict):
        return None
    position = value.get("position")
    address = value.get("address")
    if not isinstance(position, dict) or not isinstance(address, dict):
        return None
    lat = number_or_none(position.get("lat"))
    lon = number_or_none(position.get("lon"))
    if lat is None or lon is None or not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return None
    label = _label(
        str_or_empty(address.get("freeformAddress")), str_or_empty(address.get("country"))
    )
    return PlaceSuggestion(label=label, lat=lat, lon=lon) if label else None


def _label(freeform: str, country: str) -> str:
    """The provider's address line plus the country, as in Dallas, TX, United States."""
    line, nation = _clean(freeform), _clean(country)
    if not line:
        return ""
    label = line if not nation or line == nation else f"{line}, {nation}"
    return label[:MAX_LABEL_LENGTH]


def _clean(text: str) -> str:
    # Whitespace becomes a space; control, format (bidi), surrogate, private and unassigned go.
    kept = "".join(
        " " if ch.isspace() else ch
        for ch in text
        if ch.isspace() or unicodedata.category(ch) not in DROPPED_CATEGORIES
    )
    return " ".join(kept.split())

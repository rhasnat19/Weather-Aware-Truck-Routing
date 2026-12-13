import copy

import httpx
import pytest
from pytest_django import Settings

from apps.routing.domain.places import PlaceSuggestion
from apps.routing.exceptions import ProviderBadResponseError, ProviderUnavailableError
from apps.routing.providers.tomtom_search import TomTomPlaceSearch, encode_query
from apps.routing.tests.providers.doubles import (
    ScriptedProvider,
    SleepRecorder,
    fixture_json,
    fixture_text,
    json_reply,
    param_names,
    path_without_query,
    raw_reply,
)

DALLAS = "tomtom/search_dallas.json"
SEARCH_PARAMS = {"key", "limit", "countrySet", "idxSet", "typeahead", "language"}


def _search(
    provider: ScriptedProvider, text: str = "dallas", limit: int = 5
) -> tuple[PlaceSuggestion, ...]:
    search = TomTomPlaceSearch(transport=provider.transport, sleep=SleepRecorder())
    return search.search(text=text, limit=limit)


def _dallas_with(
    result_index: int, change: dict[str, object]
) -> dict[str, list[dict[str, object]]]:
    body = copy.deepcopy(fixture_json(DALLAS))
    assert isinstance(body, dict)
    body["results"][result_index].update(change)
    return body


# Request shape


def test_request_puts_the_text_in_the_path_and_limits_the_search() -> None:
    provider = ScriptedProvider(json_reply(200, fixture_json(DALLAS)))

    _search(provider, "Dallas TX", limit=3)

    request = provider.last
    assert (request.url.scheme, request.url.host) == ("https", "api.tomtom.com")
    assert path_without_query(request) == b"/search/2/search/Dallas%20TX.json"
    assert param_names(request) == SEARCH_PARAMS
    params = request.url.params
    assert (params["countrySet"], params["limit"], params["typeahead"]) == ("US,CA,MX", "3", "true")
    assert params["idxSet"] == "Geo,PAD,Addr,Str"
    assert params["key"] == "test-key-123"


def test_search_reads_for_10_s_and_connects_for_3_s() -> None:
    provider = ScriptedProvider(json_reply(200, fixture_json(DALLAS)))

    _search(provider)

    timeouts = provider.last.extensions["timeout"]
    assert (timeouts["read"], timeouts["connect"]) == (10.0, 3.0)


def test_text_is_trimmed_before_it_is_sent() -> None:
    provider = ScriptedProvider(json_reply(200, fixture_json(DALLAS)))

    _search(provider, "   tulsa  ")

    assert path_without_query(provider.last) == b"/search/2/search/tulsa.json"


@pytest.mark.parametrize(
    ("text", "encoded"),
    [
        ("a/b/c", b"a%20b%20c"),
        ("what?x=1", b"what%3Fx%3D1"),
        ("pier #9", b"pier%20%239"),
        ("dallas&key=x", b"dallas%26key%3Dx"),
        ("../../admin", b"..%20..%20admin"),
        ("%2e%2e%2fadmin", b"%252e%252e%252fadmin"),
        ("x;y,z+w@v", b"x%3By%2Cz%2Bw%40v"),
        ("Montréal", b"Montr%C3%A9al"),
    ],
    ids=[
        "slash",
        "question-mark",
        "hash",
        "key-param",
        "dot-dot",
        "pre-encoded",
        "sub-delims",
        "utf8",
    ],
)
def test_hostile_text_cannot_change_host_path_or_parameters(text: str, encoded: bytes) -> None:
    provider = ScriptedProvider(json_reply(200, fixture_json(DALLAS)))

    _search(provider, text)

    request = provider.last
    assert request.url.host == "api.tomtom.com"
    assert path_without_query(request) == b"/search/2/search/" + encoded + b".json"
    assert param_names(request) == SEARCH_PARAMS
    assert request.url.params.get_list("key") == ["test-key-123"]


@pytest.mark.parametrize(
    "text",
    ["dal\rlas", "dal\nlas", "dal\r\nHost: x", "dal\x00las", "dal\x7flas"],
    ids=["cr", "lf", "crlf-header", "nul", "del"],
)
def test_control_characters_are_refused_without_a_request(text: str) -> None:
    provider = ScriptedProvider()

    with pytest.raises(ValueError, match="control characters") as caught:
        _search(provider, text)

    assert provider.requests == []
    assert "dal" not in str(caught.value)


def test_control_characters_would_be_escaped_even_without_the_check() -> None:
    assert encode_query("a\r\nb\x00c") == "a%0D%0Ab%00c"


@pytest.mark.parametrize(
    "text", ["ab", "  ab  ", "x" * 81], ids=["two-characters", "two-after-trim", "eighty-one"]
)
def test_text_outside_3_to_80_characters_is_refused(text: str) -> None:
    provider = ScriptedProvider()

    with pytest.raises(ValueError, match="3 to 80 characters"):
        _search(provider, text)

    assert provider.requests == []


def test_eighty_characters_are_accepted() -> None:
    provider = ScriptedProvider(json_reply(200, {"results": []}))

    assert _search(provider, "x" * 80) == ()


@pytest.mark.parametrize("limit", [0, 6], ids=["zero", "six"])
def test_limit_outside_1_to_5_is_refused(limit: int) -> None:
    with pytest.raises(ValueError, match="limit"):
        _search(ScriptedProvider(), limit=limit)


# Parsing


def test_results_become_labelled_suggestions_without_duplicates() -> None:
    suggestions = _search(ScriptedProvider(json_reply(200, fixture_json(DALLAS))))

    assert suggestions == (
        PlaceSuggestion("Dallas, TX, United States", 32.7767, -96.797),
        PlaceSuggestion("100 Main Street, Dallas, TX 75000, United States", 32.7801, -96.8011),
        PlaceSuggestion("Dallas, GA, United States", 33.9237, -84.8408),
        PlaceSuggestion("Dallas Center, IA, United States", 41.6844, -93.9613),
    )


def test_suggestions_stop_at_the_limit() -> None:
    suggestions = _search(ScriptedProvider(json_reply(200, fixture_json(DALLAS))), limit=2)

    assert [s.label for s in suggestions] == [
        "Dallas, TX, United States",
        "100 Main Street, Dallas, TX 75000, United States",
    ]


@pytest.mark.parametrize(
    "change",
    [
        {"position": {"lat": 91, "lon": 0}},
        {"position": {"lat": "32.7", "lon": -96.8}},
        {"position": {"lat": True, "lon": -96.8}},
        {"position": None},
        {"address": {"country": "United States"}},
        {"address": None},
    ],
    ids=[
        "latitude-out-of-range",
        "string-latitude",
        "bool-latitude",
        "no-position",
        "no-line",
        "no-address",
    ],
)
def test_a_result_without_a_usable_label_or_position_is_skipped(change: dict[str, object]) -> None:
    body = _dallas_with(0, change)

    suggestions = _search(ScriptedProvider(json_reply(200, body)))

    assert suggestions[0].label == "100 Main Street, Dallas, TX 75000, United States"
    assert len(suggestions) == 4


def test_a_non_finite_position_is_skipped() -> None:
    result = '{"position": {"lat": NaN, "lon": -96.8}, "address": {"freeformAddress": "X"}}'

    assert _search(ScriptedProvider(raw_reply(200, f'{{"results": [{result}]}}'))) == ()


def test_a_latitude_too_large_for_a_float_skips_the_result() -> None:
    result = '{"position": {"lat": %s, "lon": -96.8}, "address": {"freeformAddress": "X"}}'
    body = '{"results": [%s]}' % (result % ("9" * 400))

    assert _search(ScriptedProvider(raw_reply(200, body))) == ()


@pytest.mark.parametrize(
    "character",
    ["\ud800", "\ue000", "\u0378"],
    ids=["lone-surrogate", "private-use", "unassigned"],
)
def test_labels_drop_surrogate_private_and_unassigned_characters(character: str) -> None:
    address = {"freeformAddress": f"Dal{character}las, TX", "country": "United States"}
    body = _dallas_with(0, {"address": address})

    suggestions = _search(ScriptedProvider(json_reply(200, body)))

    assert suggestions[0].label == "Dallas, TX, United States"
    assert suggestions[0].label.encode("utf-8")


def test_labels_drop_control_and_bidi_characters_and_collapse_spaces() -> None:
    address = {"freeformAddress": "Dal‮las,\n  TX\x00", "country": "United\tStates"}
    body = _dallas_with(0, {"address": address})

    suggestions = _search(ScriptedProvider(json_reply(200, body)))

    assert suggestions[0].label == "Dallas, TX, United States"


def test_a_country_result_is_not_repeated_in_its_label() -> None:
    body = {
        "results": [
            {
                "position": {"lat": 23.6, "lon": -102.5},
                "address": {"freeformAddress": "Mexico", "country": "Mexico"},
            }
        ]
    }

    assert _search(ScriptedProvider(json_reply(200, body)))[0].label == "Mexico"


def test_long_labels_are_cut_to_200_characters() -> None:
    body = _dallas_with(0, {"address": {"freeformAddress": "A" * 300, "country": "United States"}})

    assert len(_search(ScriptedProvider(json_reply(200, body)))[0].label) == 200


@pytest.mark.parametrize(
    "body",
    ["not json", "[]", '{"summary": {}}', '{"results": {}}'],
    ids=["not-json", "array", "no-results", "results-not-a-list"],
)
def test_unreadable_200_replies_are_bad_responses(body: str) -> None:
    with pytest.raises(ProviderBadResponseError):
        _search(ScriptedProvider(raw_reply(200, body)))


# Error mapping and retry


@pytest.mark.parametrize("status", [400, 404, 405])
def test_client_errors_are_bad_responses(status: int) -> None:
    provider = ScriptedProvider(json_reply(status, {"errorText": "x"}))

    with pytest.raises(ProviderBadResponseError, match=f"status {status}"):
        _search(provider)

    assert len(provider.requests) == 1


@pytest.mark.parametrize(
    ("script", "requests"),
    [
        ((json_reply(403, {}),), 1),
        ((json_reply(429, {}), json_reply(429, {})), 2),
        ((json_reply(500, {}), json_reply(503, {})), 2),
        ((httpx.ReadTimeout("read timed out"),), 1),
    ],
    ids=["forbidden", "quota", "server-error", "read-timeout"],
)
def test_outages_and_quota_are_unavailable(
    script: tuple[httpx.Response | Exception, ...], requests: int
) -> None:
    provider = ScriptedProvider(*script)

    with pytest.raises(ProviderUnavailableError):
        _search(provider)

    assert len(provider.requests) == requests


def test_one_retry_recovers_from_a_429() -> None:
    provider = ScriptedProvider(json_reply(429, {}), json_reply(200, fixture_json(DALLAS)))

    assert len(_search(provider)) == 4
    assert len(provider.requests) == 2


def test_missing_key_is_unavailable_and_sends_nothing(settings: Settings) -> None:
    settings.TOMTOM_API_KEY = ""
    provider = ScriptedProvider()

    with pytest.raises(ProviderUnavailableError, match="no key"):
        _search(provider)

    assert provider.requests == []


@pytest.mark.parametrize(("extra", "accepted"), [(0, True), (1, False)], ids=["at-cap", "one-over"])
def test_the_reply_cap_is_1_mib(extra: int, accepted: bool) -> None:
    text = fixture_text(DALLAS).encode()
    body = text + b" " * (1024 * 1024 - len(text) + extra)
    provider = ScriptedProvider(httpx.Response(200, content=body))

    if accepted:
        assert len(_search(provider)) == 4
    else:
        with pytest.raises(ProviderBadResponseError, match="too_large"):
            _search(provider)

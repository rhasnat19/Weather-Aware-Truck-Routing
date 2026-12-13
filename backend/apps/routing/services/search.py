from apps.routing import wiring
from apps.routing.domain.places import MAX_PLACE_SUGGESTIONS, PlaceSuggestion
from apps.routing.providers.base import PlaceSearchProvider


def search_places(
    *, query: str, search: PlaceSearchProvider | None = None
) -> list[PlaceSuggestion]:
    """At most five suggestions, best first; never cached (TomTom terms, clause 11.4)."""
    provider = search if search is not None else wiring.place_search_provider()
    # The adapter refuses text outside 3-80 characters or with control characters.
    found = provider.search(text=query.strip(), limit=MAX_PLACE_SUGGESTIONS)
    return list(found[:MAX_PLACE_SUGGESTIONS])

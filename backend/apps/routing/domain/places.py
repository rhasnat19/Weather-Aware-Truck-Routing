from dataclasses import dataclass

MAX_PLACE_SUGGESTIONS = 5


@dataclass(frozen=True, slots=True)
class PlaceSuggestion:
    label: str
    lat: float
    lon: float

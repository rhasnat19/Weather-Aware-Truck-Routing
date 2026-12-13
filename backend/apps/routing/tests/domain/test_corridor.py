import math

import pytest

from apps.routing.domain.corridor import (
    BASE_STEP_DEG,
    CELL_STEPS_DEG,
    CORRIDOR_MILES,
    Corridor,
    CorridorCell,
    build_heatmap,
    corridor_cells,
    fade_at,
)
from apps.routing.domain.geometry import (
    MILES_PER_DEGREE,
    LatLon,
    RouteLine,
    haversine_miles,
    measure_route,
    points_along,
)
from apps.routing.domain.plan import MAX_HEAT_CELLS, SLIDER_HOURS
from apps.routing.domain.risk import RiskLevel, WeatherSample
from apps.routing.tests.domain.synthetic import road_like_route, route_through, straight_points

DALLAS = LatLon(32.7767, -96.797)
EVERYTHING = 100_000


def road(*, start: LatLon = DALLAS, bearing: float, miles: float, seed: int) -> RouteLine:
    route = road_like_route(
        start=start, bearing_deg=bearing, length_miles=miles, count=int(miles * 15), seed=seed
    )
    return measure_route(route.points, route.times_s)


def on_step(value: float, step: float) -> bool:
    return math.isclose(value / step, round(value / step), abs_tol=1e-9)


def test_a_short_trip_uses_the_finest_step() -> None:
    corridor = corridor_cells([road(bearing=10.0, miles=60.0, seed=1)])

    assert corridor.step_deg == 0.25
    assert 0 < len(corridor.cells) <= MAX_HEAT_CELLS


def test_a_long_trip_uses_the_finest_step_that_fits_the_budget() -> None:
    lines = [road(bearing=b, miles=700.0, seed=s) for b, s in ((15.0, 1), (35.0, 2))]

    corridor = corridor_cells(lines)

    every_base_cell = corridor_cells(lines, max_cells=EVERYTHING).cells
    finer = [s for s in CELL_STEPS_DEG if s < corridor.step_deg]
    assert corridor.step_deg > 0.25
    assert len(corridor.cells) <= MAX_HEAT_CELLS
    for step in finer:
        fits = [c for c in every_base_cell if on_step(c.lat, step) and on_step(c.lon, step)]
        assert len(fits) > MAX_HEAT_CELLS


@pytest.mark.parametrize(
    ("spare", "step"), [(0, 0.25), (-1, 0.5)], ids=["exactly-max-cells", "one-over"]
)
def test_the_finest_step_is_kept_up_to_exactly_max_cells(spare: int, step: float) -> None:
    lines = [road(bearing=10.0, miles=60.0, seed=1)]
    every_base_cell = corridor_cells(lines, max_cells=EVERYTHING).cells

    corridor = corridor_cells(lines, max_cells=len(every_base_cell) + spare)

    assert corridor.step_deg == step


def test_cell_centres_sit_on_whole_multiples_of_the_step() -> None:
    corridor = corridor_cells([road(bearing=20.0, miles=700.0, seed=4)])

    assert all(
        on_step(c.lat, corridor.step_deg) and on_step(c.lon, corridor.step_deg)
        for c in corridor.cells
    )


def test_two_different_trips_through_the_same_area_share_cells() -> None:
    first = corridor_cells([road(bearing=0.0, miles=120.0, seed=5)])
    nearby = LatLon(DALLAS.lat + 0.1, DALLAS.lon + 0.3)
    second = corridor_cells([road(start=nearby, bearing=340.0, miles=90.0, seed=6)])

    first_centres = {(c.lat, c.lon) for c in first.cells}
    second_centres = {(c.lat, c.lon) for c in second.cells}
    assert first.step_deg == second.step_deg
    assert len(first_centres & second_centres) > 20


def test_fade_is_full_inside_30_miles_and_never_zero_within_50() -> None:
    corridor = corridor_cells([road(bearing=45.0, miles=200.0, seed=8)], max_cells=EVERYTHING)

    for cell in corridor.cells:
        assert cell.distance_miles < CORRIDOR_MILES
        assert 0 < cell.fade <= 1
        # Fade is rounded to 0.01, so it first drops below 1 a little past 30 miles.
        if cell.distance_miles <= 30:
            assert cell.fade == 1.0
        if cell.distance_miles >= 30.2:
            assert cell.fade < 1.0


@pytest.mark.parametrize(
    ("distance", "fade"),
    [(0.0, 1.0), (30.0, 1.0), (31.0, 0.95), (40.0, 0.5), (49.0, 0.05), (49.95, 0.01)],
    ids=lambda v: str(v),
)
def test_fade_falls_linearly_from_30_to_50_miles(distance: float, fade: float) -> None:
    assert fade_at(distance) == fade


def test_beyond_the_coarsest_step_the_nearest_cells_are_kept() -> None:
    lines = [road(bearing=30.0, miles=300.0, seed=2)]
    every_whole_degree = [
        c
        for c in corridor_cells(lines, max_cells=EVERYTHING).cells
        if on_step(c.lat, 1.0) and on_step(c.lon, 1.0)
    ]

    corridor = corridor_cells(lines, max_cells=5)

    nearest = sorted(every_whole_degree, key=lambda c: c.distance_miles)[:5]
    assert corridor.step_deg == 1.0
    assert sorted(corridor.cells, key=lambda c: c.distance_miles) == nearest


def test_no_cell_lies_beyond_the_maps_latitude_limit() -> None:
    line = route_through([LatLon(84.8, -60.0), LatLon(84.8, -40.0)])

    cells = corridor_cells([line], max_cells=EVERYTHING).cells

    assert max(c.lat for c in cells) == 85.0
    assert min(c.lat for c in cells) == 84.25


def test_cells_come_back_in_lattice_order() -> None:
    corridor = corridor_cells([road(bearing=60.0, miles=150.0, seed=3)])

    assert list(corridor.cells) == sorted(corridor.cells, key=lambda c: (c.lat, c.lon))


def test_a_corridor_needs_a_route() -> None:
    with pytest.raises(ValueError, match="at least one route"):
        corridor_cells([])


def oracle_distances(line: RouteLine) -> dict[tuple[float, float], float]:
    """Every base cell's haversine distance to points 0.05 miles apart along the route."""
    dense = points_along(line, [k * 0.05 for k in range(int(line.length_miles / 0.05) + 1)])
    reach = (CORRIDOR_MILES + 5) / MILES_PER_DEGREE
    lats = [p.lat for p in dense]
    lons = [p.lon for p in dense]
    lon_reach = reach / math.cos(math.radians(max(lats) + reach))
    rows = range(math.floor((min(lats) - reach) / 0.25), math.ceil((max(lats) + reach) / 0.25) + 1)
    cols = range(
        math.floor((min(lons) - lon_reach) / 0.25), math.ceil((max(lons) + lon_reach) / 0.25) + 1
    )
    found: dict[tuple[float, float], float] = {}
    for row in rows:
        for col in cols:
            centre = LatLon(row * BASE_STEP_DEG, col * BASE_STEP_DEG)
            found[(centre.lat, centre.lon)] = min(haversine_miles(centre, p) for p in dense)
    return found


@pytest.mark.parametrize("start", [LatLon(35.1, -97.3), LatLon(60.4, -150.2)], ids=["35N", "60N"])
def test_marking_agrees_with_measuring_every_cell_against_the_whole_route(start: LatLon) -> None:
    corners = [
        start,
        LatLon(start.lat + 0.5, start.lon + 0.7),
        LatLon(start.lat + 0.1, start.lon + 1.4),
    ]
    line = route_through(corners)

    marked = {
        (c.lat, c.lon): c.distance_miles for c in corridor_cells([line], max_cells=EVERYTHING).cells
    }

    oracle = oracle_distances(line)
    assert {key for key, d in oracle.items() if d < CORRIDOR_MILES - 0.5} <= set(marked)
    for key, distance in marked.items():
        assert distance == pytest.approx(oracle[key], abs=0.5)


def sample(wind: float) -> WeatherSample:
    return WeatherSample(wind_mph=wind, gust_mph=None, rain_in_hr=0.0, snow_in_hr=0.0)


def two_cells() -> Corridor:
    return Corridor(
        step_deg=0.5,
        cells=(CorridorCell(40.0, -100.0, 10.0, 1.0), CorridorCell(40.5, -100.0, 45.0, 0.25)),
    )


def test_heat_cells_are_classified_with_the_planned_load() -> None:
    hours: list[WeatherSample | None] = [sample(38.0)] * 10 + [None] * (SLIDER_HOURS - 10)
    calm: list[WeatherSample | None] = [sample(5.0)] * 6 + [None] * (SLIDER_HOURS - 6)

    heatmap = build_heatmap(two_cells(), samples=[hours, calm], load_lb=42_000)

    windy_cell, calm_cell = heatmap.cells
    assert windy_cell.levels[:10] == (RiskLevel.SEVERE,) * 10
    assert calm_cell.levels[:6] == (RiskLevel.LOW,) * 6
    assert (windy_cell.lat, windy_cell.lon, windy_cell.fade) == (40.0, -100.0, 1.0)
    assert heatmap.cell_spacing_deg == 0.5


def test_available_hours_end_after_the_last_hour_any_cell_has_a_forecast() -> None:
    short: list[WeatherSample | None] = [sample(5.0)] * 20 + [None] * (SLIDER_HOURS - 20)
    gap: list[WeatherSample | None] = [None] * 3 + [sample(5.0)] * 30 + [None] * 16

    heatmap = build_heatmap(two_cells(), samples=[short, gap], load_lb=25_000)

    assert heatmap.available_hours == 33
    assert all(level is None for cell in heatmap.cells for level in cell.levels[33:])
    assert heatmap.cells[1].levels[:3] == (None, None, None)


def test_no_forecast_anywhere_leaves_no_available_hours() -> None:
    nothing: list[WeatherSample | None] = [None] * SLIDER_HOURS

    heatmap = build_heatmap(two_cells(), samples=[nothing, nothing], load_lb=25_000)

    assert heatmap.available_hours == 0


@pytest.mark.parametrize("rows", [1, 3], ids=["too-few-cells", "too-many-cells"])
def test_heatmap_needs_one_row_per_cell(rows: int) -> None:
    with pytest.raises(ValueError, match="every corridor cell"):
        build_heatmap(two_cells(), samples=[[None] * SLIDER_HOURS] * rows, load_lb=25_000)


def test_heatmap_needs_every_slider_hour() -> None:
    with pytest.raises(ValueError, match="every corridor cell"):
        build_heatmap(two_cells(), samples=[[None] * SLIDER_HOURS, [None] * 48], load_lb=25_000)


def test_straight_helper_corridor_is_symmetric_about_a_meridian() -> None:
    line = route_through(straight_points(start=LatLon(40.0, -100.0), miles=60.0, count=3))

    cells = corridor_cells([line], max_cells=EVERYTHING).cells

    by_centre = {(c.lat, c.lon): c.distance_miles for c in cells}
    for (lat, lon), distance in by_centre.items():
        mirror = (lat, -200.0 - lon)
        assert by_centre[mirror] == pytest.approx(distance, abs=1e-9)

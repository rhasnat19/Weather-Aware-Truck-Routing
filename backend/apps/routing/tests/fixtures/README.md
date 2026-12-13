# Provider fixtures

## Open-Meteo (`open_meteo/`)

Real replies, stored under the API data licence (CC BY 4.0, https://open-meteo.com/en/licence).
Weather data by Open-Meteo.com. Captured on 2026-12-12 UTC with `curl`, no key, ordinary city
coordinates. They were trimmed by asking for a four-hour window only, and are stored byte for byte.
NaN, null and negative values are injected by the tests, never edited into these files.

| File | Request |
| --- | --- |
| `forecast_three_places.json` | Dallas, Chicago and Duluth (`32.7767,41.8781,46.7867` / `-96.7970,-87.6298,-92.1005`), `start_hour=2026-12-12T23:00`, `end_hour=2026-12-13T02:00`. An array, in request order. |
| `forecast_one_place.json` | Denver (`39.7392` / `-104.9903`), same window. A single object, not an array. |
| `error_400_end_hour_out_of_range.json` | An `end_hour` past the forecast horizon. The whole request is refused with HTTP 400. |

Every forecast request used `hourly=wind_speed_10m,wind_gusts_10m,rain,showers,snowfall`,
`wind_speed_unit=mph`, `precipitation_unit=inch`, `timezone=GMT` and `timeformat=unixtime`.

## TomTom (`tomtom/`)

Hand-built to the documented reply shapes, with invented coordinates, times and ids. Real TomTom
replies are never stored here (TomTom terms, clause 11.4).

- `route_two_routes.json`: two routes of one leg each, shaped as in the Calculate Route docs.
  `progress` lists only some points on the first route, so the times in between are interpolated.
- `route_two_legs.json`: one route with two legs. The docs do not say whether the second leg
  repeats the joint point, or how `pointIndex` counts it. This file assumes the joint is repeated
  and counted, which is to be checked against a live reply. The adapter accepts either convention.
- `search_dallas.json`: a Fuzzy Search reply for "dallas", including one duplicate label.

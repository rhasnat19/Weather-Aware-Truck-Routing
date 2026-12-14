# Weather-Aware Truck Routing

Plan the safest truck route for a trip. You enter where you are going, when you leave and how much you carry. The app asks a truck router for up to three routes, reads the forecast for the hour the truck reaches each stretch of road, scores every stretch with fixed wind, rain, snow and load rules, and tells you which route to take and why. A map shows the routes coloured by risk, and a slider plays the forecast along the corridor for the next 48 hours.

## Quick start

Requires [uv](https://docs.astral.sh/uv/), Node 22.12+ and a free [TomTom API key](https://developer.tomtom.com/) with the Routing and Search products.

```bash
make setup   # install dependencies, create backend/.env
# put your key on the TOMTOM_API_KEY= line of backend/.env
make dev     # Django on :8000, Vite on :5173
```

Open http://localhost:5173. API docs are at http://127.0.0.1:8000/api/docs/.

Without a key the app still starts, but place search and planning answer 503 ("Routing or weather data is unavailable right now") and the server log says `outcome=no_key`. Restart `make dev` after adding the key. A line of `backend/.env` that is not `NAME=value` is ignored, and the server says how many were at start-up without printing them. Weather (Open-Meteo) and map tiles (OpenFreeMap) need no key.

## What you see

- **Trip setup:** origin and destination with place search, departure date and time, load weight, and a checkpoint interval of 10, 25 or 50 miles.
- **Verdict:** the recommended route, the criterion that decided it, how it compares with the runner-up and the fastest route, and any Severe or High miles it still crosses.
- **Route cards:** every route with its miles, drive time, arrival and a risk strip along its length. Under the strip, a pill with the miles for each of Severe, High and No Travel that the route crosses, or "Nothing above Moderate" when it crosses none ("Nothing above Moderate in the forecast" while some miles have no forecast yet, and no claim at all when no mile has one), and its average risk with an info button that explains the 0 to 4 scale (0 is all Low, 4 is all No Travel).
- **Map:** all routes and their checkpoints, each stretch coloured with the risk level at the time the truck gets there. The selected route is drawn brighter and with larger checkpoints; where another route's checkpoints would run together (a long trip at the 10-mile interval), they appear as you zoom in. Click another route (its line, letter or a checkpoint) to select it and see its summary. On the selected route, click a checkpoint for its mile, arrival time, level and reason, or its letter for the route's summary.
- **Forecast heatmap:** the weather risk in a corridor around the routes for one hour at a time. A slider moves from departure to 48 hours later, with play and step buttons, and the truck's position and conditions follow it.
- **Checkpoint table:** every checkpoint on the selected route with its arrival time, nearest town, wind, rain, snow, level and the reason for that level.

## How it works

```
Browser (React + MapLibre) ──► Django API ──► TomTom      truck routes, place search
        │                          └────────► Open-Meteo  hourly forecast
        └────────────────────────────────────► OpenFreeMap map tiles
```

One request, `POST /api/v1/routes/plan/`, does all the work:

1. **Routes.** One TomTom truck-routing call asks for the fastest route and two alternatives. If fewer than three come back, up to two more calls go through points offset to either side of the first route, and a candidate is kept only when less than 80% of it overlaps a route already kept and it takes at most 1.5 times as long as the fastest. The extra calls are made only when the first answer left time for them (it took under about 7 seconds).
2. **Checkpoints.** Each route gets a checkpoint at mile 0, at every 10, 25 or 50 miles (your choice) and at the destination. The arrival time at each one comes from the router's own travel times along the route.
3. **Weather.** The hourly forecast for every checkpoint and every heatmap cell is fetched from Open-Meteo in batches of up to 100 places, in parallel, and cached for about half an hour.
4. **Risk.** Each checkpoint is classified from the forecast for the hour the truck arrives there, using the tables below. Every mile of a route takes the level of its nearest checkpoint.
5. **Ranking.** Routes are ordered by the brief's criteria and the first one is recommended, with the criterion that decided it.
6. **One reply.** The response carries everything the screen needs: routes, checkpoints, the truck's conditions for each of the next 48 hours and the classified heatmap. Moving the time slider makes no further request.

All risk and ranking logic lives in plain Python under `backend/apps/routing/domain/`, with no Django imports, and is tested on both sides of every threshold. The browser never classifies anything; it draws what the API returns.

## Risk rules

| Level | Wind (mph) | Rain (in/hr) | Snow (in/hr) |
| --- | --- | --- | --- |
| Low | under 25 | under 0.10 | under 0.5 |
| Moderate | 25 to under 35 | 0.10 to under 0.25 | 0.5 to under 1.0 |
| High | 35 to under 45 | 0.25 to under 0.50 | 1.0 to under 2.0 |
| Severe | 45 to under 55 | 0.50 to 1.00 | 2.0 to 3.0 |
| No Travel | 55 or more | over 1.00 | over 3.0 |

A checkpoint's level is the worst of the three. Load rules can then raise it, never lower it:

| Wind | Load | Result |
| --- | --- | --- |
| 55 mph or more | any | No Travel |
| 45 to under 55 mph | over 30,000 lb | No Travel |
| 35 to under 45 mph | over 40,000 lb | Severe |

Routes are ranked by, in order: fewest No Travel miles, fewest Severe miles, fewest High miles, lowest average risk, shortest travel time, then the router's own order.

## Assumptions

The brief leaves some points open. These are the readings the app uses.

**Risk**

- The brief's rain and snow bands share their edges (0.10–0.25, then 0.25–0.50). A value on a shared edge takes the more severe band: rain of exactly 0.25 in/hr is High. The top edges follow the brief's own signs: No Travel is over 1.00 in/hr of rain and over 3.0 in/hr of snow, so exactly 1.00 and 3.0 are Severe.
- The brief's wind bands are whole numbers (25–34, 35–44, 45–54). A speed between two of them stays in the lower band until the next one starts: 34.5 mph is Moderate, and 55 mph or more is No Travel.
- Wind is classified on sustained speed. Gusts are shown for context.
- The brief's load rules name 45–54 mph and 35–44 mph. They are applied to the whole Severe and High wind bands (45 to under 55, 35 to under 45), so 54.5 mph with a 35,000 lb load is No Travel.
- Rain is rain plus showers. Snow is inches of snow per hour, not liquid equivalent.
- The load rules use the entered load only. The router is sent a gross weight of that load plus a 35,000 lb empty tractor-trailer, 13 ft 6 in high, 8 ft 6 in wide and 73 ft long.
- Load must be above 0 lb and at most 80,000 lb, the federal gross vehicle weight limit on the Interstate System (23 CFR 658.17(b)). A heavier load is refused because it needs a state permit, which the app does not plan.
- The router is sent the load plus the 35,000 lb empty truck, so a load over 45,000 lb still makes a gross weight above the 80,000 lb limit. That figure is an input ceiling, not a full legal check.

**Time**

- "Sample weather every 10 / 25 / 50 miles" is read as a choice: the driver picks one interval per plan, 25 miles by default.
- A checkpoint's arrival time is the departure time plus the router's travel time to that point, to the whole second. Rest breaks and hours-of-service limits are not modelled.
- The forecast used is the hourly value stamped at the end of the hour that contains the arrival: 14:30 reads the 15:00 value, and exactly 14:00 reads 14:00. Open-Meteo's rain, snow and gust values cover the hour ending at the stamp.
- Departure must carry a UTC offset and be no more than 15 minutes in the past or 14 days ahead. A fraction of a second is dropped.
- Times are shown in the browser's time zone, which the trip bar names.

**Ranking**

- The brief's ranking list does not mention No Travel. A route with any No Travel miles ranks below every route without them, and when even the best route has some, the app says there is no clear route.
- Miles are compared at 0.1 mile and average risk at 0.01, so float noise cannot decide a ranking. A stretch that exists is never counted as zero: anything above 0 and under 0.1 mile counts as 0.1, so a route that ends in a few yards of No Travel is still ranked as having No Travel miles.
- Average risk is the distance-weighted mean of the levels (Low 0 to No Travel 4) over the miles that have a forecast. A route with no forecast at all has no average and ranks after the routes that have one.

**Missing forecasts**

- Unknown weather is never shown as safe. A checkpoint beyond the forecast horizon, or one whose forecast could not be fetched, shows "no forecast" with the reason and is left out of the average. On the map, cells with no forecast are tinted grey; clear means Low.
- Miles with no forecast do not count against a route, so a route whose bad stretch has no forecast can rank first. When the recommended route has such miles, the recommendation is marked provisional and the uncovered miles are stated. A gap on a route that loses anyway does not change the recommendation, because that route was already ranked at its best case.
- If no forecast at all comes back for a trip inside the forecast window, the request fails with 503 and nothing is cached, so the next try asks again.

**Routes and map**

- If the router returns fewer than three usable routes, the app shows what exists and says so.
- Heatmap cells sit on a fixed latitude and longitude grid within 50 miles of any route, at most 150 of them. Each cell is classified with the same rules as a checkpoint, including the load rules for the planned load, so the map and the checkpoint table agree.
- On the slider, hour 0 is the departure time. The truck's position comes from the router's travel times, and its weather is the forecast at its nearest checkpoint for that hour.
- Route names ("Via Tulsa & St. Louis") and the towns in the checkpoint table come from a bundled list of towns, not from a lookup per checkpoint. They can be missing.
- Place search covers the United States, Canada and Mexico.
- A plan is a snapshot from the moment you pressed "Find my safest route". It is not refreshed while it stays open; pressing the button again asks for a new one.

**Limits by design**

- Origin and destination must be at least 1 mile apart.
- A plan that would need more than 550 weather lookups is refused with a message suggesting a wider interval. With three routes that allows about 1,300 miles at the 10-mile interval and about 3,300 miles at 25 miles, so a coast-to-coast trip plans at 25 or 50 miles.
- The API waits 15 seconds for the router and 20 seconds for a whole plan. A trip whose routes take longer to work out is refused with a message saying so, and the app does not ask again by itself, because the same trip takes as long the second time.

## API

| Endpoint | Purpose |
| --- | --- |
| `GET /api/v1/health/` | liveness |
| `GET /api/v1/places/?q=` | up to 5 place suggestions for 3 to 80 characters of text |
| `POST /api/v1/routes/plan/` | routes, checkpoints, risk, recommendation and heatmap for one trip |

Units at the boundary: miles, mph, inches per hour, pounds, seconds, ISO 8601 timestamps in UTC.

Every failure answers `{ "code", "message", "fields" }`. The message is fixed text per code and never carries a provider's reply.

| Code | Status | Meaning |
| --- | --- | --- |
| `validation_error` | 400 | a field is missing or out of bounds; `fields` says which |
| `no_route_found` | 400 | the router has no truck route between the two places |
| `trip_too_long` | 400 | the plan would need too many weather lookups; choose a wider interval |
| `throttled` | 429 | too many requests; `Retry-After` says how long to wait |
| `provider_bad_response` | 502 | a provider answered with something unreadable |
| `provider_unavailable` | 503 | routing or weather is down, rate-limited or has no key |
| `routing_timeout` | 504 | the router did not answer within 15 seconds; the trip is too long for it, or needs other start or end points |
| `server_error` | 500 | anything unexpected |

Unknown addresses, wrong methods, bodies that are not JSON or are too large, and requests for another format get the same envelope (`bad_request`, `not_found`, `method_not_allowed`, `not_acceptable`, `unsupported_media_type`, `parse_error`).

The OpenAPI schema is generated from the Django serializers, and the frontend's types are generated from that schema (`make api-types`), so the two cannot drift silently. CI fails if the committed types are stale.

## Project layout

```
backend/
  config/                 settings, URLs
  apps/core/              health check, error envelope, throttles, log formatter
  apps/routing/
    domain/               risk bands, checkpoints, ranking, heatmap grid (plain Python)
    providers/            TomTom, Open-Meteo and town-list adapters behind small interfaces
    services/             the plan pipeline: routes, weather, scoring; place search
    serializers.py, views.py, urls.py, wiring.py
    data/towns.tsv        bundled town list
frontend/src/
  api/                    typed client, generated schema
  features/health/        API status chip
  features/trip/          trip setup screen
  features/planner/       verdict, route cards, forecast panel, checkpoint table
  features/map/           MapLibre map, loaded on demand
  utils/, components/, lib/, test/
scripts/secrets-scan.sh   fails the build on a key-shaped string
frontend/vercel.json      response headers for the hosted frontend
```

## Commands

| Command | What it does |
| --- | --- |
| `make setup` | install dependencies, create `backend/.env` and the local SQLite file Django expects |
| `make dev` | run Django on :8000 and Vite on :5173 |
| `make check` | lint, format, types, tests, build and secrets scan, as in CI (CI also checks that the generated API types are current) |
| `make test` | backend and frontend tests |
| `make fmt` | format both apps |
| `make api-types` | regenerate the OpenAPI schema and the frontend types |
| `make api-fixtures` | regenerate the frontend's sample plans from the backend |
| `make secrets-scan` | fail if a key-shaped string sits in the tree |

## Tests

`make test` runs 1,296 backend tests and 402 frontend tests.

- **Backend:** pytest, with no network and no database. Every band edge is tested on both sides, as are the load thresholds, checkpoint spacing, arrival times, forecast-hour alignment, ranking ties, missing forecasts and each error code. Provider adapters run against fixtures: trimmed real replies for Open-Meteo, and replies hand-built to the documented shape for TomTom, whose terms do not allow storing its results. A separate checker restates the brief's rules from scratch and is run over every sample plan and the plans the main pipeline tests build.
- **Frontend:** Vitest and Testing Library. Form validation, every async state of the planner, the verdict text for each outcome, and the map's data, paint and click rules as pure functions. The sample plans the frontend tests use are generated by the backend pipeline, not written by hand.

## Performance

A plan makes one TomTom routing call (up to three when fewer than three routes come back) and one Open-Meteo request per 100 forecast places, in parallel, for places not already cached. Repeating a trip inside the half-hour cache window makes no weather request.

Measured on 13 December 2026 on a laptop against the live services, with an empty weather cache:

| Trip | Routes | Checkpoints | Forecast places | Weather requests | Router | Weather | Scoring | Whole plan | Reply, JSON (gzip) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Amarillo to Tucumcari, 113 mi, every 25 mi | 3 | 22 | 138 | 2 | 0.7 s | 0.7 s | under 0.1 s | 1.4 s | 82 kB (5 kB) |
| Denver to Kansas City, 606 mi, every 25 mi | 3 | 88 | 148 | 2 | 3.1 s, three calls | 0.9 s | 0.3 s | 4.2 s | 122 kB (17 kB) |
| Dallas to Chicago, 1,024 mi, every 25 mi | 3 | 135 | 257 | 3 | 8.4 s | 0.8 s | 0.1 s | 9.3 s | 176 kB (31 kB) |
| Dallas to Chicago, every 10 mi | 3 | 325 | 441 | 5 | 10.2 s | 0.9 s | 0.1 s | 11.2 s | 255 kB (41 kB) |
| Los Angeles to New York, 2,871 mi, every 25 mi | 2 | 239 | 371 | 4 | 10.0 s | 4.0 s | 0.2 s | 14.2 s | 272 kB (62 kB) |

- **The router decides the wait.** Nearly all of a plan's time is TomTom working out the two alternatives: Dallas to Chicago took 7.9 to 10.2 s over seven runs with them, and 2.8 s for a single route. TomTom's FAQ names route length and alternatives as what lengthens its answer, and its terms do not allow caching routes. The 3 seconds this project aimed for therefore holds only for trips of a few hundred miles. After 6 seconds the screen says that long trips take longer.
- **Very long trips can time out.** The API gives the router 15 s. Los Angeles to New York answered in 9.4 to 10.0 s from the points place search returns, and in 18 to 25 s from points up to 100 metres away. A trip that needs longer answers `routing_timeout`, which the app explains and does not retry.
- **Slider:** moving or playing it makes no request and rebuilds no map data; the hour only changes a paint property. Playback held 60 frames a second in headless Chrome at 1280 px: median frame 16.7 ms and 99th percentile 16.8 ms over nine seconds. The longest single frame across the live runs was 33 ms.
- **Geometry:** each route's line is simplified to about 50 m and sent once.
- **Bundle:** the first load is 604 kB of script (194 kB gzip). The planner screen (102 kB) and the map library (1,127 kB, 312 kB gzip, plus its 524 kB worker and 71 kB of styles) load only when a plan is shown.
- **Time limits:** a provider may take 3 s to connect; the router 15 s to answer, a weather or place-search call 10 s. A failed connection, a 429 or a 5xx is retried once; a slow answer is not. A whole plan has 20 s.

## Security and privacy

- The TomTom key is read from the environment in one place and stays on the server. The browser never calls TomTom, and the key is not in the frontend bundle.
- The key travels in TomTom's query string, so it is added to a request only as it leaves, is never logged, and never appears in an error message. A test runs a marker key through every failure path and checks no log line or response contains it.
- `make secrets-scan` runs in `make check` and CI. It fails on key-shaped strings in any file git can see and prints file names only. To also search for your real key, lockfiles and the built frontend included, pass it through the environment without typing it (run `make build` first so the build is current; the closing message says whether the key check ran):

  ```bash
  TOMTOM_API_KEY="$(sed -n -E "s/^(export )?TOMTOM_API_KEY=[\"']?([^\"'#[:space:]]*).*/\2/p" backend/.env)" make secrets-scan
  ```

- The app has no user accounts and writes nothing to disk, and request handling makes no database queries, so there is no SQL to inject into. In memory only, it keeps forecasts for about half an hour and per-client request counts, by IP address, for up to a day, in each running copy of the API (see Known limits).
- The API's JSON responses set no cookies. Django's CSRF cookie is set only by pages rendered as HTML: the API docs page and, in debug mode, DRF's browsable API. It holds a random token, and there are no sessions or logins for it to protect.
- Every input is bounded and validated, and a request body over 32 KiB is refused. Text shown on screen, including place names from providers, is rendered as text only.
- Requests are throttled per client: 10 plans and 60 place searches a minute, 100 plans and 300 place searches a day. The counts are kept by each running copy of the API, so on a host that runs several copies they are not an exact bound (see Known limits). Each limit can be changed in the environment.
- Your name is only used for the greeting and never leaves the browser. The text you type in place search and the trip's coordinates are sent to TomTom, and coordinates to Open-Meteo, by the server, so neither sees your IP address. Map tiles load directly from OpenFreeMap, which therefore sees your IP address and the area you view. The API docs page loads Swagger UI from the jsDelivr CDN, which sees the IP address of whoever opens it.
- The app's own log lines carry codes, paths, timings and counts, never search text or coordinates; a request that crashes the server also logs a traceback. A path is the visitor's own text, so an encoded line break in it can split a log line. The hosting platform keeps its own request log in front of the app, and Vercel's lists each request's path and search parameters, so what you type in place search is in it. On Vercel's free plan that log is kept for one hour (its documentation, read on 14 December 2026).

## Known limits

- Arrival times are drive time only: no rest breaks, fuel stops or hours-of-service limits. No top speed is sent to the router, so they assume the truck keeps to each road's limit: the live runs averaged 68 mph from Dallas to Chicago and 76 mph from Denver to Kansas City.
- Planning takes as long as the router does: 9 to 11 seconds for 1,000 miles and 11 to 14 coast to coast in the live runs, against the 3 seconds aimed for. A trip whose routes take TomTom more than 15 seconds to work out cannot be planned (see Performance).
- A long trip can show two routes. When the router's first answer holds only two and took more than about 7 seconds, there is no time left for the extra calls that look for a third (Los Angeles to New York in the live runs).
- The forecast reaches about two weeks ahead. Later hours show "no forecast".
- Open-Meteo's free tier is for non-commercial use and limits lookups per minute (600), hour and day for the whole server. Several large plans inside one minute can leave some checkpoints or the heatmap without a forecast. The app shows those as "Forecast unavailable" (grey on the map) and marks the recommendation provisional when the recommended route is affected. Planning again a minute later fills them in.
- TomTom's terms do not allow storing its results, so routes are never cached on the server. Its free requests are counted per month; when they run out, planning and place search answer 503.
- The weather cache and the throttle counters are in memory, so each running copy of the API has its own. The host starts and stops copies as it needs, so a forecast can be fetched again and a visitor's rate limit is counted per copy, not once (see Deploying).
- On the trip form, the note that the server may be waking appears only while a place field has no suggestions to show. A field still showing suggestions from an earlier search keeps them, without a note, until the API answers. The note and the retry behind it were written for a host that sleeps for up to a minute, and stay in place for one.
- A plan close to the 550-lookup limit can pass the 300 kB of JSON aimed for. The largest reply in the live runs was 272 kB (62 kB gzip).

## Deploying

The app runs on [Vercel](https://vercel.com/) as two projects from this repository, both on the free plan:

- Planner: https://weather-aware-truck-routing-seven-rose.vercel.app
- API: https://weather-truck-planner-api.vercel.app (open `/api/v1/health/` or `/api/docs/`; nothing lives at `/`)

Each project is this repository with a Root Directory. Vercel needs no build settings beyond that: it finds Django through `backend/manage.py` and Vite in `frontend/`.

| Project | Root Directory | Environment variables |
| --- | --- | --- |
| API | `backend` | `DJANGO_PRODUCTION=true`, `DJANGO_DEBUG=false`, `DJANGO_SECRET_KEY` (50 characters or more), `TOMTOM_API_KEY`, `DJANGO_ALLOWED_HOSTS` (the API's host name), `CORS_ALLOWED_ORIGINS` (the planner's address), `API_NUM_PROXIES=1` |
| Planner | `frontend` | `VITE_API_BASE_URL` (the API's address) |

Set the API's variables before its first deploy: with `DJANGO_PRODUCTION=true` the app refuses to start without the secret key, the TomTom key and `API_NUM_PROXIES`. A changed variable applies from the next deployment. Neither secret is stored in the repository.

- **Two addresses.** The browser calls the API directly, so four values name a public address: the frontend is built with the API's (`VITE_API_BASE_URL`), the API allows the frontend's origin (`CORS_ALLOWED_ORIGINS`) and answers to its own host name (`DJANGO_ALLOWED_HOSTS`), and the Content-Security-Policy in `frontend/vercel.json` lists the API. Vercel adds words to a project's address when its name is taken, so read both addresses after the first deploy and correct these values if they differ. With a wrong origin the browser cannot read the API's answers, and every place search is then repeated for a minute, each repeat spending a provider call.
- **Functions, not one process.** Vercel runs the API as a function and starts more copies when it needs them. The weather cache and the throttle counters live in memory, so each copy has its own. Moving the cache to Redis would make both shared and exact.
- **Proxy hops.** `API_NUM_PROXIES` tells the throttle how many proxies stand in front of the app, so it takes the visitor's address from the right place in `X-Forwarded-For`. Too low and visitors share one allowance; too high and a visitor can choose their own by sending that header. Vercel's documentation says it sets the header to the visitor's address, so the value is 1. Checked on the live API on 14 December 2026: of 70 two-letter searches, each sent with a different made-up `X-Forwarded-For`, the 61st and later were refused. Whether two networks get separate limits was not tested.
- **Logs.** See Security and privacy: Vercel's request log holds the search parameters.
- **Version.** `GET /api/v1/health/` reports the short id of the commit the API was deployed from, which Vercel provides as `VERCEL_GIT_COMMIT_SHA` for deployments made from Git.
- **Headers.** `frontend/vercel.json` sends a Content-Security-Policy: scripts, fonts and the map's worker only from the site itself, styles from the site plus the inline ones the UI library writes, and connections only to the API and the map tile host. It also sends `X-Content-Type-Options`, `Referrer-Policy` and `X-Frame-Options`.
- **Time and speed.** A plan stops waiting for providers after 20 seconds; Vercel's free plan allows a function up to 300 seconds. On the live API a Dallas to Chicago plan with a checkpoint every 25 miles took about 11 seconds (14 December 2026).
- **Weather from a shared host.** Open-Meteo counts its free limit per outbound address, and its terms (read on 13 December 2026) name Vercel among the hosts whose shared addresses can reach it early. An earlier deployment on another shared host was refused on every plan for that reason. From Vercel, plans returned a forecast for every checkpoint on 14 December 2026. If plans start answering 503, this is the first thing to check.

After a deploy, before sharing the link:

1. Check both addresses against the four values above, then run one search and one plan from the live site.
2. Open a path other than the health check over HTTPS, such as `/api/schema/`. The health check is exempt from the HTTPS redirect, so it does not show that the proxy's `X-Forwarded-Proto` header is being read.
3. Repeat the forged-header check from Proxy hops.

On another host, the API needs `DJANGO_PRODUCTION=true`, `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS`, `API_NUM_PROXIES` and `TOMTOM_API_KEY` in its environment, and the frontend needs `VITE_API_BASE_URL` at build time. Keep request timeouts above 20 seconds. With `DJANGO_PRODUCTION=true` the app refuses to start when debug is on, the secret key is the development one or shorter than 50 characters, a host is `*`, or `API_NUM_PROXIES` or `TOMTOM_API_KEY` is missing. The hosts and the CORS origin are not checked: left unset they stay on the localhost defaults, and the hosted app then rejects its own host name or the browser blocks the frontend's calls.

## Data sources

- Routes and place search: © TomTom.
- Weather: [Open-Meteo](https://open-meteo.com/), CC BY 4.0.
- Town names: [GeoNames](https://www.geonames.org/), CC BY 4.0.
- Map: [OpenFreeMap](https://openfreemap.org/), © OpenMapTiles, data © OpenStreetMap contributors.

## Stack

- **Backend:** Python 3.13, Django 6.0, Django REST Framework, drf-spectacular, httpx, uv
- **Frontend:** React 19 (React Compiler), TypeScript, Vite, MUI, TanStack Query, openapi-fetch, MapLibre GL
- **Quality:** ruff, mypy (strict), pytest · ESLint, Prettier, tsc (strict), Vitest · GitHub Actions CI
- **Hosting:** Vercel, two projects from this repository (see Deploying)

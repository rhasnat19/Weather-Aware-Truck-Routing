// Relays the planner API's forecast requests to Open-Meteo, which counts free use per Cloudflare user.
const UPSTREAM = "https://api.open-meteo.com/v1/forecast";
// Only what the API sends, so the relay cannot be used for heavier requests at the owner's cost.
const ALLOWED = new Set([
  "latitude",
  "longitude",
  "hourly",
  "wind_speed_unit",
  "precipitation_unit",
  "timezone",
  "timeformat",
  "start_hour",
  "end_hour",
]);
const MAX_PLACES = 100;

export default {
  async fetch(request) {
    const url = new URL(request.url);
    if (request.method !== "GET" || url.pathname !== "/v1/forecast") {
      return new Response("Not found", { status: 404 });
    }
    const names = [...url.searchParams.keys()];
    const places = (url.searchParams.get("latitude") ?? "").split(",").length;
    if (
      names.some((name) => !ALLOWED.has(name)) ||
      new Set(names).size !== names.length ||
      places > MAX_PLACES
    ) {
      return new Response("Bad request", { status: 400 });
    }
    let upstream;
    try {
      upstream = await fetch(UPSTREAM + url.search, {
        headers: { Accept: "application/json" },
        redirect: "manual",
      });
    } catch {
      return new Response("Bad gateway", { status: 502 });
    }
    return new Response(upstream.body, {
      status: upstream.status,
      headers: {
        "Content-Type":
          upstream.headers.get("Content-Type") ?? "application/json",
        "Cache-Control": "no-store",
      },
    });
  },
};

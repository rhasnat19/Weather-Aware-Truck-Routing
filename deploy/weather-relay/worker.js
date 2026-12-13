// Relays the planner API's forecast requests to Open-Meteo, which counts free use per Cloudflare user.
// Address: https://<worker host>/<RELAY_KEY>/v1/forecast, with RELAY_KEY set as a secret on the Worker.
const UPSTREAM = "https://api.open-meteo.com/v1/forecast";
// The API's own request and nothing wider, so the relay is no use for anything else.
const FIXED = {
  hourly: "wind_speed_10m,wind_gusts_10m,rain,showers,snowfall",
  wind_speed_unit: "mph",
  precipitation_unit: "inch",
  timezone: "GMT",
  timeformat: "unixtime",
};
const VARIABLE = ["latitude", "longitude", "start_hour", "end_hour"];
const MAX_PLACES = 100;
const MAX_HOURS = 16 * 24;
const MIN_KEY_LENGTH = 32;
const HOUR_MS = 3_600_000;

function sameText(a, b) {
  // Every character is compared, so timing does not show where two keys differ.
  let difference = a.length ^ b.length;
  for (let i = 0; i < a.length; i += 1) {
    difference |= a.charCodeAt(i) ^ b.charCodeAt(i % (b.length || 1));
  }
  return difference === 0;
}

function coordinates(text, limit) {
  const parts = text.split(",");
  const valid = parts.every(
    (part) =>
      /^-?\d{1,3}\.\d{4}$/.test(part) && Math.abs(Number(part)) <= limit,
  );
  return valid && parts.length <= MAX_PLACES ? parts : null;
}

function hour(text) {
  return /^\d{4}-\d{2}-\d{2}T\d{2}:00$/.test(text)
    ? Date.parse(`${text}:00Z`)
    : NaN;
}

function forecastQuery(params) {
  const names = [...params.keys()];
  const expected = [...Object.keys(FIXED), ...VARIABLE];
  if (
    names.length !== expected.length ||
    expected.some((name) => !params.has(name))
  ) {
    return null;
  }
  if (
    Object.entries(FIXED).some(([name, value]) => params.get(name) !== value)
  ) {
    return null;
  }
  const latitudes = coordinates(params.get("latitude"), 90);
  const longitudes = coordinates(params.get("longitude"), 180);
  const start = hour(params.get("start_hour"));
  const end = hour(params.get("end_hour"));
  const hours = (end - start) / HOUR_MS + 1;
  if (!latitudes || !longitudes || latitudes.length !== longitudes.length) {
    return null;
  }
  if (!(hours >= 1 && hours <= MAX_HOURS)) {
    return null;
  }
  // Rebuilt from the checked values: nothing the caller sent is passed on as written.
  return new URLSearchParams({
    latitude: latitudes.join(","),
    longitude: longitudes.join(","),
    ...FIXED,
    start_hour: params.get("start_hour"),
    end_hour: params.get("end_hour"),
  });
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const [, key = "", ...rest] = url.pathname.split("/");
    const relayKey = env?.RELAY_KEY ?? "";
    const allowed =
      relayKey.length >= MIN_KEY_LENGTH && sameText(key, relayKey);
    if (
      !allowed ||
      request.method !== "GET" ||
      rest.join("/") !== "v1/forecast"
    ) {
      return new Response("Not found", { status: 404 });
    }
    const query = forecastQuery(url.searchParams);
    if (!query) {
      return new Response("Bad request", { status: 400 });
    }
    let upstream;
    try {
      upstream = await fetch(`${UPSTREAM}?${query}`, {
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

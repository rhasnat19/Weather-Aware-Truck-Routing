import type { Feature, FeatureCollection, Geometry, LineString, Point } from 'geojson'
import type { components } from '../../../api/schema'
import { riskDisplay } from '../../../utils/riskDisplay'
import { LAST_FORECAST_HOUR } from '../../../utils/forecastHours'
import { HEAT_BLOB_SCALE, NO_LEVEL, hourProperty, otherCheckpointMinZoom } from './mapStyle'

type RoutePlan = components['schemas']['RoutePlan']
type RouteOption = components['schemas']['RouteOption']
type Heatmap = components['schemas']['Heatmap']

type LngLat = [number, number]

export interface StretchProperties {
  route: string
  /** Index of the checkpoint whose span this is. */
  index: number
  level: number
}

export interface CheckpointProperties {
  route: string
  index: number
  level: number
}

export interface BadgeProperties {
  route: string
}

/** `fade`, the zoom-0 radius `r0`, and `h0` … `h48` (the level index, or -1 for no forecast). */
export type HeatProperties = Record<string, number>

export interface PlanGeoJson {
  routes: FeatureCollection<LineString, StretchProperties>
  checkpoints: FeatureCollection<Point, CheckpointProperties>
  heat: FeatureCollection<Point, HeatProperties>
  badges: FeatureCollection<Point, BadgeProperties>
  /** A paint input, not GeoJSON: other routes' checkpoints fade out below this zoom. */
  otherCheckpointMinZoom: number
}

const METERS_PER_DEGREE = 111_320
// Ground metres per pixel at zoom 0 on the equator (MapLibre's world is 512 px wide).
const METERS_PER_PIXEL_Z0 = 78_271.517

function feature<G extends Geometry, P>(geometry: G, properties: P): Feature<G, P> {
  return { type: 'Feature', geometry, properties }
}

function collection<G extends Geometry, P>(features: Feature<G, P>[]): FeatureCollection<G, P> {
  return { type: 'FeatureCollection', features }
}

function levelIndex(level: Parameters<typeof riskDisplay>[0]): number {
  return riskDisplay(level).index
}

/** One line per checkpoint span per route, sliced with the span's inclusive geometry indices. */
export function routeStretches(plan: RoutePlan): FeatureCollection<LineString, StretchProperties> {
  return collection(
    plan.routes.flatMap((route) =>
      route.checkpoints.flatMap((checkpoint, index) => {
        const coordinates = route.geometry.slice(
          checkpoint.geometry_start,
          checkpoint.geometry_end + 1,
        )
        if (coordinates.length < 2) return []
        return [
          feature(
            { type: 'LineString', coordinates },
            { route: route.id, index, level: levelIndex(checkpoint.risk_level) },
          ),
        ]
      }),
    ),
  )
}

export function checkpointPoints(plan: RoutePlan): FeatureCollection<Point, CheckpointProperties> {
  return collection(
    plan.routes.flatMap((route) =>
      route.checkpoints.map((checkpoint, index) =>
        feature(
          { type: 'Point', coordinates: [checkpoint.lon, checkpoint.lat] },
          { route: route.id, index, level: levelIndex(checkpoint.risk_level) },
        ),
      ),
    ),
  )
}

/** Radius in pixels at zoom 0 for a blob `HEAT_BLOB_SCALE` cell spacings wide at this latitude. */
export function heatRadiusAtZoom0(spacingDeg: number, lat: number): number {
  const metres = spacingDeg * METERS_PER_DEGREE * HEAT_BLOB_SCALE
  return metres / (METERS_PER_PIXEL_Z0 * Math.cos((lat * Math.PI) / 180))
}

/** Each cell carries all 49 hours, so moving the slider only changes which property paint reads. */
export function heatCells(heatmap: Heatmap): FeatureCollection<Point, HeatProperties> {
  return collection(
    heatmap.cells.map((cell) => {
      const properties: HeatProperties = {
        fade: cell.fade,
        r0: heatRadiusAtZoom0(heatmap.cell_spacing_deg, cell.lat),
      }
      for (let hour = 0; hour <= LAST_FORECAST_HOUR; hour += 1) {
        properties[hourProperty(hour)] = cell.levels[hour] ?? NO_LEVEL
      }
      return feature({ type: 'Point', coordinates: [cell.lon, cell.lat] }, properties)
    }),
  )
}

function toLngLat(position: number[]): LngLat | null {
  const [lon, lat] = position
  return lon === undefined || lat === undefined ? null : [lon, lat]
}

function routePoints(route: RouteOption): LngLat[] {
  return route.geometry.flatMap((position) => {
    const point = toLngLat(position)
    return point ? [point] : []
  })
}

// Flat-earth distance in degrees of latitude; fine for comparing nearby points.
function separation([lonA, latA]: LngLat, [lonB, latB]: LngLat): number {
  const dx = (lonA - lonB) * Math.cos((((latA + latB) / 2) * Math.PI) / 180)
  return Math.hypot(dx, latA - latB)
}

function sample<T>(items: T[], max: number): T[] {
  if (items.length <= max) return items
  const step = items.length / max
  return Array.from({ length: max }, (_, i) => items[Math.floor(i * step)]).filter(
    (item): item is T => item !== undefined,
  )
}

/** Cumulative distance along the line, so candidates can be picked by share of length. */
function progress(points: LngLat[]): number[] {
  const out = [0]
  for (let i = 1; i < points.length; i += 1) {
    const previous = points[i - 1]
    const current = points[i]
    const last = out[i - 1] ?? 0
    out.push(previous && current ? last + separation(previous, current) : last)
  }
  return out
}

/** The point on the route's middle half farthest from the other routes, so badges avoid shared roads. */
export function badgeAnchor(route: RouteOption, others: readonly RouteOption[]): LngLat | null {
  const points = routePoints(route)
  if (points.length === 0) return null
  const along = progress(points)
  const total = along[along.length - 1] ?? 0
  const middle = points.filter((_, i) => {
    const share = total > 0 ? (along[i] ?? 0) / total : 0.5
    return share >= 0.25 && share <= 0.75
  })
  const candidates = sample(middle.length > 0 ? middle : points, 80)
  const otherPoints = others.flatMap((other) => sample(routePoints(other), 600))
  const midpoint = points[Math.floor(points.length / 2)] ?? null
  if (otherPoints.length === 0 || candidates.length === 0) return midpoint

  let best: LngLat | null = midpoint
  let bestClearance = -1
  for (const candidate of candidates) {
    let clearance = Infinity
    for (const point of otherPoints) {
      clearance = Math.min(clearance, separation(candidate, point))
    }
    if (clearance > bestClearance) {
      bestClearance = clearance
      best = candidate
    }
  }
  return best
}

export function routeBadges(plan: RoutePlan): FeatureCollection<Point, BadgeProperties> {
  return collection(
    plan.routes.flatMap((route) => {
      const others = plan.routes.filter((other) => other.id !== route.id)
      const anchor = badgeAnchor(route, others)
      return anchor ? [feature({ type: 'Point', coordinates: anchor }, { route: route.id })] : []
    }),
  )
}

/** South-west and north-east corners around every route, or null when there is no geometry. */
export function planBounds(plan: RoutePlan): [LngLat, LngLat] | null {
  let west = Infinity
  let south = Infinity
  let east = -Infinity
  let north = -Infinity
  for (const route of plan.routes) {
    for (const [lon, lat] of routePoints(route)) {
      west = Math.min(west, lon)
      east = Math.max(east, lon)
      south = Math.min(south, lat)
      north = Math.max(north, lat)
    }
  }
  return Number.isFinite(west)
    ? [
        [west, south],
        [east, north],
      ]
    : null
}

/** Everything the map draws for a plan, built once when the plan arrives. */
export function planGeoJson(plan: RoutePlan): PlanGeoJson {
  return {
    routes: routeStretches(plan),
    checkpoints: checkpointPoints(plan),
    heat: heatCells(plan.heatmap),
    badges: routeBadges(plan),
    otherCheckpointMinZoom: otherCheckpointMinZoom(
      plan.checkpoint_interval_miles,
      midLatitude(plan),
    ),
  }
}

function midLatitude(plan: RoutePlan): number {
  const bounds = planBounds(plan)
  return bounds ? (bounds[0][1] + bounds[1][1]) / 2 : 0
}

/** Where the truck is `hour` hours after departure on the route, if the API sent that hour. */
export function truckPosition(route: RouteOption | undefined, hour: number): LngLat | null {
  const at = route?.hourly[hour]
  return at ? [at.lon, at.lat] : null
}

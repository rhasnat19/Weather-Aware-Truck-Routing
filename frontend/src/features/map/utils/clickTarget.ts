import type { Geometry, Position } from 'geojson'

interface ScreenPoint {
  x: number
  y: number
}

/** Longitude and latitude to the map's screen pixels. */
export type Project = (lngLat: [number, number]) => ScreenPoint

function toScreen(position: Position, project: Project): ScreenPoint | null {
  const [lng, lat] = position
  return lng === undefined || lat === undefined ? null : project([lng, lat])
}

function distanceToSegment(point: ScreenPoint, a: ScreenPoint, b: ScreenPoint): number {
  const dx = b.x - a.x
  const dy = b.y - a.y
  const lengthSquared = dx * dx + dy * dy
  const along =
    lengthSquared === 0 ? 0 : ((point.x - a.x) * dx + (point.y - a.y) * dy) / lengthSquared
  const t = Math.min(1, Math.max(0, along))
  return Math.hypot(point.x - (a.x + t * dx), point.y - (a.y + t * dy))
}

function distanceToLine(point: ScreenPoint, line: Position[], project: Project): number {
  const vertices = line.flatMap((position) => toScreen(position, project) ?? [])
  const [first] = vertices
  if (!first) return Infinity
  let nearest = Math.hypot(point.x - first.x, point.y - first.y)
  for (let index = 1; index < vertices.length; index += 1) {
    const a = vertices[index - 1]
    const b = vertices[index]
    if (a && b) nearest = Math.min(nearest, distanceToSegment(point, a, b))
  }
  return nearest
}

/** Screen pixels from `point` to a drawn point or line; Infinity for any other shape. */
export function screenDistance(geometry: Geometry, point: ScreenPoint, project: Project): number {
  switch (geometry.type) {
    case 'Point': {
      const at = toScreen(geometry.coordinates, project)
      return at ? Math.hypot(point.x - at.x, point.y - at.y) : Infinity
    }
    case 'LineString':
      return distanceToLine(point, geometry.coordinates, project)
    case 'MultiLineString':
      return Math.min(...geometry.coordinates.map((line) => distanceToLine(point, line, project)))
    default:
      return Infinity
  }
}

/** The item nearest by `distance`; on a tie, the first listed. */
export function nearestOf<T>(items: readonly T[], distance: (item: T) => number): T | undefined {
  let nearest: T | undefined
  let nearestDistance = Infinity
  for (const item of items) {
    const itemDistance = distance(item)
    if (itemDistance < nearestDistance) {
      nearest = item
      nearestDistance = itemDistance
    }
  }
  return nearest
}

export interface RouteHit {
  route: string
  /** Pixels to the route's line, or to its letter's drawn edge: negative inside, deeper is nearer. */
  distance: number
  letter: boolean
}

/** The hit nearest the click; a tie goes to the top drawn: a letter, then the selected route. */
function nearestHit(hits: readonly RouteHit[], selectedRouteId: string): RouteHit | undefined {
  const layer = (hit: RouteHit) => (hit.letter ? 0 : hit.route === selectedRouteId ? 1 : 2)
  return [...hits].sort((a, b) => a.distance - b.distance || layer(a) - layer(b))[0]
}

/** The route a click selects, or none if the selected dot, `dotDistance` px away, keeps it. */
export function routeForClick(
  hits: readonly RouteHit[],
  selectedRouteId: string,
  dotDistance: number,
): string | undefined {
  const nearest = nearestHit(hits, selectedRouteId)
  // Inside a letter's disc, drawn over every dot, the click is on that letter.
  if (!nearest || !Number.isFinite(dotDistance) || (nearest.letter && nearest.distance <= 0)) {
    return nearest?.route
  }
  // Else only another route's line or letter, nearest of all and nearer than the dot, takes it.
  return nearest.route !== selectedRouteId && nearest.distance < dotDistance
    ? nearest.route
    : undefined
}

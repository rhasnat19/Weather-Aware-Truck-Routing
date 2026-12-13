import type { ExpressionSpecification, FilterSpecification, LayerSpecification } from 'maplibre-gl'
import { theme } from '../../../theme'
import { NO_FORECAST, riskDisplayAt, type RiskDisplay } from '../../../utils/riskDisplay'

/** OpenFreeMap's dark basemap: vector tiles and glyphs, no key; its attribution control stays on. */
export const BASEMAP_STYLE_URL = 'https://tiles.openfreemap.org/styles/dark'

/** Glyphs the basemap serves (checked against its font endpoint). */
export const BADGE_FONT = ['Noto Sans Bold']

export const SOURCE = {
  routes: 'plan-routes',
  checkpoints: 'plan-checkpoints',
  heat: 'plan-heat',
  badges: 'plan-badges',
} as const

export const LAYER = {
  heat: 'plan-heat',
  otherRoutes: 'plan-routes-other',
  selectedCasing: 'plan-route-selected-casing',
  selectedRoute: 'plan-route-selected',
  routeHit: 'plan-route-hit',
  checkpoints: 'plan-checkpoints',
  unknownCheckpoints: 'plan-checkpoints-unknown',
  otherCheckpoints: 'plan-checkpoints-other',
  badgeDiscs: 'plan-badge-discs',
  badgeLabels: 'plan-badge-labels',
} as const

export const CLICKABLE_LAYERS: string[] = [
  LAYER.checkpoints,
  LAYER.unknownCheckpoints,
  LAYER.otherCheckpoints,
  LAYER.badgeDiscs,
  LAYER.badgeLabels,
  LAYER.routeHit,
  LAYER.selectedRoute,
  LAYER.otherRoutes,
]

/** The selected route's checkpoints, the only dots a click opens a checkpoint popup for. */
export const SELECTED_CHECKPOINT_LAYERS: readonly string[] = [
  LAYER.checkpoints,
  LAYER.unknownCheckpoints,
]

/** Every route's checkpoints, set aside when a click looks for a line or a letter. */
export const CHECKPOINT_LAYERS: readonly string[] = [
  ...SELECTED_CHECKPOINT_LAYERS,
  LAYER.otherCheckpoints,
]

/** A route's letter: its disc and the letter on it. */
export const BADGE_LAYERS: readonly string[] = [LAYER.badgeDiscs, LAYER.badgeLabels]
// MapLibre draws a circle's stroke outside its radius, so the drawn edge is at radius + stroke.
export const BADGE = { radius: 13, stroke: 2 }
export const BADGE_EDGE_PX = BADGE.radius + BADGE.stroke

/** The selected route's dots: a circle in a stroke, or a no-forecast ring drawn just as wide. */
export const CHECKPOINT_DOT = { radius: 4, stroke: 1.5 }
export const CHECKPOINT_DOT_EDGE_PX = CHECKPOINT_DOT.radius + CHECKPOINT_DOT.stroke

/** Icon for a checkpoint with no forecast: a hollow dashed ring. */
export const UNKNOWN_CHECKPOINT_ICON = 'plan-checkpoint-unknown'

/** Level index stored on features when the API sends null (no forecast). */
export const NO_LEVEL = -1

const { palette } = theme

// MapLibre cannot read CSS variables, so these are the theme's literal values.
export const MAP_COLORS = {
  casing: palette.background.default,
  badge: palette.surface.main,
  badgeText: palette.text.primary,
  badgeStroke: NO_FORECAST.line,
  badgeSelected: palette.primary.main,
  badgeSelectedText: palette.primary.contrastText,
  badgeSelectedStroke: palette.background.default,
  checkpointStroke: palette.background.default,
  unknownCheckpointFill: palette.map.canvas,
  unknownCheckpointRing: NO_FORECAST.borderColor,
  placeMajor: palette.text.label,
  placeRegion: palette.text.secondary,
  placeMinor: palette.text.muted,
} as const

/** The design's line widths and opacities (pixels). */
const ROUTE_LINE = {
  otherWidth: 3.5,
  otherOpacity: 0.5,
  selectedWidth: 6,
  casingWidth: 13,
  casingOpacity: 0.92,
  hitWidth: 18,
}

/** Other routes' checkpoints: smaller and fainter than the selected route's, a little larger zoomed in. */
const OTHER_CHECKPOINT = {
  radius: ['interpolate', ['linear'], ['zoom'], 5, 2, 9, 3.5] as ExpressionSpecification,
  stroke: 0.75,
  opacity: 0.8,
}

const EARTH_CIRCUMFERENCE_MILES = 24_901
// Closer than this on screen, a route's checkpoints run together into a string of beads.
const MIN_CHECKPOINT_SPACING_PX = 12

/** The zoom from which checkpoints `intervalMiles` apart sit far enough apart to read as dots. */
export function otherCheckpointMinZoom(intervalMiles: number, latitude: number): number {
  // MapLibre's world is 512 px wide at zoom 0.
  const pxPerMileAtZoom0 = 512 / (EARTH_CIRCUMFERENCE_MILES * Math.cos((latitude * Math.PI) / 180))
  return Math.log2(MIN_CHECKPOINT_SPACING_PX / (intervalMiles * pxPerMileAtZoom0))
}

/** Fades other routes' checkpoints in over half a zoom level up to `minZoom`; below it only lines show. */
export function otherCheckpointOpacity(minZoom: number): ExpressionSpecification {
  return ['interpolate', ['linear'], ['zoom'], minZoom - 0.5, 0, minZoom, OTHER_CHECKPOINT.opacity]
}

const noForecastOr = (unknown: string, known: ExpressionSpecification | string) =>
  ['case', ['<', ['get', 'level'], 0], unknown, known] as ExpressionSpecification

/** Heat blob radius as a share of the cell spacing; at 1.0 neighbouring blobs overlap into a band. */
export const HEAT_BLOB_SCALE = 1

/** One output per risk level index (0 low … 4 no travel), with a fallback for no forecast. */
function byLevel(
  input: ExpressionSpecification,
  pick: (display: RiskDisplay) => string | number,
  fallback: string | number,
): ExpressionSpecification {
  const at = (index: number) => pick(riskDisplayAt(index))
  return ['match', input, 0, at(0), 1, at(1), 2, at(2), 3, at(3), 4, at(4), fallback]
}

export function hourProperty(hour: number): string {
  return `h${hour}`
}

/** Fill of each heat cell at `hour`: the level's colour, or the no-forecast grey (never clear). */
export function heatColor(hour: number): ExpressionSpecification {
  return byLevel(['get', hourProperty(hour)], (display) => display.heat, NO_FORECAST.heat)
}

/** The level's heat opacity (Low is 0, so it stays clear; no forecast is a faint tint) times `fade`. */
export function heatOpacity(hour: number): ExpressionSpecification {
  return [
    '*',
    ['get', 'fade'],
    byLevel(['get', hourProperty(hour)], (display) => display.heatOpacity, NO_FORECAST.heatOpacity),
  ]
}

/** Pixels double with each zoom level, so a blob keeps the same ground size at every zoom. */
export const HEAT_RADIUS: ExpressionSpecification = [
  'interpolate',
  ['exponential', 2],
  ['zoom'],
  0,
  ['get', 'r0'],
  22,
  ['*', ['get', 'r0'], 2 ** 22],
]

const routeLineColor = byLevel(['get', 'level'], (display) => display.line, NO_FORECAST.line)

export function onRoute(routeId: string): FilterSpecification {
  return ['==', ['get', 'route'], routeId]
}

export function offRoute(routeId: string): FilterSpecification {
  return ['!=', ['get', 'route'], routeId]
}

export function knownCheckpointsOn(routeId: string): FilterSpecification {
  return ['all', ['==', ['get', 'route'], routeId], ['>=', ['get', 'level'], 0]]
}

export function unknownCheckpointsOn(routeId: string): FilterSpecification {
  return ['all', ['==', ['get', 'route'], routeId], ['<', ['get', 'level'], 0]]
}

function whenSelected(routeId: string, selected: string, other: string): ExpressionSpecification {
  return ['case', ['==', ['get', 'route'], routeId], selected, other]
}

/** The filter of every layer that shows one route differently from the others. */
export function selectionFilters(routeId: string) {
  return {
    [LAYER.otherRoutes]: offRoute(routeId),
    [LAYER.selectedCasing]: onRoute(routeId),
    [LAYER.selectedRoute]: onRoute(routeId),
    [LAYER.checkpoints]: knownCheckpointsOn(routeId),
    [LAYER.unknownCheckpoints]: unknownCheckpointsOn(routeId),
    [LAYER.otherCheckpoints]: offRoute(routeId),
  } satisfies Record<string, FilterSpecification>
}

/** The A / B / C badges: the selected one is filled green, as drawn. */
export function badgePaint(routeId: string) {
  return {
    disc: whenSelected(routeId, MAP_COLORS.badgeSelected, MAP_COLORS.badge),
    discStroke: whenSelected(routeId, MAP_COLORS.badgeSelectedStroke, MAP_COLORS.badgeStroke),
    label: whenSelected(routeId, MAP_COLORS.badgeSelectedText, MAP_COLORS.badgeText),
  }
}

/** Where plan layers go in the basemap's stack. */
export interface LayerAnchors {
  /** Heat sits under every basemap symbol, so roads and labels draw over it. */
  heatBefore: string | undefined
  /** Routes sit over roads but under place labels. */
  routesBefore: string | undefined
}

export function layerAnchors(layers: readonly LayerSpecification[]): LayerAnchors {
  const symbols = layers.filter((layer) => layer.type === 'symbol')
  const placeLabel = symbols.find((layer) => layer['source-layer'] === 'place')
  return { heatBefore: symbols[0]?.id, routesBefore: placeLabel?.id }
}

/** Brighter text for the basemap's place labels, which are too dim on the dark canvas. */
export function placeLabelColors(layers: readonly LayerSpecification[]): [string, string][] {
  return layers
    .filter((layer) => layer.type === 'symbol' && layer['source-layer'] === 'place')
    .map((layer) => {
      if (/city|town/.test(layer.id)) return [layer.id, MAP_COLORS.placeMajor]
      if (/state|country/.test(layer.id)) return [layer.id, MAP_COLORS.placeRegion]
      return [layer.id, MAP_COLORS.placeMinor]
    })
}

/** The plan's layers, bottom to top, each with the basemap layer it goes before; sources start empty. */
export function planLayers(
  anchors: LayerAnchors,
): { layer: LayerSpecification; before: string | undefined }[] {
  const round = { 'line-cap': 'round', 'line-join': 'round' } as const
  const filters = selectionFilters('')
  const badges = badgePaint('')
  return [
    {
      before: anchors.heatBefore,
      layer: {
        id: LAYER.heat,
        type: 'circle',
        source: SOURCE.heat,
        paint: {
          'circle-color': heatColor(0),
          'circle-opacity': heatOpacity(0),
          'circle-radius': HEAT_RADIUS,
          'circle-blur': 1,
          'circle-pitch-alignment': 'map',
        },
      },
    },
    {
      before: anchors.routesBefore,
      layer: {
        id: LAYER.otherRoutes,
        type: 'line',
        source: SOURCE.routes,
        filter: filters[LAYER.otherRoutes],
        layout: round,
        paint: {
          'line-color': routeLineColor,
          'line-width': ROUTE_LINE.otherWidth,
          'line-opacity': ROUTE_LINE.otherOpacity,
        },
      },
    },
    {
      // Under the selected route's casing, so where routes share a road the selected one stays clean.
      before: anchors.routesBefore,
      layer: {
        id: LAYER.otherCheckpoints,
        type: 'circle',
        source: SOURCE.checkpoints,
        filter: filters[LAYER.otherCheckpoints],
        paint: {
          // No forecast: a small hollow grey ring (too small to show the selected route's dashes).
          'circle-color': noForecastOr(
            MAP_COLORS.unknownCheckpointFill,
            byLevel(['get', 'level'], (display) => display.fill, 'transparent'),
          ),
          'circle-radius': OTHER_CHECKPOINT.radius,
          'circle-stroke-width': OTHER_CHECKPOINT.stroke,
          'circle-stroke-color': noForecastOr(
            MAP_COLORS.unknownCheckpointRing,
            MAP_COLORS.checkpointStroke,
          ),
          'circle-opacity': otherCheckpointOpacity(0),
          'circle-stroke-opacity': otherCheckpointOpacity(0),
        },
      },
    },
    {
      before: anchors.routesBefore,
      layer: {
        id: LAYER.selectedCasing,
        type: 'line',
        source: SOURCE.routes,
        filter: filters[LAYER.selectedCasing],
        layout: round,
        paint: {
          'line-color': MAP_COLORS.casing,
          'line-width': ROUTE_LINE.casingWidth,
          'line-opacity': ROUTE_LINE.casingOpacity,
        },
      },
    },
    {
      before: anchors.routesBefore,
      layer: {
        id: LAYER.selectedRoute,
        type: 'line',
        source: SOURCE.routes,
        filter: filters[LAYER.selectedRoute],
        layout: round,
        paint: { 'line-color': routeLineColor, 'line-width': ROUTE_LINE.selectedWidth },
      },
    },
    {
      before: undefined,
      layer: {
        id: LAYER.routeHit,
        type: 'line',
        source: SOURCE.routes,
        layout: round,
        // Invisible but queryable: a wide target for clicking a thin line.
        paint: { 'line-width': ROUTE_LINE.hitWidth, 'line-opacity': 0 },
      },
    },
    {
      before: undefined,
      layer: {
        id: LAYER.checkpoints,
        type: 'circle',
        source: SOURCE.checkpoints,
        filter: filters[LAYER.checkpoints],
        paint: {
          'circle-color': byLevel(['get', 'level'], (display) => display.fill, 'transparent'),
          'circle-radius': CHECKPOINT_DOT.radius,
          'circle-stroke-width': CHECKPOINT_DOT.stroke,
          'circle-stroke-color': MAP_COLORS.checkpointStroke,
        },
      },
    },
    {
      before: undefined,
      layer: {
        id: LAYER.unknownCheckpoints,
        type: 'symbol',
        source: SOURCE.checkpoints,
        filter: filters[LAYER.unknownCheckpoints],
        layout: {
          'icon-image': UNKNOWN_CHECKPOINT_ICON,
          'icon-allow-overlap': true,
          'icon-ignore-placement': true,
        },
      },
    },
    {
      before: undefined,
      layer: {
        id: LAYER.badgeDiscs,
        type: 'circle',
        source: SOURCE.badges,
        paint: {
          'circle-radius': BADGE.radius,
          'circle-stroke-width': BADGE.stroke,
          'circle-color': badges.disc,
          'circle-stroke-color': badges.discStroke,
        },
      },
    },
    {
      before: undefined,
      layer: {
        id: LAYER.badgeLabels,
        type: 'symbol',
        source: SOURCE.badges,
        layout: {
          'text-field': ['get', 'route'],
          'text-font': BADGE_FONT,
          'text-size': 15,
          'text-allow-overlap': true,
          'text-ignore-placement': true,
        },
        paint: { 'text-color': badges.label },
      },
    },
  ]
}

import type { GeoJSONSource, Map as MapLibreMap } from 'maplibre-gl'
import type { PlanGeoJson } from './mapData'
import { dashedRingImage } from './mapImages'
import {
  CHECKPOINT_DOT,
  CHECKPOINT_DOT_EDGE_PX,
  LAYER,
  MAP_COLORS,
  SOURCE,
  UNKNOWN_CHECKPOINT_ICON,
  badgePaint,
  heatColor,
  heatOpacity,
  layerAnchors,
  otherCheckpointOpacity,
  placeLabelColors,
  planLayers,
  selectionFilters,
} from './mapStyle'

const ICON_PIXEL_RATIO = 2

/** Empty sources and every plan layer, added once when the basemap has loaded. */
export function addPlanLayers(map: MapLibreMap): void {
  const basemapLayers = map.getStyle().layers
  for (const source of Object.values(SOURCE)) {
    map.addSource(source, { type: 'geojson', data: { type: 'FeatureCollection', features: [] } })
  }
  map.addImage(
    UNKNOWN_CHECKPOINT_ICON,
    dashedRingImage({
      diameter: 2 * CHECKPOINT_DOT_EDGE_PX,
      stroke: CHECKPOINT_DOT.stroke,
      dashes: 6,
      ringColor: MAP_COLORS.unknownCheckpointRing,
      fillColor: MAP_COLORS.unknownCheckpointFill,
      pixelRatio: ICON_PIXEL_RATIO,
    }),
    { pixelRatio: ICON_PIXEL_RATIO },
  )
  for (const { layer, before } of planLayers(layerAnchors(basemapLayers))) {
    map.addLayer(layer, before)
  }
  for (const [layerId, color] of placeLabelColors(basemapLayers)) {
    map.setPaintProperty(layerId, 'text-color', color)
  }
}

/** The only place data enters the map: once per plan. */
export function showPlan(map: MapLibreMap, data: PlanGeoJson): void {
  map.getSource<GeoJSONSource>(SOURCE.routes)?.setData(data.routes)
  map.getSource<GeoJSONSource>(SOURCE.checkpoints)?.setData(data.checkpoints)
  map.getSource<GeoJSONSource>(SOURCE.heat)?.setData(data.heat)
  map.getSource<GeoJSONSource>(SOURCE.badges)?.setData(data.badges)
  // How dense this plan's checkpoints are decides when other routes' dots appear; set once per plan.
  const opacity = otherCheckpointOpacity(data.otherCheckpointMinZoom)
  map.setPaintProperty(LAYER.otherCheckpoints, 'circle-opacity', opacity)
  map.setPaintProperty(LAYER.otherCheckpoints, 'circle-stroke-opacity', opacity)
}

/** The hour only changes which property the heat layer's paint reads. */
export function showHour(map: MapLibreMap, hour: number): void {
  map.setPaintProperty(LAYER.heat, 'circle-color', heatColor(hour))
  map.setPaintProperty(LAYER.heat, 'circle-opacity', heatOpacity(hour))
}

/** Selecting a route only changes filters and the badges' paint. */
export function showSelection(map: MapLibreMap, routeId: string): void {
  for (const [layerId, filter] of Object.entries(selectionFilters(routeId))) {
    map.setFilter(layerId, filter)
  }
  const badges = badgePaint(routeId)
  map.setPaintProperty(LAYER.badgeDiscs, 'circle-color', badges.disc)
  map.setPaintProperty(LAYER.badgeDiscs, 'circle-stroke-color', badges.discStroke)
  map.setPaintProperty(LAYER.badgeLabels, 'text-color', badges.label)
}

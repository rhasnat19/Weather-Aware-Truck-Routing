import 'maplibre-gl/dist/maplibre-gl.css'
import { useEffect, useEffectEvent, useLayoutEffect, useRef, useState } from 'react'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import Typography from '@mui/material/Typography'
import type { Theme } from '@mui/material/styles'
import {
  Map as MapLibreMap,
  Marker,
  NavigationControl,
  Popup,
  setWorkerUrl,
  type LngLatLike,
  type MapGeoJSONFeature,
  type MapMouseEvent,
} from 'maplibre-gl'
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url'
import type { RouteMapSlotProps } from '../../../utils/mapSlot'
import { RISK_LEGEND, RISKY_LEVELS, ZERO_VALUE_DOT, riskDisplay } from '../../../utils/riskDisplay'
import { POPUP_CLASS, buildCheckpointPopup } from '../utils/checkpointPopup'
import { planBounds, planGeoJson, truckPosition } from '../utils/mapData'
import { transparentPixel } from '../utils/mapImages'
import { addPlanLayers, showHour, showPlan, showSelection } from '../utils/mapLayers'
import {
  type Project,
  type RouteHit,
  nearestOf,
  routeForClick,
  screenDistance,
} from '../utils/clickTarget'
import { shiftInside } from '../utils/popupFit'
import { ROUTE_POPUP_CLASS, buildRoutePopup } from '../utils/routePopup'
import {
  BADGE_LAYERS,
  BADGE_EDGE_PX,
  BASEMAP_STYLE_URL,
  CHECKPOINT_DOT_EDGE_PX,
  CHECKPOINT_LAYERS,
  CLICKABLE_LAYERS,
  SELECTED_CHECKPOINT_LAYERS,
} from '../utils/mapStyle'
import { TRUCK_MARKER_CLASS, createTruckElement } from '../utils/truckMarker'

// MapLibre looks for its worker next to its own module, which the bundler moves.
setWorkerUrl(workerUrl)

const FIT_PADDING = { top: 64, right: 44, bottom: 56, left: 44 }
const FIT_MAX_ZOOM = 9
// 8 px box plus a line's 9 px hit half-width: ~17 px of reach keeps a line tappable on a phone.
const CLICK_SLOP_PX = 8

const popupLevelSx = Object.fromEntries(
  RISK_LEGEND.map((display) => [
    `& .${POPUP_CLASS.level}[data-level="${display.level ?? 'none'}"]`,
    {
      bgcolor: display.fill,
      color: display.onFill,
      border: `1px ${display.borderStyle} ${display.borderColor}`,
    },
  ]),
)

const routeRiskDotSx = Object.fromEntries(
  RISKY_LEVELS.map((level) => [
    `& .${ROUTE_POPUP_CLASS.risk}[data-level="${level}"] .${ROUTE_POPUP_CLASS.dot}`,
    { bgcolor: riskDisplay(level).fill },
  ]),
)

// MapLibre builds the popup and markers outside React, so they are styled from the container.
const mapContainerSx = (theme: Theme) => ({
  width: '100%',
  height: '100%',
  fontFamily: 'inherit',
  '& .maplibregl-canvas:focus-visible': {
    outline: '2px solid',
    outlineColor: 'primary.main',
    outlineOffset: '-3px',
  },
  [`& .${TRUCK_MARKER_CLASS}`]: {
    width: 32,
    height: 32,
    borderRadius: '50%',
    bgcolor: 'text.heading',
    border: '3px solid',
    borderColor: 'background.default',
    display: 'grid',
    placeItems: 'center',
    pointerEvents: 'none',
    '& [data-part="box"]': { fill: theme.vars.palette.background.default },
    '& [data-part="cab"]': { fill: theme.vars.palette.map.truckCab },
  },
  '& .maplibregl-popup-content': {
    bgcolor: 'surface.inner',
    color: 'text.primary',
    border: 1,
    borderColor: 'surface.border',
    borderRadius: 1.2,
    px: 1.75,
    py: 1.5,
    pr: 4,
    // MapLibre's stylesheet sets its own font on the map; the popup uses the app's.
    fontFamily: theme.typography.fontFamily,
    boxShadow: 'none',
  },
  // Above the zoom buttons (z-index 2), so its close button is never hidden.
  '& .maplibregl-popup': { zIndex: 4 },
  '& .maplibregl-popup-tip': { display: 'none' },
  '& .maplibregl-popup-close-button': {
    width: 32,
    height: 32,
    fontSize: '1.25rem',
    color: 'text.secondary',
    '&:hover': { color: 'text.primary', bgcolor: 'transparent' },
  },
  [`& .${POPUP_CLASS.root} p`]: { m: 0 },
  [`& .${POPUP_CLASS.title}`]: { typography: 'h6', color: 'text.heading' },
  [`& .${POPUP_CLASS.place}`]: { typography: 'caption', color: 'text.label' },
  [`& .${POPUP_CLASS.eta}`]: { typography: 'caption', color: 'text.secondary', mb: 1 },
  [`& .${POPUP_CLASS.level}`]: {
    display: 'inline-block',
    borderRadius: '999px',
    px: 1.25,
    py: 0.25,
    mr: 1,
    typography: 'caption',
    fontWeight: 600,
  },
  [`& .${POPUP_CLASS.reason}`]: { typography: 'caption', color: 'text.label' },
  ...popupLevelSx,
  [`& .${ROUTE_POPUP_CLASS.root} :is(p, ul)`]: { m: 0 },
  [`& .${ROUTE_POPUP_CLASS.title}`]: { typography: 'h6', color: 'text.heading' },
  [`& .${ROUTE_POPUP_CLASS.rank}`]: { typography: 'caption', color: 'text.label' },
  [`& .${ROUTE_POPUP_CLASS.facts}`]: { typography: 'caption', color: 'text.secondary' },
  [`& .${ROUTE_POPUP_CLASS.fact}`]: { whiteSpace: 'nowrap' },
  [`& .${ROUTE_POPUP_CLASS.averageRisk}`]: { typography: 'caption', color: 'text.secondary' },
  [`& .${ROUTE_POPUP_CLASS.riskTitle}`]: {
    typography: 'caption',
    fontWeight: 600,
    color: 'text.secondary',
    mt: 1,
  },
  [`& .${ROUTE_POPUP_CLASS.risks}`]: {
    listStyle: 'none',
    p: 0,
    display: 'flex',
    flexWrap: 'wrap',
    columnGap: 1.5,
    rowGap: 0.25,
  },
  [`& .${ROUTE_POPUP_CLASS.risk}`]: {
    typography: 'caption',
    color: 'text.primary',
    display: 'flex',
    alignItems: 'center',
    gap: 0.75,
    '&[data-zero]': { color: 'text.disabled' },
  },
  [`& .${ROUTE_POPUP_CLASS.dot}`]: { width: 8, height: 8, borderRadius: '50%', flex: 'none' },
  ...routeRiskDotSx,
  [`& .${ROUTE_POPUP_CLASS.risk}[data-zero] .${ROUTE_POPUP_CLASS.dot}`]: {
    bgcolor: ZERO_VALUE_DOT,
  },
  [`& .${ROUTE_POPUP_CLASS.unknown}`]: { typography: 'caption', color: 'text.label', mt: 1 },
})

function isTileError(event: object): boolean {
  return 'sourceId' in event || 'tile' in event
}

interface FrameHandle {
  current: number
}

// MapLibre does not pan to a popup, so on the phone sheet's small map one can open half outside it.
function keepPopupInside(map: MapLibreMap, popup: Popup, frame: FrameHandle, rounds = 2): void {
  // Measured a frame later: a reused popup's box is not settled right after addTo.
  frame.current = requestAnimationFrame(() => {
    // Closed or removed meanwhile: MapLibre has dropped its element, so there is nothing to measure.
    if (!popup.isOpen()) return
    const box = map.getContainer().getBoundingClientRect()
    const [dx, dy] = shiftInside(popup.getElement().getBoundingClientRect(), box)
    if (dx === 0 && dy === 0) return
    map.panBy([-dx, -dy], { duration: 0 })
    // A pan can flip the popup's anchor, so check once more on the next frame.
    if (rounds > 1) keepPopupInside(map, popup, frame, rounds - 1)
  })
}

/** Starts a fit for the popup just shown, replacing any fit still pending for an earlier one. */
function fitPopup(map: MapLibreMap, popup: Popup, frame: FrameHandle): void {
  cancelAnimationFrame(frame.current)
  keepPopupInside(map, popup, frame)
}

/** The MapLibre map: one instance for the life of the component; props reach it through effects. */
export function RouteMap({
  plan,
  selectedRouteId,
  onSelectRoute,
  hour,
  expanded,
}: RouteMapSlotProps) {
  const containerRef = useRef<HTMLDivElement>(null)
  const truckRef = useRef<Marker | null>(null)
  const popupRef = useRef<Popup | null>(null)
  // The route the open popup is about; it closes when a different route becomes selected.
  const popupRouteRef = useRef<string | null>(null)
  // The pending fit check for that popup; it lives and dies with the popup.
  const fitFrameRef = useRef<FrameHandle | null>(null)
  // Set once the basemap and the plan layers are in; null before that and after removal.
  const [map, setMap] = useState<MapLibreMap | null>(null)
  const [failed, setFailed] = useState(false)
  const [attempt, setAttempt] = useState(0)
  const route = plan.routes.find((option) => option.id === selectedRouteId)

  const startingBounds = useEffectEvent(() => planBounds(plan))
  const routeClicked = useEffectEvent((hits: RouteHit[], dotDistance: number) =>
    routeForClick(hits, selectedRouteId, dotDistance),
  )
  const selectRoute = useEffectEvent((routeId: string) => {
    if (routeId !== selectedRouteId) onSelectRoute(routeId)
  })
  const openCheckpoint = useEffectEvent((routeId: string, index: number, target: MapLibreMap) => {
    const checkpoint = plan.routes.find((option) => option.id === routeId)?.checkpoints[index]
    const popup = popupRef.current
    if (!checkpoint || !popup) return
    popupRouteRef.current = routeId
    popup
      .setLngLat([checkpoint.lon, checkpoint.lat])
      .setDOMContent(buildCheckpointPopup(checkpoint, routeId))
      .addTo(target)
    if (fitFrameRef.current) fitPopup(target, popup, fitFrameRef.current)
  })
  const openRouteSummary = useEffectEvent(
    (routeId: string, at: LngLatLike, target: MapLibreMap) => {
      const summary = plan.routes.find((option) => option.id === routeId)
      const popup = popupRef.current
      if (!summary || !popup) return
      popupRouteRef.current = routeId
      popup.setLngLat(at).setDOMContent(buildRoutePopup(summary, plan.routes.length)).addTo(target)
      if (fitFrameRef.current) fitPopup(target, popup, fitFrameRef.current)
    },
  )

  // Create the map once (again only on "Try again"); StrictMode's extra cleanup removes the first.
  useEffect(() => {
    const container = containerRef.current
    if (!container) return
    // Throws GPUInitializationError without WebGL 2; the error boundary around the map explains it.
    const instance = new MapLibreMap({
      container,
      style: BASEMAP_STYLE_URL,
      bounds: startingBounds() ?? undefined,
      fitBoundsOptions: { padding: FIT_PADDING, maxZoom: FIT_MAX_ZOOM },
      attributionControl: { compact: true },
      cooperativeGestures: true,
      dragRotate: false,
      pitchWithRotate: false,
      touchPitch: false,
      maxPitch: 0,
      locale: { 'Map.Title': 'Map of the routes and the forecast for the chosen hour' },
    })
    let ready = false
    // StrictMode's first instance is removed while it loads; its late events must not reach state.
    let removed = false
    instance.touchZoomRotate.disableRotation()
    instance.keyboard.disableRotation()
    instance.addControl(new NavigationControl({ showCompass: false }), 'top-right')
    // The basemap asks for sprite images it does not ship; resolving them keeps the console quiet.
    instance.setMissingStyleImageResolver((id) => {
      if (!instance.hasImage(id)) instance.addImage(id, transparentPixel())
    })
    instance.on('error', (event) => {
      if (removed) return
      if (ready || isTileError(event)) {
        console.warn('The map reported a problem', event.error)
        return
      }
      console.error('The base map could not load', event.error)
      setFailed(true)
    })
    instance.on('load', () => {
      if (removed) return
      try {
        addPlanLayers(instance)
      } catch (error) {
        console.error('The route layers could not be added', error)
        setFailed(true)
        return
      }
      ready = true
      // An early non-fatal error (a sprite, say) must not leave the message over a working map.
      setFailed(false)
      setMap(instance)
    })
    return () => {
      removed = true
      setMap(null)
      instance.remove()
    }
  }, [attempt])

  // A new plan: its data goes in once, and the camera frames it once.
  useEffect(() => {
    if (!map) return
    popupRef.current?.remove()
    showPlan(map, planGeoJson(plan))
    const bounds = planBounds(plan)
    if (bounds) map.fitBounds(bounds, { padding: FIT_PADDING, maxZoom: FIT_MAX_ZOOM })
  }, [map, plan])

  useEffect(() => {
    if (!map) return
    // A popup about another route is stale; a summary of the route just selected stays open.
    if (popupRouteRef.current !== selectedRouteId) popupRef.current?.remove()
    showSelection(map, selectedRouteId)
  }, [map, selectedRouteId])

  // The slider's hot path: two paint properties, no data and no requests.
  useEffect(() => {
    if (!map) return
    showHour(map, hour)
  }, [map, hour])

  useEffect(() => {
    if (!map) return
    const marker = new Marker({ element: createTruckElement() })
    truckRef.current = marker
    return () => {
      marker.remove()
      truckRef.current = null
    }
  }, [map])

  useEffect(() => {
    const marker = truckRef.current
    if (!map || !marker) return
    const position = truckPosition(route, hour)
    if (!position) {
      marker.remove()
      return
    }
    marker.setLngLat(position)
    if (!marker.getElement().isConnected) marker.addTo(map)
  }, [map, route, hour])

  useEffect(() => {
    if (!map) return
    // Relative to the map box, so it never outgrows the phone sheet's small map.
    const popup = new Popup({ closeOnClick: false, maxWidth: 'min(260px, 88%)', offset: 12 })
    popupRef.current = popup
    const fitFrame: FrameHandle = { current: 0 }
    fitFrameRef.current = fitFrame
    const canvas = map.getCanvas()
    // One handler for every layer: per-layer handlers would each fire for a dot and its line.
    const onClick = (event: MapMouseEvent) => {
      const { x, y } = event.point
      const hits = map.queryRenderedFeatures(
        [
          [x - CLICK_SLOP_PX, y - CLICK_SLOP_PX],
          [x + CLICK_SLOP_PX, y + CLICK_SLOP_PX],
        ],
        { layers: CLICKABLE_LAYERS },
      )
      // MapLibre lists hits by layer and draw order, so the nearest is worked out in screen pixels.
      const project: Project = (lngLat) => map.project(lngLat)
      const distance = (hit: MapGeoJSONFeature) => screenDistance(hit.geometry, { x, y }, project)
      // Dots count from their drawn edge, 0 inside; lines from their centre.
      const dotDistance = (hit: MapGeoJSONFeature) =>
        Math.max(0, distance(hit) - CHECKPOINT_DOT_EDGE_PX)
      // Only the selected route's dots open a checkpoint, the nearest centre as dense dots overlap.
      const dot = nearestOf(
        hits.filter((hit) => SELECTED_CHECKPOINT_LAYERS.includes(hit.layer.id)),
        distance,
      )
      const routeHits = hits.flatMap((hit): RouteHit[] => {
        const route: unknown = hit.properties.route
        if (typeof route !== 'string' || CHECKPOINT_LAYERS.includes(hit.layer.id)) return []
        const letter = BADGE_LAYERS.includes(hit.layer.id)
        // Negative inside a letter's disc, so where discs overlap the letter centred nearest wins.
        return [{ route, distance: letter ? distance(hit) - BADGE_EDGE_PX : distance(hit), letter }]
      })
      // The dot keeps the click unless another route's line or letter is nearest of all and nearer.
      const chosen = routeClicked(routeHits, dot ? dotDistance(dot) : Infinity)
      // Nothing but another route's dot: that dot's route.
      const routeId: unknown = chosen ?? (dot ? undefined : hits[0]?.properties.route)
      if (typeof routeId === 'string') {
        selectRoute(routeId)
        openRouteSummary(routeId, event.lngLat, map)
        return
      }
      const dotRoute: unknown = dot?.properties.route
      const index: unknown = dot?.properties.index
      if (typeof dotRoute === 'string' && typeof index === 'number') {
        openCheckpoint(dotRoute, index, map)
        return
      }
      popup.remove()
    }
    const pointer = () => {
      canvas.style.cursor = 'pointer'
    }
    const resetPointer = () => {
      canvas.style.cursor = ''
    }
    // Capture phase: Escape closes an open popup first, before it can close the side panel.
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key !== 'Escape' || !popup.isOpen()) return
      event.stopPropagation()
      popup.remove()
      canvas.focus()
    }
    map.on('click', onClick)
    map.on('mouseenter', CLICKABLE_LAYERS, pointer)
    map.on('mouseleave', CLICKABLE_LAYERS, resetPointer)
    document.addEventListener('keydown', onKeyDown, true)
    return () => {
      document.removeEventListener('keydown', onKeyDown, true)
      map.off('click', onClick)
      map.off('mouseenter', CLICKABLE_LAYERS, pointer)
      map.off('mouseleave', CLICKABLE_LAYERS, resetPointer)
      cancelAnimationFrame(fitFrame.current)
      fitFrameRef.current = null
      popup.remove()
      popupRef.current = null
    }
  }, [map])

  // The container moved in or out of the side panel: resize now rather than on the next observer tick.
  useLayoutEffect(() => {
    if (!map) return
    map.resize()
    if (expanded) map.cooperativeGestures.disable()
    else map.cooperativeGestures.enable()
    // A popup left open moves into a box of another size, so fit it again.
    const popup = popupRef.current
    const frame = fitFrameRef.current
    if (popup?.isOpen() && frame) fitPopup(map, popup, frame)
  }, [map, expanded])

  return (
    <Box sx={{ position: 'absolute', inset: 0 }}>
      <Box ref={containerRef} sx={mapContainerSx} />
      {failed && (
        <Box
          role="alert"
          sx={{
            position: 'absolute',
            inset: 0,
            display: 'grid',
            placeContent: 'center',
            justifyItems: 'center',
            gap: 1.5,
            p: 3,
            textAlign: 'center',
            bgcolor: 'map.canvas',
          }}
        >
          <Typography variant="h5" component="p" sx={{ color: 'text.heading' }}>
            The map could not load
          </Typography>
          <Typography variant="body2" sx={{ color: 'text.secondary', maxWidth: 360 }}>
            The route list, the forecast hour and the checkpoint table still work.
          </Typography>
          <Button
            variant="outlined"
            onClick={() => {
              setFailed(false)
              setAttempt((count) => count + 1)
            }}
          >
            Try again
          </Button>
        </Box>
      )}
    </Box>
  )
}

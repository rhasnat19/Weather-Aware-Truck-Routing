import { act, screen } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { components } from '../../../api/schema'
import { planNoClearRoute } from '../../../test/fixtures/planNoClearRoute'
import { planProvisional } from '../../../test/fixtures/planProvisional'
import { planRecommended } from '../../../test/fixtures/planRecommended'
import { stubApi } from '../../../test/fetchStub'
import {
  FakeMap,
  FakeMarker,
  FakePopup,
  fakeLngLat,
  resetMapLibreMock,
  setWorkerUrl,
} from '../../../test/maplibreMock'
import { renderWithProviders } from '../../../test/renderWithProviders'
import type { RouteMapSlotProps } from '../../../utils/mapSlot'
import {
  BADGE,
  CHECKPOINT_DOT_EDGE_PX,
  CLICKABLE_LAYERS,
  LAYER,
  SOURCE,
  heatColor,
  heatOpacity,
  onRoute,
} from '../utils/mapStyle'
import { RouteMap } from './RouteMap'

vi.mock('maplibre-gl', () => import('../../../test/maplibreMock'))

// Imports run first, so this is what RouteMap's module did on load; restoreMocks clears calls per test.
const workerUrlCalls = [...vi.mocked(setWorkerUrl).mock.calls]

type RoutePlan = components['schemas']['RoutePlan']

function props(overrides: Partial<RouteMapSlotProps> = {}): RouteMapSlotProps {
  return {
    plan: planRecommended,
    selectedRouteId: planRecommended.recommendation.route_id,
    onSelectRoute: vi.fn(),
    hour: 0,
    expanded: false,
    ...overrides,
  }
}

function onlyMap(): FakeMap {
  const live = FakeMap.instances.filter((map) => !map.removed)
  expect(live).toHaveLength(1)
  const [map] = live
  if (!map) throw new Error('No live map')
  return map
}

function loadMap(): FakeMap {
  const map = onlyMap()
  act(() => map.load())
  return map
}

function routeOf(plan: RoutePlan, id: string) {
  const route = plan.routes.find((option) => option.id === id)
  if (!route) throw new Error(`No route ${id} in the fixture`)
  return route
}

function otherRouteId(plan: RoutePlan, id: string): string {
  const other = plan.routes.find((option) => option.id !== id)
  if (!other) throw new Error('The fixture needs a second route')
  return other.id
}

function paintCalls(map: FakeMap, layerId: string, property: string): unknown[] {
  return map.setPaintProperty.mock.calls
    .filter((call: unknown[]) => call[0] === layerId && call[1] === property)
    .map((call: unknown[]) => call[2])
}

function filterCalls(map: FakeMap, layerId: string): unknown[] {
  return map.setFilter.mock.calls
    .filter((call: unknown[]) => call[0] === layerId)
    .map((call: unknown[]) => call[1])
}

function truck(): FakeMarker {
  const live = FakeMarker.instances.filter((marker) => marker.map !== null)
  expect(live).toHaveLength(1)
  const [marker] = live
  if (!marker) throw new Error('No truck marker on the map')
  return marker
}

const CLICKED_AT = { lng: -89.5, lat: 40.1 }
const CLICKED_POINT = { x: 120, y: 80 }

type ScreenXY = [number, number]

interface Hit {
  layer: { id: string }
  properties: Record<string, unknown>
  /** Where a point is drawn, in screen pixels; the click point if neither this nor `path` is given. */
  at?: ScreenXY
  /** The screen pixels a line is drawn through. */
  path?: ScreenXY[]
}

/** Clicks the map, with MapLibre answering `hits` in the order given; features are placed in screen pixels. */
function clickWith(map: FakeMap, hits: Hit[]): void {
  const lngLat = ([x, y]: ScreenXY) => fakeLngLat(x, y)
  map.queryRenderedFeatures.mockReturnValueOnce(
    hits.map(({ at = [CLICKED_POINT.x, CLICKED_POINT.y], path, ...hit }) => ({
      ...hit,
      geometry: path
        ? { type: 'LineString', coordinates: path.map(lngLat) }
        : { type: 'Point', coordinates: lngLat(at) },
    })),
  )
  act(() => map.fire('click', { point: CLICKED_POINT, lngLat: CLICKED_AT }))
}

/** A letter's centre `px` to the left of the click. */
function letterAt(px: number): ScreenXY {
  return [CLICKED_POINT.x - px, CLICKED_POINT.y]
}

/** A dot's centre placed so its drawn edge is `px` from the click, to the right. */
function dotPastEdge(px: number): ScreenXY {
  return [CLICKED_POINT.x + CHECKPOINT_DOT_EDGE_PX + px, CLICKED_POINT.y]
}

/** A horizontal line `dy` px below the click (above it when negative), wide enough to cross the box. */
function lineBeside(dy: number): ScreenXY[] {
  return [
    [CLICKED_POINT.x - 30, CLICKED_POINT.y + dy],
    [CLICKED_POINT.x + 30, CLICKED_POINT.y + dy],
  ]
}

// Fit checks run on the next animation frame, once the popup has its final box.
async function nextFrame(): Promise<void> {
  await act(() => new Promise<void>((resolve) => requestAnimationFrame(() => resolve())))
}

// Boxes measured in Chrome at 360 × 780: the sheet's map, and a summary hanging past its right and bottom.
const SHEET_MAP = new DOMRect(46, 375, 268, 277)
const OVERFLOWING = new DOMRect(146, 525, 236, 206)

/** Makes every fit check see the popup hanging out of the map, so each check pans. */
function popupNeverFits(map: FakeMap): FakePopup {
  const [popup] = FakePopup.instances
  if (!popup || !map.container) throw new Error('Expected a popup and a container')
  vi.spyOn(map.container, 'getBoundingClientRect').mockReturnValue(SHEET_MAP)
  vi.spyOn(popup.element, 'getBoundingClientRect').mockReturnValue(OVERFLOWING)
  return popup
}

async function frames(count: number): Promise<void> {
  for (let frame = 0; frame < count; frame += 1) await nextFrame()
}

function openPopup(): FakePopup | undefined {
  return FakePopup.instances.find((instance) => instance.open)
}

function routeTitle(plan: RoutePlan, id: string): string {
  const option = routeOf(plan, id)
  return option.name ? `Route ${id} · ${option.name}` : `Route ${id}`
}

describe('RouteMap', () => {
  beforeEach(() => {
    resetMapLibreMock()
  })

  it('points MapLibre at the bundled worker when the module loads, before any map exists', () => {
    expect(workerUrlCalls).toEqual([[expect.stringContaining('maplibre-gl-worker.mjs')]])
    expect(FakeMap.instances).toHaveLength(0)
  })

  it('survives StrictMode: one live map, which gets the plan once its style loads', () => {
    renderWithProviders(<RouteMap {...props()} />, { reactStrictMode: true })
    expect(FakeMap.instances).toHaveLength(2)
    expect(FakeMap.instances[0]?.removed).toBe(true)

    const map = loadMap()

    expect([...map.sources.keys()].toSorted()).toEqual(Object.values(SOURCE).toSorted())
    for (const source of map.sources.values()) expect(source.setData).toHaveBeenCalledTimes(1)
    expect(map.fitBounds).toHaveBeenCalledTimes(1)
  })

  it('touches no style before the basemap loads, even as props change', () => {
    const { rerender } = renderWithProviders(<RouteMap {...props()} />)
    const map = onlyMap()

    // The fake throws on style calls before load, so a failure here would surface as an error.
    rerender(<RouteMap {...props({ hour: 6, expanded: true })} />)

    expect(map.addSource).not.toHaveBeenCalled()
    expect(map.setPaintProperty).not.toHaveBeenCalled()
    expect(map.resize).not.toHaveBeenCalled()
  })

  it('adds the heat under the basemap labels and the routes under the place names', () => {
    renderWithProviders(<RouteMap {...props()} />)
    const map = loadMap()

    const heat = map.addLayer.mock.calls.find((call: unknown[]) => {
      const layer = call[0] as { id: string }
      return layer.id === LAYER.heat
    })
    const route = map.addLayer.mock.calls.find((call: unknown[]) => {
      const layer = call[0] as { id: string }
      return layer.id === LAYER.selectedRoute
    })
    expect(heat?.[1]).toBe('water_name')
    expect(route?.[1]).toBe('place_town')
  })

  it('moves through the hours with paint changes only: no setData and no request', () => {
    const api = stubApi({})
    const { rerender } = renderWithProviders(<RouteMap {...props()} />)
    const map = loadMap()
    const dataCalls = map.setDataCalls()

    for (const hour of [1, 2, 12, 30, 48]) rerender(<RouteMap {...props({ hour })} />)

    expect(map.setDataCalls()).toBe(dataCalls)
    expect(api.fetchMock).not.toHaveBeenCalled()
    expect(map.fitBounds).toHaveBeenCalledTimes(1)
    expect(paintCalls(map, LAYER.heat, 'circle-color').at(-1)).toEqual(heatColor(48))
    expect(paintCalls(map, LAYER.heat, 'circle-opacity').at(-1)).toEqual(heatOpacity(48))
    expect(FakeMap.instances).toHaveLength(1)
  })

  it('moves the truck to the selected route’s position for the hour', () => {
    const plan = planRecommended
    const routeId = plan.recommendation.route_id
    const at = routeOf(plan, routeId).hourly[3]
    if (!at) throw new Error('The fixture has no hour 3')
    const { rerender } = renderWithProviders(<RouteMap {...props()} />)
    loadMap()

    rerender(<RouteMap {...props({ hour: 3 })} />)

    expect(truck().lngLat).toEqual([at.lon, at.lat])
    expect(FakeMarker.instances).toHaveLength(1)
  })

  it('switches the highlighted route with filters, not new data', () => {
    const plan = planRecommended
    const first = plan.recommendation.route_id
    const second = otherRouteId(plan, first)
    const { rerender } = renderWithProviders(<RouteMap {...props()} />)
    const map = loadMap()
    const dataCalls = map.setDataCalls()

    rerender(<RouteMap {...props({ selectedRouteId: second })} />)

    expect(map.setDataCalls()).toBe(dataCalls)
    expect(filterCalls(map, LAYER.selectedRoute).at(-1)).toEqual(onRoute(second))
    expect(map.fitBounds).toHaveBeenCalledTimes(1)
  })

  it('puts a new plan’s data in once and frames it once', () => {
    const { rerender } = renderWithProviders(<RouteMap {...props()} />)
    const map = loadMap()

    rerender(
      <RouteMap
        {...props({
          plan: planNoClearRoute,
          selectedRouteId: planNoClearRoute.recommendation.route_id,
        })}
      />,
    )

    for (const source of map.sources.values()) expect(source.setData).toHaveBeenCalledTimes(2)
    expect(map.fitBounds).toHaveBeenCalledTimes(2)
    expect(FakeMap.instances).toHaveLength(1)
  })

  it('selects a route when its line is clicked', () => {
    const plan = planRecommended
    const other = otherRouteId(plan, plan.recommendation.route_id)
    const onSelectRoute = vi.fn()
    renderWithProviders(<RouteMap {...props({ onSelectRoute })} />)
    const map = loadMap()

    clickWith(map, [{ layer: { id: LAYER.routeHit }, properties: { route: other } }])

    expect(onSelectRoute).toHaveBeenCalledWith(other)
    expect(openPopup()?.lngLat).toEqual(CLICKED_AT)
    expect(openPopup()?.content?.textContent).toContain(routeTitle(plan, other))
  })

  it('shows the selected route’s summary on a click on its line, without selecting again or fetching', () => {
    const api = stubApi({})
    const plan = planRecommended
    const selected = plan.recommendation.route_id
    const onSelectRoute = vi.fn()
    renderWithProviders(<RouteMap {...props({ onSelectRoute })} />)
    const map = loadMap()

    clickWith(map, [{ layer: { id: LAYER.selectedRoute }, properties: { route: selected } }])

    expect(onSelectRoute).not.toHaveBeenCalled()
    expect(openPopup()?.content?.textContent).toContain(routeTitle(plan, selected))
    expect(api.fetchMock).not.toHaveBeenCalled()
  })

  it('treats a click on a route’s letter like a click on its line', () => {
    const plan = planRecommended
    const other = otherRouteId(plan, plan.recommendation.route_id)
    const onSelectRoute = vi.fn()
    renderWithProviders(<RouteMap {...props({ onSelectRoute })} />)
    const map = loadMap()

    clickWith(map, [{ layer: { id: LAYER.badgeLabels }, properties: { route: other } }])

    expect(onSelectRoute).toHaveBeenCalledWith(other)
    expect(openPopup()?.content?.textContent).toContain(routeTitle(plan, other))
  })

  it('keeps a route summary open as its route becomes selected, but closes a stale checkpoint popup', () => {
    const plan = planRecommended
    const first = plan.recommendation.route_id
    const other = otherRouteId(plan, first)
    const { rerender } = renderWithProviders(<RouteMap {...props()} />)
    const map = loadMap()

    clickWith(map, [{ layer: { id: LAYER.routeHit }, properties: { route: other } }])
    rerender(<RouteMap {...props({ selectedRouteId: other })} />)
    expect(openPopup()?.content?.textContent).toContain(routeTitle(plan, other))

    clickWith(map, [{ layer: { id: LAYER.checkpoints }, properties: { route: other, index: 1 } }])
    rerender(<RouteMap {...props({ selectedRouteId: first })} />)
    expect(openPopup()).toBeUndefined()
  })

  it('pans the map when a popup opens past its edge, as on the phone sheet’s small map', async () => {
    const plan = planRecommended
    renderWithProviders(<RouteMap {...props()} />)
    const map = loadMap()
    const [popup] = FakePopup.instances
    if (!popup || !map.container) throw new Error('Expected a popup and a container')
    // Boxes measured in Chrome at 360 × 780: the map, and a summary hanging past its right and bottom edges.
    vi.spyOn(map.container, 'getBoundingClientRect').mockReturnValue(new DOMRect(46, 375, 268, 277))
    vi.spyOn(popup.element, 'getBoundingClientRect')
      .mockReturnValueOnce(new DOMRect(146, 525, 236, 206))
      .mockReturnValue(new DOMRect(70, 438, 236, 206))

    clickWith(map, [
      { layer: { id: LAYER.routeHit }, properties: { route: plan.recommendation.route_id } },
    ])

    expect(map.panBy).not.toHaveBeenCalled()
    await nextFrame()
    await nextFrame()

    expect(map.panBy).toHaveBeenCalledTimes(1)
    expect(map.panBy).toHaveBeenCalledWith([76, 87], { duration: 0 })
  })

  it('pans at most twice for a popup that never fits', async () => {
    renderWithProviders(<RouteMap {...props()} />)
    const map = loadMap()
    popupNeverFits(map)

    clickWith(map, [
      {
        layer: { id: LAYER.routeHit },
        properties: { route: planRecommended.recommendation.route_id },
      },
    ])
    await frames(4)

    expect(map.panBy).toHaveBeenCalledTimes(2)
  })

  it('skips the fit when the popup closes before the next frame', async () => {
    renderWithProviders(<RouteMap {...props()} />)
    const map = loadMap()
    popupNeverFits(map)
    clickWith(map, [
      {
        layer: { id: LAYER.routeHit },
        properties: { route: planRecommended.recommendation.route_id },
      },
    ])

    clickWith(map, [])
    await frames(3)

    expect(map.panBy).not.toHaveBeenCalled()
  })

  it('skips the fit once the map is unmounted', async () => {
    const { unmount } = renderWithProviders(<RouteMap {...props()} />)
    const map = loadMap()
    popupNeverFits(map)
    clickWith(map, [
      {
        layer: { id: LAYER.routeHit },
        properties: { route: planRecommended.recommendation.route_id },
      },
    ])

    unmount()
    await frames(3)

    expect(map.panBy).not.toHaveBeenCalled()
  })

  it('replaces a pending fit when a second popup opens, instead of running two', async () => {
    renderWithProviders(<RouteMap {...props()} />)
    const map = loadMap()
    popupNeverFits(map)
    const route = {
      layer: { id: LAYER.routeHit },
      properties: { route: planRecommended.recommendation.route_id },
    }

    clickWith(map, [route])
    clickWith(map, [route])
    await frames(4)

    expect(map.panBy).toHaveBeenCalledTimes(2)
  })

  it('fits an open popup again after the map moves into the side panel', async () => {
    const { rerender } = renderWithProviders(<RouteMap {...props()} />)
    const map = loadMap()
    const [popup] = FakePopup.instances
    if (!popup || !map.container) throw new Error('Expected a popup and a container')
    vi.spyOn(map.container, 'getBoundingClientRect').mockReturnValue(SHEET_MAP)
    const popupBox = vi
      .spyOn(popup.element, 'getBoundingClientRect')
      .mockReturnValue(new DOMRect(70, 438, 236, 206))
    clickWith(map, [
      {
        layer: { id: LAYER.routeHit },
        properties: { route: planRecommended.recommendation.route_id },
      },
    ])
    await frames(2)
    expect(map.panBy).not.toHaveBeenCalled()

    popupBox.mockReturnValue(OVERFLOWING)
    rerender(<RouteMap {...props({ expanded: true })} />)
    await nextFrame()

    expect(map.panBy).toHaveBeenCalledWith([76, 87], { duration: 0 })
  })

  it('closes a route summary when a different route is picked elsewhere, such as the route cards', () => {
    const plan = planRecommended
    const first = plan.recommendation.route_id
    const other = otherRouteId(plan, first)
    const { rerender } = renderWithProviders(<RouteMap {...props()} />)
    const map = loadMap()
    clickWith(map, [{ layer: { id: LAYER.routeHit }, properties: { route: other } }])
    rerender(<RouteMap {...props({ selectedRouteId: other })} />)
    expect(openPopup()).toBeDefined()

    rerender(<RouteMap {...props({ selectedRouteId: first })} />)

    expect(openPopup()).toBeUndefined()
  })

  it('closes any popup on a click on empty map', () => {
    const plan = planRecommended
    renderWithProviders(<RouteMap {...props()} />)
    const map = loadMap()
    clickWith(map, [
      { layer: { id: LAYER.routeHit }, properties: { route: plan.recommendation.route_id } },
    ])
    expect(openPopup()).toBeDefined()

    clickWith(map, [])

    expect(openPopup()).toBeUndefined()
  })

  it('opens another route’s summary, never a checkpoint, on a click on its dot; a second click opens the checkpoint', () => {
    const plan = planRecommended
    const first = plan.recommendation.route_id
    const other = otherRouteId(plan, first)
    const checkpoint = routeOf(plan, other).checkpoints[2]
    if (!checkpoint) throw new Error('The fixture needs a third checkpoint')
    const onSelectRoute = vi.fn()
    const { rerender } = renderWithProviders(<RouteMap {...props({ onSelectRoute })} />)
    const map = loadMap()

    clickWith(map, [
      { layer: { id: LAYER.otherCheckpoints }, properties: { route: other, index: 2 } },
    ])
    rerender(<RouteMap {...props({ onSelectRoute, selectedRouteId: other })} />)

    expect(onSelectRoute).toHaveBeenCalledWith(other)
    expect(openPopup()?.lngLat).toEqual(CLICKED_AT)
    expect(openPopup()?.content?.textContent).toContain(routeTitle(plan, other))
    expect(openPopup()?.content?.textContent).not.toContain(`on Route ${other}`)

    // Now selected, the same dot is drawn by the selected route's layer.
    clickWith(map, [{ layer: { id: LAYER.checkpoints }, properties: { route: other, index: 2 } }])

    expect(openPopup()?.lngLat).toEqual([checkpoint.lon, checkpoint.lat])
    expect(openPopup()?.content?.textContent).toContain(`on Route ${other}`)
  })

  it('prefers the selected route’s dot anywhere in the 8 px box over another route’s nearer dot', () => {
    const plan = planRecommended
    const selected = plan.recommendation.route_id
    const other = otherRouteId(plan, selected)
    const onSelectRoute = vi.fn()
    renderWithProviders(<RouteMap {...props({ onSelectRoute })} />)
    const map = loadMap()

    // Another route's dot right under the click, the selected route's 7 px away.
    clickWith(map, [
      { layer: { id: LAYER.otherCheckpoints }, properties: { route: other, index: 1 } },
      {
        layer: { id: LAYER.checkpoints },
        properties: { route: selected, index: 1 },
        at: [127, 80],
      },
    ])

    expect(onSelectRoute).not.toHaveBeenCalled()
    expect(openPopup()?.content?.textContent).toContain(`on Route ${selected}`)
  })

  it('opens the selected route’s dot nearest the click when its neighbours fall in the 8 px box too', () => {
    const plan = planRecommended
    const selected = plan.recommendation.route_id
    const checkpoint = routeOf(plan, selected).checkpoints[1]
    if (!checkpoint) throw new Error('The fixture needs a second checkpoint')
    renderWithProviders(<RouteMap {...props()} />)
    const map = loadMap()

    // The neighbour comes first, as the dot drawn on top does in MapLibre's list.
    clickWith(map, [
      {
        layer: { id: LAYER.checkpoints },
        properties: { route: selected, index: 2 },
        at: [126, 80],
      },
      {
        layer: { id: LAYER.checkpoints },
        properties: { route: selected, index: 1 },
        at: [121, 81],
      },
    ])

    expect(openPopup()?.lngLat).toEqual([checkpoint.lon, checkpoint.lat])
  })

  it('opens the dot centred nearest the click where dense dots overlap and the click is inside both', () => {
    const plan = planRecommended
    const selected = plan.recommendation.route_id
    const checkpoint = routeOf(plan, selected).checkpoints[1]
    if (!checkpoint) throw new Error('The fixture needs a second checkpoint')
    renderWithProviders(<RouteMap {...props()} />)
    const map = loadMap()

    // 4.5 px apart, as on a 10-mile plan at the default fit; the neighbour is listed first.
    clickWith(map, [
      {
        layer: { id: LAYER.checkpoints },
        properties: { route: selected, index: 2 },
        at: [124.5, 80],
      },
      {
        layer: { id: LAYER.checkpoints },
        properties: { route: selected, index: 1 },
        at: [121, 80],
      },
    ])

    expect(openPopup()?.lngLat).toEqual([checkpoint.lon, checkpoint.lat])
  })

  it.each([
    ['line', LAYER.otherRoutes],
    ['letter', LAYER.badgeLabels],
  ])(
    'opens the summary of the route whose %s is under the click, not of a third route whose dot is drawn above it',
    (_, layerId) => {
      const plan = planRecommended
      const [lineRoute, dotRoute] = plan.routes
        .map((option) => option.id)
        .filter((id) => id !== plan.recommendation.route_id)
      if (!lineRoute || !dotRoute) throw new Error('The fixture needs three routes')
      const onSelectRoute = vi.fn()
      renderWithProviders(<RouteMap {...props({ onSelectRoute })} />)
      const map = loadMap()

      clickWith(map, [
        { layer: { id: LAYER.otherCheckpoints }, properties: { route: dotRoute, index: 1 } },
        { layer: { id: layerId }, properties: { route: lineRoute } },
      ])

      expect(onSelectRoute).toHaveBeenCalledWith(lineRoute)
      expect(openPopup()?.content?.textContent).toContain(routeTitle(plan, lineRoute))
    },
  )

  it('looks for what was clicked in the 8 px box around the click, on every clickable layer', () => {
    renderWithProviders(<RouteMap {...props()} />)
    const map = loadMap()

    clickWith(map, [])

    const { x, y } = CLICKED_POINT
    expect(map.queryRenderedFeatures).toHaveBeenCalledWith(
      [
        [x - 8, y - 8],
        [x + 8, y + 8],
      ],
      { layers: CLICKABLE_LAYERS },
    )
  })

  it('selects the route whose line is nearest the click, not the one MapLibre lists first', () => {
    const plan = planRecommended
    const [near, far] = plan.routes
      .map((option) => option.id)
      .filter((id) => id !== plan.recommendation.route_id)
    if (!near || !far) throw new Error('The fixture needs three routes')
    const onSelectRoute = vi.fn()
    renderWithProviders(<RouteMap {...props({ onSelectRoute })} />)
    const map = loadMap()

    // The click is on one line; MapLibre lists first the other route's line, 4 px away.
    clickWith(map, [
      { layer: { id: LAYER.routeHit }, properties: { route: far }, path: lineBeside(4) },
      { layer: { id: LAYER.routeHit }, properties: { route: near }, path: lineBeside(0) },
    ])

    expect(onSelectRoute).toHaveBeenCalledWith(near)
    expect(openPopup()?.content?.textContent).toContain(routeTitle(plan, near))
  })

  it('selects a route by its letter when the click is on the disc, even with another line nearer its centre', () => {
    const plan = planRecommended
    const [lettered, lined] = plan.routes
      .map((option) => option.id)
      .filter((id) => id !== plan.recommendation.route_id)
    if (!lettered || !lined) throw new Error('The fixture needs three routes')
    const onSelectRoute = vi.fn()
    renderWithProviders(<RouteMap {...props({ onSelectRoute })} />)
    const map = loadMap()

    // Inside the 15 px disc, 10 px from its centre; another route's line passes 4 px away.
    clickWith(map, [
      { layer: { id: LAYER.routeHit }, properties: { route: lined }, path: lineBeside(4) },
      {
        layer: { id: LAYER.badgeLabels },
        properties: { route: lettered },
        at: [CLICKED_POINT.x + 10, CLICKED_POINT.y],
      },
    ])

    expect(onSelectRoute).toHaveBeenCalledWith(lettered)
    expect(openPopup()?.content?.textContent).toContain(routeTitle(plan, lettered))
  })

  it('gives a click on a road two routes share to the selected one, which is drawn on top', () => {
    const plan = planRecommended
    const selected = plan.recommendation.route_id
    const other = otherRouteId(plan, selected)
    const onSelectRoute = vi.fn()
    renderWithProviders(<RouteMap {...props({ onSelectRoute })} />)
    const map = loadMap()

    clickWith(map, [
      { layer: { id: LAYER.routeHit }, properties: { route: other }, path: lineBeside(3) },
      { layer: { id: LAYER.routeHit }, properties: { route: selected }, path: lineBeside(3) },
    ])

    expect(onSelectRoute).not.toHaveBeenCalled()
    expect(openPopup()?.content?.textContent).toContain(routeTitle(plan, selected))
  })

  describe('a selected route’s dot against another route’s line', () => {
    const plan = planRecommended
    const selected = plan.recommendation.route_id
    const other = otherRouteId(plan, selected)

    function clickNear(dotPx: number, line: { route: string; dy: number }) {
      const onSelectRoute = vi.fn()
      renderWithProviders(<RouteMap {...props({ onSelectRoute })} />)
      const map = loadMap()
      clickWith(map, [
        {
          layer: { id: LAYER.checkpoints },
          properties: { route: selected, index: 1 },
          at: dotPastEdge(dotPx),
        },
        {
          layer: { id: LAYER.routeHit },
          properties: { route: line.route },
          path: lineBeside(line.dy),
        },
      ])
      return onSelectRoute
    }

    it('selects the other route for a click on its line, with the dot’s edge 3 px away', () => {
      const onSelectRoute = clickNear(3, { route: other, dy: 0 })

      expect(onSelectRoute).toHaveBeenCalledWith(other)
      expect(openPopup()?.content?.textContent).toContain(routeTitle(plan, other))
    })

    it('opens the checkpoint for a click inside the dot, with the other line 3 px away', () => {
      const onSelectRoute = clickNear(-2, { route: other, dy: 3 })

      expect(onSelectRoute).not.toHaveBeenCalled()
      expect(openPopup()?.content?.textContent).toContain(`on Route ${selected}`)
    })

    it('opens the checkpoint for a click on the selected route’s own line, with the dot 6 px away', () => {
      const onSelectRoute = clickNear(6, { route: selected, dy: 0 })

      expect(onSelectRoute).not.toHaveBeenCalled()
      expect(openPopup()?.content?.textContent).toContain(`on Route ${selected}`)
    })

    it('keeps a click on the selected route’s own line for its dot, with another route’s line 0.5 px away', () => {
      const onSelectRoute = vi.fn()
      renderWithProviders(<RouteMap {...props({ onSelectRoute })} />)
      const map = loadMap()

      clickWith(map, [
        {
          layer: { id: LAYER.checkpoints },
          properties: { route: selected, index: 1 },
          at: dotPastEdge(3),
        },
        { layer: { id: LAYER.routeHit }, properties: { route: other }, path: lineBeside(0.5) },
        { layer: { id: LAYER.routeHit }, properties: { route: selected }, path: lineBeside(0) },
      ])

      expect(onSelectRoute).not.toHaveBeenCalled()
      expect(openPopup()?.content?.textContent).toContain(`on Route ${selected}`)
    })

    it('gives an exact tie between the dot’s edge and the other line to the checkpoint', () => {
      const onSelectRoute = clickNear(3, { route: other, dy: 3 })

      expect(onSelectRoute).not.toHaveBeenCalled()
      expect(openPopup()?.content?.textContent).toContain(`on Route ${selected}`)
    })
  })

  describe('a route’s letter, drawn over the dots', () => {
    const plan = planRecommended
    const selected = plan.recommendation.route_id
    const other = otherRouteId(plan, selected)
    const selectedDot = (at: ScreenXY): Hit => ({
      layer: { id: LAYER.checkpoints },
      properties: { route: selected, index: 1 },
      at,
    })
    const letter = (route: string, at: ScreenXY): Hit => ({
      layer: { id: LAYER.badgeDiscs },
      properties: { route },
      at,
    })

    function clickOn(hits: Hit[]) {
      const onSelectRoute = vi.fn()
      renderWithProviders(<RouteMap {...props({ onSelectRoute })} />)
      clickWith(loadMap(), hits)
      return onSelectRoute
    }

    it('opens the selected route’s summary for a click inside its letter, with one of its dots centred 3 px away', () => {
      const onSelectRoute = clickOn([
        selectedDot([CLICKED_POINT.x + 3, CLICKED_POINT.y]),
        letter(selected, letterAt(5)),
      ])

      expect(onSelectRoute).not.toHaveBeenCalled()
      expect(openPopup()?.content?.textContent).toContain(routeTitle(plan, selected))
      expect(openPopup()?.content?.textContent).not.toContain(`on Route ${selected}`)
    })

    it('selects another route for a click inside its letter, with a selected dot centred under the click', () => {
      const onSelectRoute = clickOn([
        selectedDot([CLICKED_POINT.x, CLICKED_POINT.y]),
        letter(other, letterAt(6)),
      ])

      expect(onSelectRoute).toHaveBeenCalledWith(other)
      expect(openPopup()?.content?.textContent).toContain(routeTitle(plan, other))
    })

    it('opens the checkpoint for a click on a dot’s visible part just outside the letter’s disc', () => {
      const onSelectRoute = clickOn([
        selectedDot([CLICKED_POINT.x + 2, CLICKED_POINT.y]),
        letter(selected, letterAt(BADGE.radius + BADGE.stroke + 1)),
      ])

      expect(onSelectRoute).not.toHaveBeenCalled()
      expect(openPopup()?.content?.textContent).toContain(`on Route ${selected}`)
    })

    it('picks the letter centred nearest where two discs overlap, as on the phone’s small map', () => {
      const [first, second] = plan.routes.map((option) => option.id).filter((id) => id !== selected)
      if (!first || !second) throw new Error('The fixture needs three routes')
      // 15 px apart: the click on one letter's centre is inside the other's disc too, listed first.
      const onSelectRoute = clickOn([
        letter(first, letterAt(14)),
        letter(second, [CLICKED_POINT.x + 1, CLICKED_POINT.y]),
      ])

      expect(onSelectRoute).toHaveBeenCalledWith(second)
      expect(openPopup()?.content?.textContent).toContain(routeTitle(plan, second))
    })

    it('selects another route by its letter just outside the disc when that is nearer than a selected dot', () => {
      const onSelectRoute = clickOn([
        selectedDot(dotPastEdge(4)),
        letter(other, letterAt(BADGE.radius + BADGE.stroke + 2)),
      ])

      expect(onSelectRoute).toHaveBeenCalledWith(other)
      expect(openPopup()?.content?.textContent).toContain(routeTitle(plan, other))
    })

    it('counts a click on the letter’s stroke ring, outside its radius, as inside the letter', () => {
      const onSelectRoute = clickOn([
        selectedDot([CLICKED_POINT.x, CLICKED_POINT.y]),
        letter(other, letterAt(BADGE.radius + BADGE.stroke / 2)),
      ])

      expect(onSelectRoute).toHaveBeenCalledWith(other)
      expect(openPopup()?.content?.textContent).toContain(routeTitle(plan, other))
    })
  })

  it('opens the no-forecast popup for a click on the selected route’s hollow ring', () => {
    const plan = planProvisional
    const selected = plan.recommendation.route_id
    const index = routeOf(plan, selected).checkpoints.findIndex((c) => c.risk_level === null)
    const checkpoint = routeOf(plan, selected).checkpoints[index]
    if (!checkpoint) throw new Error('The fixture needs a checkpoint with no forecast')
    const onSelectRoute = vi.fn()
    renderWithProviders(<RouteMap {...props({ plan, selectedRouteId: selected, onSelectRoute })} />)
    const map = loadMap()

    clickWith(map, [
      { layer: { id: LAYER.unknownCheckpoints }, properties: { route: selected, index } },
      { layer: { id: LAYER.selectedRoute }, properties: { route: selected } },
    ])

    expect(onSelectRoute).not.toHaveBeenCalled()
    expect(openPopup()?.lngLat).toEqual([checkpoint.lon, checkpoint.lat])
    expect(openPopup()?.content?.textContent).toContain('No forecast')
    expect(openPopup()?.content?.textContent).toContain(checkpoint.reason)
  })

  it('sets how soon other routes’ dots appear once per plan, never on an hour change', () => {
    const { rerender } = renderWithProviders(<RouteMap {...props()} />)
    const map = loadMap()
    const calls = () => paintCalls(map, LAYER.otherCheckpoints, 'circle-opacity').length
    expect(calls()).toBe(1)

    for (const hour of [1, 12, 48]) rerender(<RouteMap {...props({ hour })} />)

    expect(calls()).toBe(1)
  })

  it('opens a popup with the checkpoint’s mile, arrival, level and reason', () => {
    const plan = planRecommended
    const routeId = plan.recommendation.route_id
    const index = 2
    const checkpoint = routeOf(plan, routeId).checkpoints[index]
    if (!checkpoint) throw new Error('The fixture has no third checkpoint')
    const onSelectRoute = vi.fn()
    renderWithProviders(<RouteMap {...props({ onSelectRoute })} />)
    const map = loadMap()

    clickWith(map, [
      { layer: { id: LAYER.checkpoints }, properties: { route: routeId, index } },
      { layer: { id: LAYER.routeHit }, properties: { route: routeId } },
    ])

    const popup = FakePopup.instances.find((instance) => instance.open)
    expect(popup?.lngLat).toEqual([checkpoint.lon, checkpoint.lat])
    expect(popup?.content?.textContent).toContain(`Mile ${Math.round(checkpoint.mile)}`)
    expect(popup?.content?.textContent).toContain(checkpoint.reason)
    expect(onSelectRoute).not.toHaveBeenCalled()
  })

  it('closes an open checkpoint popup with Escape before anything else hears it', async () => {
    const plan = planRecommended
    const routeId = plan.recommendation.route_id
    const { user } = renderWithProviders(<RouteMap {...props()} />)
    const map = loadMap()
    clickWith(map, [{ layer: { id: LAYER.checkpoints }, properties: { route: routeId, index: 1 } }])
    const popup = FakePopup.instances.find((instance) => instance.open)
    if (!popup) throw new Error('No popup opened')
    const pageEscape = vi.fn()
    document.addEventListener('keydown', pageEscape)

    await user.keyboard('{Escape}')
    expect(popup.open).toBe(false)
    expect(pageEscape).not.toHaveBeenCalled()

    await user.keyboard('{Escape}')
    expect(pageEscape).toHaveBeenCalledTimes(1)
    document.removeEventListener('keydown', pageEscape)
  })

  it('explains a basemap that fails to load, and tries again with a new map', async () => {
    const { user } = renderWithProviders(<RouteMap {...props()} />)
    const failing = onlyMap()
    vi.spyOn(console, 'error').mockImplementation(() => {})

    act(() => failing.fire('error', { error: new Error('Failed to fetch the style') }))

    expect(screen.getByRole('alert')).toHaveTextContent('The map could not load')
    await user.click(screen.getByRole('button', { name: 'Try again' }))
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    expect(failing.removed).toBe(true)
    expect(onlyMap()).not.toBe(failing)
  })

  it('ignores late errors from the instance StrictMode removed', () => {
    renderWithProviders(<RouteMap {...props()} />, { reactStrictMode: true })
    const removed = FakeMap.instances[0]
    if (!removed?.removed) throw new Error('Expected StrictMode to remove the first map')

    act(() => removed.fire('error', { error: new Error('aborted style request') }))

    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('clears the message when the map loads after an early, non-fatal error', () => {
    renderWithProviders(<RouteMap {...props()} />)
    const map = onlyMap()
    vi.spyOn(console, 'error').mockImplementation(() => {})

    act(() => map.fire('error', { error: new Error('sprite missing') }))
    expect(screen.getByRole('alert')).toBeInTheDocument()
    act(() => map.load())

    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    expect(map.sources.size).toBeGreaterThan(0)
  })

  it('keeps going when a single tile fails after the map has loaded', () => {
    renderWithProviders(<RouteMap {...props()} />)
    const map = loadMap()
    vi.spyOn(console, 'warn').mockImplementation(() => {})

    act(() => map.fire('error', { error: new Error('tile 404'), sourceId: 'openmaptiles' }))

    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('resizes the same map when it moves into the side panel and back', () => {
    const { rerender } = renderWithProviders(<RouteMap {...props()} />)
    const map = loadMap()
    const resizes = map.resize.mock.calls.length

    rerender(<RouteMap {...props({ expanded: true })} />)
    expect(map.resize).toHaveBeenCalledTimes(resizes + 1)
    expect(map.cooperativeGestures.disable).toHaveBeenCalled()

    rerender(<RouteMap {...props({ expanded: false })} />)
    expect(map.resize).toHaveBeenCalledTimes(resizes + 2)
    expect(FakeMap.instances).toHaveLength(1)
  })

  it('stands in a transparent pixel for sprite images the basemap lacks', () => {
    renderWithProviders(<RouteMap {...props()} />)
    const map = onlyMap()
    const resolve: unknown = map.setMissingStyleImageResolver.mock.calls[0]?.[0]
    if (typeof resolve !== 'function') throw new Error('No missing-image resolver was set')

    resolve('circle-11')

    expect(map.addImage).toHaveBeenCalledWith('circle-11', {
      width: 1,
      height: 1,
      data: new Uint8Array(4),
    })
  })

  it('removes the map when it unmounts', () => {
    const { unmount } = renderWithProviders(<RouteMap {...props()} />)
    const map = loadMap()

    unmount()

    expect(map.removed).toBe(true)
  })
})

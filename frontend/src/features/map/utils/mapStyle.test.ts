import type { LayerSpecification } from 'maplibre-gl'
import { describe, expect, it } from 'vitest'
import { BASEMAP_LAYERS } from '../../../test/maplibreMock'
import { NO_FORECAST, RISK_LEVELS, riskDisplay } from '../../../utils/riskDisplay'
import {
  BADGE,
  BADGE_EDGE_PX,
  CHECKPOINT_DOT,
  CHECKPOINT_DOT_EDGE_PX,
  HEAT_RADIUS,
  LAYER,
  MAP_COLORS,
  badgePaint,
  heatColor,
  heatOpacity,
  layerAnchors,
  otherCheckpointMinZoom,
  otherCheckpointOpacity,
  placeLabelColors,
  planLayers,
  selectionFilters,
} from './mapStyle'

const basemap = BASEMAP_LAYERS as unknown as LayerSpecification[]

describe('heat paint', () => {
  it('reads the chosen hour’s property and colours each level from the shared mapping', () => {
    expect(heatColor(12)).toEqual([
      'match',
      ['get', 'h12'],
      ...RISK_LEVELS.flatMap((level, index) => [index, riskDisplay(level).fill]),
      NO_FORECAST.heat,
    ])
  })

  it('leaves Low clear, tints no forecast, and scales everything by the cell’s fade', () => {
    expect(heatOpacity(30)).toEqual([
      '*',
      ['get', 'fade'],
      [
        'match',
        ['get', 'h30'],
        ...RISK_LEVELS.flatMap((level, index) => [index, riskDisplay(level).heatOpacity]),
        NO_FORECAST.heatOpacity,
      ],
    ])
    expect(riskDisplay('low').heatOpacity).toBe(0)
  })

  it('never draws a cell with no forecast as clear, nor in a risk colour', () => {
    // Index -1 (no forecast) falls through to the match fallback in both expressions.
    const colour = heatColor(0).at(-1)
    const opacity = heatOpacity(0)[2]
    expect(NO_FORECAST.heatOpacity).toBeGreaterThan(0)
    expect(Array.isArray(opacity) && opacity.at(-1)).toBe(NO_FORECAST.heatOpacity)
    expect(colour).toBe(NO_FORECAST.line)
    expect(RISK_LEVELS.map((level) => riskDisplay(level).fill)).not.toContain(colour)
  })

  it('doubles the blob radius with each zoom level from the cell’s zoom-0 radius', () => {
    expect(HEAT_RADIUS).toEqual([
      'interpolate',
      ['exponential', 2],
      ['zoom'],
      0,
      ['get', 'r0'],
      22,
      ['*', ['get', 'r0'], 4_194_304],
    ])
  })
})

describe('sizes the click rule measures', () => {
  const circle = (id: string) => {
    const found = planLayers(layerAnchors(basemap)).find(({ layer: spec }) => spec.id === id)
    return found?.layer.type === 'circle' ? found.layer.paint : undefined
  }

  it('draws the letter discs and the selected route’s dots at the sizes clicks are measured against', () => {
    expect(circle(LAYER.badgeDiscs)?.['circle-radius']).toBe(BADGE.radius)
    expect(circle(LAYER.badgeDiscs)?.['circle-stroke-width']).toBe(BADGE.stroke)
    expect(BADGE_EDGE_PX).toBe(BADGE.radius + BADGE.stroke)
    expect(circle(LAYER.checkpoints)?.['circle-radius']).toBe(CHECKPOINT_DOT.radius)
    expect(circle(LAYER.checkpoints)?.['circle-stroke-width']).toBe(CHECKPOINT_DOT.stroke)
    expect(CHECKPOINT_DOT_EDGE_PX).toBe(CHECKPOINT_DOT.radius + CHECKPOINT_DOT.stroke)
  })
})

describe('other routes’ checkpoints', () => {
  const layer = () => {
    const found = planLayers(layerAnchors(basemap)).find(
      ({ layer: spec }) => spec.id === LAYER.otherCheckpoints,
    )
    return found?.layer.type === 'circle' ? found.layer : undefined
  }

  it('shows the checkpoints of every route but the selected one', () => {
    expect(selectionFilters('B')[LAYER.otherCheckpoints]).toEqual(['!=', ['get', 'route'], 'B'])
  })

  it('draws them over the faded lines but under the selected route’s casing', () => {
    const order = planLayers(layerAnchors(basemap)).map(({ layer: spec }) => spec.id)
    expect(order.indexOf(LAYER.otherCheckpoints)).toBe(order.indexOf(LAYER.otherRoutes) + 1)
    expect(order.indexOf(LAYER.otherCheckpoints)).toBeLessThan(order.indexOf(LAYER.selectedCasing))
    expect(order.indexOf(LAYER.otherCheckpoints)).toBeLessThan(order.indexOf(LAYER.checkpoints))
  })

  it('colours them by the API’s level and draws no forecast as a hollow grey ring', () => {
    const paint = layer()?.paint
    expect(paint?.['circle-color']).toEqual([
      'case',
      ['<', ['get', 'level'], 0],
      MAP_COLORS.unknownCheckpointFill,
      [
        'match',
        ['get', 'level'],
        ...RISK_LEVELS.flatMap((level, index) => [index, riskDisplay(level).fill]),
        'transparent',
      ],
    ])
    expect(paint?.['circle-stroke-color']).toEqual([
      'case',
      ['<', ['get', 'level'], 0],
      MAP_COLORS.unknownCheckpointRing,
      MAP_COLORS.checkpointStroke,
    ])
  })

  it('makes them smaller than the selected route’s checkpoints', () => {
    const selected = planLayers(layerAnchors(basemap)).find(
      ({ layer: spec }) => spec.id === LAYER.checkpoints,
    )
    const selectedRadius =
      selected?.layer.type === 'circle' ? selected.layer.paint?.['circle-radius'] : undefined
    // At the largest zoom stop the other dots reach 3.5 px; the selected ones are always 4 px.
    expect(selectedRadius).toBe(4)
    expect(layer()?.paint?.['circle-radius']).toEqual([
      'interpolate',
      ['linear'],
      ['zoom'],
      5,
      2,
      9,
      3.5,
    ])
  })

  it('shows them from the zoom at which they sit 12 px apart, fading in over half a level', () => {
    const latitude = 41
    const zoom = otherCheckpointMinZoom(25, latitude)
    const pxPerMile = (512 * 2 ** zoom) / (24_901 * Math.cos((latitude * Math.PI) / 180))
    expect(25 * pxPerMile).toBeCloseTo(12, 6)
    // Checkpoints every 10 miles need 2.5 times the scale, about 1.32 zoom levels more.
    expect(otherCheckpointMinZoom(10, latitude) - zoom).toBeCloseTo(Math.log2(2.5), 6)
    expect(otherCheckpointOpacity(5)).toEqual(['interpolate', ['linear'], ['zoom'], 4.5, 0, 5, 0.8])
  })
})

describe('selection', () => {
  it('filters the highlighted, cased line to the selected route and the faded lines to the rest', () => {
    const filters = selectionFilters('B')
    expect(filters[LAYER.selectedRoute]).toEqual(['==', ['get', 'route'], 'B'])
    expect(filters[LAYER.selectedCasing]).toEqual(['==', ['get', 'route'], 'B'])
    expect(filters[LAYER.otherRoutes]).toEqual(['!=', ['get', 'route'], 'B'])
  })

  it('shows only the selected route’s checkpoints, split by whether they have a forecast', () => {
    const filters = selectionFilters('A')
    expect(filters[LAYER.checkpoints]).toEqual([
      'all',
      ['==', ['get', 'route'], 'A'],
      ['>=', ['get', 'level'], 0],
    ])
    expect(filters[LAYER.unknownCheckpoints]).toEqual([
      'all',
      ['==', ['get', 'route'], 'A'],
      ['<', ['get', 'level'], 0],
    ])
  })

  it('fills the selected route’s badge green', () => {
    expect(badgePaint('C').disc).toEqual([
      'case',
      ['==', ['get', 'route'], 'C'],
      MAP_COLORS.badgeSelected,
      MAP_COLORS.badge,
    ])
  })
})

describe('placing plan layers in the basemap', () => {
  it('puts the heat under the first symbol layer and the routes under the first place label', () => {
    expect(layerAnchors(basemap)).toEqual({ heatBefore: 'water_name', routesBefore: 'place_town' })
  })

  it('draws the selected route after the faded ones, and the checkpoints and badges on top', () => {
    const order = planLayers(layerAnchors(basemap)).map(({ layer }) => layer.id)
    expect(order.indexOf(LAYER.selectedRoute)).toBeGreaterThan(order.indexOf(LAYER.otherRoutes))
    expect(order.indexOf(LAYER.selectedRoute)).toBeGreaterThan(order.indexOf(LAYER.selectedCasing))
    expect(order.slice(-4)).toEqual([
      LAYER.checkpoints,
      LAYER.unknownCheckpoints,
      LAYER.badgeDiscs,
      LAYER.badgeLabels,
    ])
  })

  it('colours route lines by level, with the no-forecast grey as the fallback', () => {
    const route = planLayers(layerAnchors(basemap)).find(
      ({ layer }) => layer.id === LAYER.selectedRoute,
    )
    const paint = route?.layer.type === 'line' ? route.layer.paint : undefined
    expect(paint?.['line-color']).toEqual([
      'match',
      ['get', 'level'],
      ...RISK_LEVELS.flatMap((level, index) => [index, riskDisplay(level).line]),
      NO_FORECAST.line,
    ])
  })

  it('brightens only the basemap’s place labels', () => {
    expect(placeLabelColors(basemap)).toEqual([
      ['place_town', MAP_COLORS.placeMajor],
      ['place_city', MAP_COLORS.placeMajor],
      ['place_state', MAP_COLORS.placeRegion],
    ])
  })
})

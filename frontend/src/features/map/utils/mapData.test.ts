import { describe, expect, it } from 'vitest'
import type { components } from '../../../api/schema'
import { planNoClearRoute } from '../../../test/fixtures/planNoClearRoute'
import { planProvisional } from '../../../test/fixtures/planProvisional'
import { planRecommended } from '../../../test/fixtures/planRecommended'
import { planSparse } from '../../../test/fixtures/planSparse'
import { planTwoRoutes } from '../../../test/fixtures/planTwoRoutes'
import { riskDisplay } from '../../../utils/riskDisplay'
import {
  badgeAnchor,
  checkpointPoints,
  heatCells,
  heatRadiusAtZoom0,
  planBounds,
  planGeoJson,
  routeBadges,
  routeStretches,
  truckPosition,
} from './mapData'
import { NO_LEVEL, otherCheckpointMinZoom } from './mapStyle'

type RoutePlan = components['schemas']['RoutePlan']

const PLANS: [string, RoutePlan][] = [
  ['recommended', planRecommended],
  ['provisional', planProvisional],
  ['no clear route', planNoClearRoute],
  ['two routes', planTwoRoutes],
  ['sparse', planSparse],
]

const checkpointCount = (plan: RoutePlan) =>
  plan.routes.reduce((sum, route) => sum + route.checkpoints.length, 0)

describe('routeStretches', () => {
  it.each(PLANS)('draws one stretch per checkpoint span (%s)', (_name, plan) => {
    expect(routeStretches(plan).features).toHaveLength(checkpointCount(plan))
  })

  it.each(PLANS)('gives every stretch at least two points (%s)', (_name, plan) => {
    for (const stretch of routeStretches(plan).features) {
      expect(stretch.geometry.coordinates.length).toBeGreaterThanOrEqual(2)
    }
  })

  it('slices the route with the inclusive geometry indices and carries route and level', () => {
    const route = planRecommended.routes[0]
    const checkpoint = route?.checkpoints[1]
    if (!route || !checkpoint) throw new Error('The fixture needs a route with two checkpoints')

    const stretch = routeStretches(planRecommended).features.find(
      (feature) => feature.properties.route === route.id && feature.properties.index === 1,
    )

    expect(stretch?.geometry.coordinates).toEqual(
      route.geometry.slice(checkpoint.geometry_start, checkpoint.geometry_end + 1),
    )
    expect(stretch?.properties.level).toBe(riskDisplay(checkpoint.risk_level).index)
  })

  it('marks a stretch with no forecast with the sentinel level', () => {
    const unknown = planProvisional.routes
      .flatMap((route) => route.checkpoints)
      .filter((checkpoint) => checkpoint.risk_level === null)
    expect(unknown.length).toBeGreaterThan(0)

    const sentinels = routeStretches(planProvisional).features.filter(
      (feature) => feature.properties.level === NO_LEVEL,
    )
    expect(sentinels).toHaveLength(unknown.length)
  })
})

describe('checkpointPoints', () => {
  it('places every checkpoint of every route at its coordinates', () => {
    const points = checkpointPoints(planRecommended).features
    expect(points).toHaveLength(checkpointCount(planRecommended))
    const first = planRecommended.routes[0]?.checkpoints[0]
    expect(points[0]?.geometry.coordinates).toEqual([first?.lon, first?.lat])
  })
})

describe('heatCells', () => {
  it('stores all 49 hours on each cell, with -1 where there is no forecast', () => {
    const { heatmap } = planProvisional
    const cell = heatmap.cells[0]
    if (!cell) throw new Error('The fixture has no heat cells')
    expect(heatmap.available_hours).toBeLessThan(49)

    const [feature] = heatCells(heatmap).features

    for (let hour = 0; hour <= 48; hour += 1) {
      expect(feature?.properties[`h${hour}`]).toBe(cell.levels[hour] ?? NO_LEVEL)
    }
    expect(feature?.properties[`h${heatmap.available_hours}`]).toBe(NO_LEVEL)
    expect(feature?.properties.fade).toBe(cell.fade)
    expect(feature?.geometry.coordinates).toEqual([cell.lon, cell.lat])
  })

  it('sizes blobs to the cell spacing, wider in pixels further from the equator', () => {
    const spacing = planRecommended.heatmap.cell_spacing_deg
    // At zoom 0 one pixel is 78,271.517 m at the equator.
    expect(heatRadiusAtZoom0(spacing, 0)).toBeCloseTo((spacing * 111_320) / 78_271.517, 6)
    expect(heatRadiusAtZoom0(spacing, 45)).toBeGreaterThan(heatRadiusAtZoom0(spacing, 30))
  })
})

describe('route badges', () => {
  it('puts one badge on each route', () => {
    const badges = routeBadges(planRecommended).features
    expect(badges.map((badge) => badge.properties.route)).toEqual(
      planRecommended.routes.map((route) => route.id),
    )
  })

  it('places a badge on its own route, at least as clear of the others as its midpoint', () => {
    const [route, ...others] = planRecommended.routes
    if (!route || others.length === 0) throw new Error('The fixture needs two routes')
    const clearance = ([lon = 0, lat = 0]: number[]) =>
      Math.min(
        ...others.flatMap((other) =>
          other.geometry.map(([otherLon = 0, otherLat = 0]) =>
            Math.hypot(lon - otherLon, lat - otherLat),
          ),
        ),
      )
    const midpoint = route.geometry[Math.floor(route.geometry.length / 2)] ?? []

    const anchor = badgeAnchor(route, others)

    expect(route.geometry).toContainEqual(anchor)
    expect(clearance(anchor ?? [])).toBeGreaterThan(0)
    expect(clearance(anchor ?? [])).toBeGreaterThanOrEqual(clearance(midpoint) * 0.9)
  })
})

describe('planBounds', () => {
  it('encloses every route', () => {
    const bounds = planBounds(planRecommended)
    if (!bounds) throw new Error('Expected bounds')
    const [[west, south], [east, north]] = bounds
    for (const route of planRecommended.routes) {
      for (const [lon = 0, lat = 0] of route.geometry) {
        expect(lon).toBeGreaterThanOrEqual(west)
        expect(lon).toBeLessThanOrEqual(east)
        expect(lat).toBeGreaterThanOrEqual(south)
        expect(lat).toBeLessThanOrEqual(north)
      }
    }
  })
})

describe('planGeoJson', () => {
  it('works out once per plan when other routes’ checkpoints are far enough apart to show', () => {
    const bounds = planBounds(planRecommended)
    if (!bounds) throw new Error('Expected bounds')
    const midLatitude = (bounds[0][1] + bounds[1][1]) / 2

    expect(planGeoJson(planRecommended).otherCheckpointMinZoom).toBeCloseTo(
      otherCheckpointMinZoom(planRecommended.checkpoint_interval_miles, midLatitude),
      6,
    )
  })
})

describe('truckPosition', () => {
  it('reads the truck’s place for the hour from the route', () => {
    const route = planRecommended.routes[0]
    const at = route?.hourly[5]
    expect(truckPosition(route, 5)).toEqual([at?.lon, at?.lat])
    expect(truckPosition(route, 99)).toBeNull()
  })
})

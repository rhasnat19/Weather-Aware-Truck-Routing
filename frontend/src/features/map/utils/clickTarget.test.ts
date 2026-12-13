import { describe, expect, it } from 'vitest'
import {
  type Project,
  type RouteHit,
  nearestOf,
  routeForClick,
  screenDistance,
} from './clickTarget'

// Ten pixels per degree with the y axis flipped, as on a map.
const project: Project = ([lng, lat]) => ({ x: lng * 10, y: -lat * 10 })
const click = { x: 50, y: -20 }

describe('screenDistance', () => {
  it('measures to a point in screen pixels, after projecting it', () => {
    expect(screenDistance({ type: 'Point', coordinates: [8, 6] }, click, project)).toBeCloseTo(
      Math.hypot(30, 40),
    )
  })

  it('measures to the nearest part of a line, between its vertices or at an end', () => {
    const line = {
      type: 'LineString' as const,
      coordinates: [
        [0, 5],
        [10, 5],
      ],
    }
    // Straight above the middle of the segment, 3 px from it.
    expect(screenDistance(line, { x: 40, y: -47 }, project)).toBeCloseTo(3)
    // Past the end at x = 100, so the end vertex is nearest.
    expect(screenDistance(line, { x: 106, y: -58 }, project)).toBeCloseTo(10)
  })

  it('measures past a repeated vertex, where a segment has no length', () => {
    const line = {
      type: 'LineString' as const,
      coordinates: [
        [8, 6],
        [8, 6],
      ],
    }
    expect(screenDistance(line, click, project)).toBeCloseTo(50)
  })

  it('takes the nearest of a line split into parts', () => {
    const parts = {
      type: 'MultiLineString' as const,
      coordinates: [
        [
          [0, 9],
          [10, 9],
        ],
        [
          [0, 2.5],
          [10, 2.5],
        ],
      ],
    }
    expect(screenDistance(parts, click, project)).toBeCloseTo(5)
  })

  it('treats other shapes and empty lines as out of reach', () => {
    const polygon = {
      type: 'Polygon' as const,
      coordinates: [
        [
          [0, 0],
          [1, 0],
          [1, 1],
          [0, 0],
        ],
      ],
    }
    expect(screenDistance(polygon, click, project)).toBe(Infinity)
    expect(screenDistance({ type: 'LineString', coordinates: [] }, click, project)).toBe(Infinity)
  })
})

describe('nearestOf', () => {
  it('picks the nearest item, and the first listed on a tie', () => {
    const items = [
      { id: 'a', d: 4 },
      { id: 'b', d: 2 },
      { id: 'c', d: 2 },
    ]
    expect(nearestOf(items, (item) => item.d)?.id).toBe('b')
    expect(nearestOf([], () => 0)).toBeUndefined()
  })
})

describe('routeForClick', () => {
  const line = (route: string, distance: number): RouteHit => ({ route, distance, letter: false })
  const letter = (route: string, distance: number): RouteHit => ({ route, distance, letter: true })

  it('takes the nearest route of all when no selected-route dot was hit', () => {
    expect(routeForClick([line('C', 4), line('B', 1)], 'B', Infinity)).toBe('B')
    expect(routeForClick([line('C', 7), line('A', 2), line('B', 5)], 'B', Infinity)).toBe('A')
  })

  it('gives a tie to what is drawn on top: a letter, then the selected route, then the first listed', () => {
    expect(routeForClick([line('C', 3), line('B', 3)], 'B', Infinity)).toBe('B')
    expect(routeForClick([line('B', 2), letter('C', 2)], 'B', Infinity)).toBe('C')
    expect(routeForClick([line('C', 3), line('A', 3)], 'B', Infinity)).toBe('C')
  })

  it('finds nothing among no hits', () => {
    expect(routeForClick([], 'B', Infinity)).toBeUndefined()
    expect(routeForClick([], 'B', 0)).toBeUndefined()
  })

  it('gives a click inside a letter’s disc to that letter, ahead of every dot, the selected route’s own included', () => {
    expect(routeForClick([letter('B', 0)], 'B', 0)).toBe('B')
    expect(routeForClick([line('B', 0), letter('C', 0)], 'B', 0)).toBe('C')
    // Equally deep inside two discs, the one drawn on top, listed first.
    expect(routeForClick([letter('A', 0), letter('B', 0)], 'B', 0)).toBe('A')
  })

  it('gives a click inside two overlapping discs to the letter whose centre is nearer', () => {
    expect(routeForClick([letter('B', -1), letter('A', -14)], 'C', 0)).toBe('A')
  })

  it('leaves the click to the dot unless another route is strictly nearer', () => {
    expect(routeForClick([line('C', 3)], 'B', 3)).toBeUndefined()
    expect(routeForClick([line('C', 2.9)], 'B', 3)).toBe('C')
  })

  it('lets another route’s letter outside its disc take the click only when strictly nearer than the dot', () => {
    expect(routeForClick([letter('C', 2.9)], 'B', 3)).toBe('C')
    expect(routeForClick([letter('C', 3)], 'B', 3)).toBeUndefined()
  })

  it('never lets the selected route’s own line, or its letter from outside the disc, outrank its dot', () => {
    expect(routeForClick([line('B', 0), letter('B', 1)], 'B', 6)).toBeUndefined()
  })

  it('picks the nearest of the other routes nearer than the dot', () => {
    expect(routeForClick([line('A', 2), line('C', 1)], 'B', 4)).toBe('C')
  })

  it('lets the selected route’s own nearer line keep the click for its dot, even beside another line', () => {
    expect(routeForClick([line('C', 0.5), line('B', 0)], 'B', 3)).toBeUndefined()
    // A shared road: equally near, the selected route is drawn on top.
    expect(routeForClick([line('C', 0), line('B', 0)], 'B', 3)).toBeUndefined()
  })
})

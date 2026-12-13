import { describe, expect, it } from 'vitest'
import { planRecommended } from '../../../test/fixtures/planRecommended'
import { formatDuration } from '../../../utils/format'
import { riskDisplay } from '../../../utils/riskDisplay'
import {
  extraDriveTime,
  fewRoutesNote,
  riskSummary,
  stripRuns,
  timeVsFastest,
} from './routeSummary'

describe('stripRuns', () => {
  it.each(planRecommended.routes.map((route) => [route.id, route] as const))(
    'covers Route %s from mile 0 to its end, one colour per run of equal levels',
    (_id, route) => {
      const runs = stripRuns(route)
      const levelChanges = route.checkpoints.filter(
        (checkpoint, index) =>
          index === 0 ||
          riskDisplay(checkpoint.risk_level).strip !==
            riskDisplay(route.checkpoints[index - 1]?.risk_level ?? null).strip,
      )

      expect(runs).toHaveLength(levelChanges.length)
      expect(runs[0]?.startMile).toBe(0)
      expect(runs.at(-1)?.endMile).toBe(route.distance_miles)
      runs.slice(1).forEach((run, index) => {
        expect(run.startMile).toBe(runs[index]?.endMile)
        expect(run.fill).not.toBe(runs[index]?.fill)
      })
    },
  )

  it('draws a no-forecast span in the no-forecast colour', () => {
    const [route] = planRecommended.routes
    if (!route) throw new Error('The fixture needs a route')
    const blind = {
      ...route,
      checkpoints: route.checkpoints.map((checkpoint) => ({ ...checkpoint, risk_level: null })),
    }

    expect(stripRuns(blind)).toEqual([
      { startMile: 0, endMile: route.distance_miles, fill: riskDisplay(null).strip },
    ])
  })
})

describe('timeVsFastest', () => {
  const { recommendation } = planRecommended
  const fastest = planRecommended.routes.find(
    (route) => route.id === recommendation.fastest_route_id,
  )
  const slower = planRecommended.routes.find(
    (route) => route.id !== recommendation.fastest_route_id && route.id !== recommendation.route_id,
  )
  if (!fastest || !slower) throw new Error('The fixture needs its fastest route and another one')

  it('marks the fastest route and gives the others their extra drive time', () => {
    expect(timeVsFastest(fastest, planRecommended)).toEqual({ fastest: true, label: 'Fastest' })
    expect(timeVsFastest(slower, planRecommended)).toEqual({
      fastest: false,
      label: `+${formatDuration(slower.travel_time_s - fastest.travel_time_s)}`,
    })
  })

  it('says "+<1 min" when a route is within half a minute of the fastest, never "+0 min"', () => {
    const close = { ...slower, travel_time_s: fastest.travel_time_s + 29 }
    const plan = { ...planRecommended, routes: [fastest, close] }

    expect(timeVsFastest(close, plan)).toEqual({ fastest: false, label: '+<1 min' })
  })
})

describe('extraDriveTime', () => {
  it.each([
    [0, { kind: 'underAMinute' }],
    [29, { kind: 'underAMinute' }],
    [30, { kind: 'longer', duration: formatDuration(30) }],
    [31, { kind: 'longer', duration: formatDuration(31) }],
  ])('rounds %i s behind the fastest route the way the duration is shown', (seconds, expected) => {
    expect(extraDriveTime(false, seconds)).toEqual(expected)
  })

  it("calls the API's fastest route the fastest, whatever its seconds", () => {
    expect(extraDriveTime(true, 0)).toEqual({ kind: 'fastest' })
  })
})

describe('riskSummary', () => {
  it('lists the miles at each level that occurs, then the miles without a forecast', () => {
    expect(
      riskSummary({ low: 192.6, moderate: 50, high: 0, severe: 12.5, no_travel: 0, unknown: 62.5 }),
    ).toBe(
      'Risk along the route: Low 192.6 mi, Moderate 50 mi, Severe 12.5 mi, No forecast 62.5 mi',
    )
  })
})

describe('fewRoutesNote', () => {
  it('says so when fewer than three routes came back', () => {
    expect(fewRoutesNote(1)).toBe('Only one truck route was found for this trip.')
    expect(fewRoutesNote(2)).toBe('Only two truck routes were found for this trip.')
    expect(fewRoutesNote(3)).toBeNull()
  })
})

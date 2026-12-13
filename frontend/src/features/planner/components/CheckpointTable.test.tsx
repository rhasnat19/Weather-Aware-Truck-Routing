import { screen, within } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import type { components } from '../../../api/schema'
import { planProvisional } from '../../../test/fixtures/planProvisional'
import { planRecommended } from '../../../test/fixtures/planRecommended'
import { planSparse } from '../../../test/fixtures/planSparse'
import { renderWithProviders } from '../../../test/renderWithProviders'
import {
  formatDateTime,
  formatRainInHr,
  formatSnowInHr,
  formatWindMph,
} from '../../../utils/format'
import { riskDisplay } from '../../../utils/riskDisplay'
import { CheckpointTable } from './CheckpointTable'

type RoutePlan = components['schemas']['RoutePlan']
type RouteOption = components['schemas']['RouteOption']
type Checkpoint = components['schemas']['Checkpoint']

const XSS = '<img src=x onerror=alert(1)>'

function recommendedRoute(plan: RoutePlan): RouteOption {
  const route = plan.routes.find((option) => option.id === plan.recommendation.route_id)
  if (!route) throw new Error('The fixture has no recommended route')
  return route
}

// The setup stub matches no media query (a phone); this answers `min-width` queries for a given width.
function viewportWidth(px: number) {
  vi.stubGlobal('matchMedia', (query: string): MediaQueryList => {
    const min = /min-width:\s*([\d.]+)px/.exec(query)
    return {
      matches: min ? px >= Number(min[1] ?? Infinity) : false,
      media: query,
      onchange: null,
      addEventListener: () => {},
      removeEventListener: () => {},
      addListener: () => {},
      removeListener: () => {},
      dispatchEvent: () => false,
    }
  })
}

function renderTable(plan: RoutePlan, route: RouteOption = recommendedRoute(plan)) {
  return renderWithProviders(
    <CheckpointTable route={route} intervalMiles={plan.checkpoint_interval_miles} />,
  )
}

function bodyRows(): HTMLElement[] {
  const [, ...rows] = within(screen.getByRole('table')).getAllByRole('row')
  return rows
}

function cellsOf(row: HTMLElement): (string | null)[] {
  return [within(row).getByRole('rowheader'), ...within(row).getAllByRole('cell')].map(
    (cell) => cell.textContent,
  )
}

/** Wind, rain and snow as the design writes them, or a dash each without a forecast. */
function expectedWeather({ weather }: Checkpoint): string[] {
  if (weather === null) return ['–', '–', '–']
  const gust = weather.gust_mph === null ? '' : ` (gust ${formatWindMph(weather.gust_mph)})`
  return [
    `${formatWindMph(weather.wind_mph)}${gust}`,
    formatRainInHr(weather.rain_in_hr),
    formatSnowInHr(weather.snow_in_hr),
  ]
}

function rowFor(checkpoint: Checkpoint, route: RouteOption): HTMLElement {
  const row = bodyRows()[route.checkpoints.indexOf(checkpoint)]
  if (!row) throw new Error(`No row for mile ${checkpoint.mile}`)
  return row
}

describe('CheckpointTable', () => {
  it('titles the table with the route and the checkpoint interval', () => {
    const route = recommendedRoute(planRecommended)
    renderTable(planRecommended)

    const title = `Checkpoints on Route ${route.id}, every ${planRecommended.checkpoint_interval_miles} mi`
    expect(screen.getByRole('region', { name: title })).toBeVisible()
    expect(screen.getByRole('table', { name: title })).toBeVisible()
  })

  it('shows one row per checkpoint with its arrival, weather, level and reason', () => {
    const route = recommendedRoute(planRecommended)
    renderTable(planRecommended)

    expect(bodyRows()).toHaveLength(route.checkpoints.length)
    route.checkpoints.forEach((checkpoint, index) => {
      const row = bodyRows()[index]
      if (!row) throw new Error(`No row ${index}`)
      const cells = cellsOf(row)
      expect(cells[0]).toBe(Math.round(checkpoint.mile).toLocaleString('en-US'))
      expect(cells[1]).toBe(formatDateTime(checkpoint.eta))
      expect(cells.slice(3)).toEqual([
        ...expectedWeather(checkpoint),
        `${riskDisplay(checkpoint.risk_level).label}${checkpoint.reason}`,
      ])
    })
  })

  it('names the town when it is close, and the distance to it otherwise', () => {
    const route = recommendedRoute(planRecommended)
    const near = route.checkpoints.find((cp) => cp.place !== null && cp.place.distance_miles < 6)
    const far = route.checkpoints.find((cp) => cp.place !== null && cp.place.distance_miles >= 6)
    if (!near?.place || !far?.place) throw new Error('The fixture needs towns near and far')
    renderTable(planRecommended)

    expect(cellsOf(rowFor(near, route))[2]).toBe(near.place.name)
    expect(cellsOf(rowFor(far, route))[2]).toBe(
      `${Math.round(far.place.distance_miles)} mi from ${far.place.name}`,
    )
  })

  it('shows the level as a labelled pill with the reason beside it, without hover', () => {
    const route = recommendedRoute(planRecommended)
    const rated = route.checkpoints.find((cp) => cp.risk_level !== null)
    if (!rated) throw new Error('The fixture needs a checkpoint with a level')
    renderTable(planRecommended)

    const row = rowFor(rated, route)
    expect(within(row).getByText(riskDisplay(rated.risk_level).label)).toBeVisible()
    expect(within(row).getByText(rated.reason)).toBeVisible()
    expect(screen.queryByTitle(rated.reason)).not.toBeInTheDocument()
  })

  it('shows a dash for missing weather and "No forecast" with its reason', () => {
    const route = recommendedRoute(planProvisional)
    const blind = route.checkpoints.find((cp) => cp.weather === null)
    if (!blind) throw new Error('The fixture needs a checkpoint without a forecast')
    expect(blind.risk_level).toBeNull()
    renderTable(planProvisional)

    expect(cellsOf(rowFor(blind, route)).slice(3)).toEqual([
      '–',
      '–',
      '–',
      `No forecast${blind.reason}`,
    ])
  })

  it('shows a dash for an unknown place and wind without a gust', () => {
    const route = recommendedRoute(planSparse)
    const unplaced = route.checkpoints.find((cp) => cp.place === null)
    const gustless = route.checkpoints.find(
      (cp) => cp.weather !== null && cp.weather.gust_mph === null,
    )
    if (!unplaced || !gustless?.weather)
      throw new Error('The fixture needs a checkpoint without a place and one without gusts')
    renderTable(planSparse)

    expect(cellsOf(rowFor(unplaced, route))[2]).toBe('–')
    expect(cellsOf(rowFor(gustless, route))[3]).toBe(formatWindMph(gustless.weather.wind_mph))
  })

  it('renders place names and reasons as text, never as HTML', () => {
    const route = recommendedRoute(planRecommended)
    const hostile: RouteOption = {
      ...route,
      checkpoints: route.checkpoints.map((checkpoint) => ({
        ...checkpoint,
        place: { name: XSS, distance_miles: 0 },
        reason: XSS,
      })),
    }
    const { container } = renderTable(planRecommended, hostile)

    const [firstRow] = bodyRows()
    if (!firstRow) throw new Error('No rows')
    expect(within(firstRow).getAllByText(XSS)).toHaveLength(2)
    expect(container.querySelector('img')).toBeNull()
  })

  it('keeps explicit table roles, so the stacked phone layout is still read as a table', () => {
    const route = recommendedRoute(planRecommended)
    renderTable(planRecommended)

    const table = screen.getByRole('table')
    expect(table).toHaveAttribute('role', 'table')
    for (const group of within(table).getAllByRole('rowgroup')) {
      expect(group).toHaveAttribute('role', 'rowgroup')
    }
    const headers = within(table).getAllByRole('columnheader')
    expect(headers.map((header) => header.textContent)).toEqual([
      'Mile',
      'Arrives',
      'Location',
      'Wind mph',
      'Rain in/hr',
      'Snow in/hr',
      'Risk',
    ])
    headers.forEach((header) => expect(header).toHaveAttribute('role', 'columnheader'))
    const rows = within(table).getAllByRole('row')
    expect(rows).toHaveLength(route.checkpoints.length + 1)
    for (const row of rows) expect(row).toHaveAttribute('role', 'row')
    for (const row of bodyRows()) {
      expect(within(row).getByRole('rowheader')).toHaveAttribute('role', 'rowheader')
      const cells = within(row).getAllByRole('cell')
      expect(cells).toHaveLength(6)
      cells.forEach((cell) => expect(cell).toHaveAttribute('role', 'cell'))
    }
  })

  it('keeps a time and a wind reading on one line', () => {
    const route = recommendedRoute(planRecommended)
    const [first] = route.checkpoints
    if (!first?.weather) throw new Error('The fixture needs weather at the first checkpoint')
    renderTable(planRecommended)

    const row = rowFor(first, route)
    expect(within(row).getByText(formatDateTime(first.eta))).toHaveStyle({ whiteSpace: 'nowrap' })
    expect(within(row).getByText(expectedWeather(first)[0] ?? '')).toHaveStyle({
      whiteSpace: 'nowrap',
    })
  })

  it('can be scrolled from the keyboard where it scrolls (md and up)', async () => {
    viewportWidth(1280)
    const route = recommendedRoute(planRecommended)
    const { user } = renderTable(planRecommended)

    await user.tab()

    expect(
      screen.getByRole('group', {
        name: `Checkpoints on Route ${route.id}, every ${planRecommended.checkpoint_interval_miles} mi`,
      }),
    ).toHaveFocus()
  })

  it('adds no tab stop in the stacked layout below md, where the list flows with the page', async () => {
    viewportWidth(390)
    const route = recommendedRoute(planRecommended)
    const { user } = renderTable(planRecommended)

    await user.tab()

    expect(
      screen.queryByRole('group', {
        name: `Checkpoints on Route ${route.id}, every ${planRecommended.checkpoint_interval_miles} mi`,
      }),
    ).not.toBeInTheDocument()
    expect(document.body).toHaveFocus()
    expect(screen.getByRole('table')).toBeInTheDocument()
  })
})

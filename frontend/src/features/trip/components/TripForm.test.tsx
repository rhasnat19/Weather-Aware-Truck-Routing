import { fireEvent, screen } from '@testing-library/react'
import type { UserEvent } from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { jsonResponse, stubApi } from '../../../test/fetchStub'
import { renderWithProviders } from '../../../test/renderWithProviders'
import type { Trip } from '../../../utils/trip'
import { OVER_GROSS_LIMIT_MESSAGE } from '../utils/tripDraft'
import { TripForm } from './TripForm'

const dallas = { label: 'Dallas, TX, United States', lat: 32.77663, lon: -96.79699 }
const chicago = { label: 'Chicago, IL, United States', lat: 41.87811, lon: -87.6298 }
const NOW = new Date(2026, 11, 13, 9, 7)

function stubPlaces() {
  return stubApi({
    '/api/v1/places/': (request) => {
      const q = new URL(request.url).searchParams.get('q') ?? ''
      return jsonResponse({ results: q.startsWith('Chi') ? [chicago] : [dallas] })
    },
  })
}

async function pickPlace(user: UserEvent, field: string, text: string, label: string) {
  await user.type(screen.getByRole('combobox', { name: field }), text)
  await user.click(await screen.findByRole('option', { name: label }))
}

describe('TripForm', () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(NOW)
  })
  afterEach(() => {
    vi.useRealTimers()
  })

  it('starts with empty places and load, the next quarter hour and 25 mi', () => {
    stubPlaces()
    renderWithProviders(<TripForm initialTrip={null} serverErrors={null} onSubmit={vi.fn()} />)

    expect(screen.getByRole('combobox', { name: 'From' })).toHaveValue('')
    expect(screen.getByRole('combobox', { name: 'To' })).toHaveValue('')
    expect(screen.getByLabelText(/^Departure/)).toHaveValue('2026-12-13T09:15')
    expect(screen.getByRole('textbox', { name: 'Load weight (lb)' })).toHaveValue('')
    expect(screen.getByRole('button', { name: '25 mi' })).toHaveAttribute('aria-pressed', 'true')
  })

  it('shows each problem beside its field on submit and focuses the first one', async () => {
    stubPlaces()
    const onSubmit = vi.fn()
    const { user } = renderWithProviders(
      <TripForm initialTrip={null} serverErrors={null} onSubmit={onSubmit} />,
    )

    await user.click(screen.getByRole('button', { name: /Find my safest route/ }))

    expect(screen.getByRole('combobox', { name: 'From' })).toHaveAccessibleDescription(
      'Pick your starting place from the list.',
    )
    expect(screen.getByRole('combobox', { name: 'To' })).toHaveAccessibleDescription(
      'Pick your destination from the list.',
    )
    expect(screen.getByRole('textbox', { name: 'Load weight (lb)' })).toHaveAccessibleDescription(
      'Enter the load weight in pounds.',
    )
    expect(screen.getByRole('combobox', { name: 'From' })).toHaveFocus()
    expect(onSubmit).not.toHaveBeenCalled()
  })

  it('checks the load on blur and clears the message once it is fixed', async () => {
    stubPlaces()
    const { user } = renderWithProviders(
      <TripForm initialTrip={null} serverErrors={null} onSubmit={vi.fn()} />,
    )
    const load = screen.getByRole('textbox', { name: 'Load weight (lb)' })

    await user.type(load, '42000.5')
    await user.tab()
    expect(load).toHaveAccessibleDescription('Enter a whole number of pounds from 1 to 80,000.')

    await user.clear(load)
    await user.type(load, '42,000')
    expect(load).not.toHaveAccessibleDescription()
  })

  it('refuses a load over the 80,000 lb gross limit and does not submit', async () => {
    stubPlaces()
    const onSubmit = vi.fn()
    const { user } = renderWithProviders(
      <TripForm initialTrip={null} serverErrors={null} onSubmit={onSubmit} />,
    )
    const load = screen.getByRole('textbox', { name: 'Load weight (lb)' })

    await pickPlace(user, 'From', 'Dal', dallas.label)
    await pickPlace(user, 'To', 'Chi', chicago.label)
    await user.type(load, '250,000')
    await user.tab()
    expect(load).toHaveAccessibleDescription(OVER_GROSS_LIMIT_MESSAGE)

    await user.click(screen.getByRole('button', { name: /Find my safest route/ }))
    expect(load).toHaveAccessibleDescription(OVER_GROSS_LIMIT_MESSAGE)
    expect(load).toHaveFocus()
    expect(onSubmit).not.toHaveBeenCalled()
  })

  it('asks for a pick when a place is typed but not chosen from the list', async () => {
    stubPlaces()
    const { user } = renderWithProviders(
      <TripForm initialTrip={null} serverErrors={null} onSubmit={vi.fn()} />,
    )
    const from = screen.getByRole('combobox', { name: 'From' })

    await user.type(from, 'Dallas')
    await user.tab()

    expect(from).toHaveValue('Dallas')
    expect(from).toHaveAccessibleDescription('Pick your starting place from the list.')
  })

  it('rejects a departure more than 14 days ahead', async () => {
    stubPlaces()
    const { user } = renderWithProviders(
      <TripForm initialTrip={null} serverErrors={null} onSubmit={vi.fn()} />,
    )
    const departure = screen.getByLabelText(/^Departure/)

    fireEvent.change(departure, { target: { value: '2026-12-28T09:00' } })
    await user.click(screen.getByRole('button', { name: /Find my safest route/ }))

    expect(departure).toHaveAccessibleDescription('Departure must be within the next 14 days.')
  })

  it('asks for a destination different from the start', async () => {
    stubPlaces()
    const { user } = renderWithProviders(
      <TripForm initialTrip={null} serverErrors={null} onSubmit={vi.fn()} />,
    )

    await pickPlace(user, 'From', 'Dal', dallas.label)
    await pickPlace(user, 'To', 'Dal', dallas.label)
    await user.tab()

    expect(screen.getByRole('combobox', { name: 'To' })).toHaveAccessibleDescription(
      'Pick a destination different from your start.',
    )
  })

  it('submits the trip from the keyboard with an offset departure and a trimmed name', async () => {
    stubPlaces()
    const onSubmit = vi.fn<(trip: Trip) => void>()
    const { user } = renderWithProviders(
      <TripForm initialTrip={null} serverErrors={null} onSubmit={onSubmit} />,
    )

    await user.type(screen.getByRole('textbox', { name: 'Your name (optional)' }), ' Jordan ')
    await pickPlace(user, 'From', 'Dal', dallas.label)
    await pickPlace(user, 'To', 'Chi', chicago.label)
    fireEvent.change(screen.getByLabelText(/^Departure/), { target: { value: '2026-12-14T06:00' } })
    await user.click(screen.getByRole('button', { name: '50 mi' }))
    await user.type(screen.getByRole('textbox', { name: 'Load weight (lb)' }), '42,000{Enter}')

    expect(onSubmit).toHaveBeenCalledTimes(1)
    const trip = onSubmit.mock.calls[0]?.[0]
    expect(trip).toMatchObject({
      driverName: 'Jordan',
      origin: dallas,
      destination: chicago,
      loadWeightLb: 42000,
      intervalMiles: 50,
    })
    expect(trip?.departureTime).toMatch(/^2026-12-14T06:00:00[+-]\d{2}:\d{2}$/)
    expect(new Date(trip?.departureTime ?? '').getTime()).toBe(new Date(2026, 11, 14, 6).getTime())
  })

  it('shows the API’s field errors beside the fields when coming back to edit', () => {
    stubPlaces()
    renderWithProviders(
      <TripForm
        initialTrip={null}
        serverErrors={{
          load_weight_lb: [OVER_GROSS_LIMIT_MESSAGE],
          non_field_errors: ['The two places are less than 1 mile apart.'],
        }}
        onSubmit={vi.fn()}
      />,
    )

    expect(screen.getByRole('textbox', { name: 'Load weight (lb)' })).toHaveAccessibleDescription(
      OVER_GROSS_LIMIT_MESSAGE,
    )
    expect(screen.getByRole('alert')).toHaveTextContent(
      'The two places are less than 1 mile apart.',
    )
  })

  it('keeps the trip’s values when editing it again', () => {
    stubPlaces()
    const trip: Trip = {
      driverName: 'Jordan Rivera',
      origin: dallas,
      destination: chicago,
      departureTime: new Date(2026, 11, 14, 6).toISOString(),
      loadWeightLb: 38000,
      intervalMiles: 10,
    }
    renderWithProviders(<TripForm initialTrip={trip} serverErrors={null} onSubmit={vi.fn()} />)

    expect(screen.getByRole('textbox', { name: 'Your name (optional)' })).toHaveValue(
      'Jordan Rivera',
    )
    expect(screen.getByRole('combobox', { name: 'From' })).toHaveValue(dallas.label)
    expect(screen.getByRole('combobox', { name: 'To' })).toHaveValue(chicago.label)
    expect(screen.getByLabelText(/^Departure/)).toHaveValue('2026-12-14T06:00')
    expect(screen.getByRole('textbox', { name: 'Load weight (lb)' })).toHaveValue('38000')
    expect(screen.getByRole('button', { name: '10 mi' })).toHaveAttribute('aria-pressed', 'true')
    expect(screen.getByRole('heading', { level: 1, name: 'Where are you headed?' })).toHaveFocus()
  })
})

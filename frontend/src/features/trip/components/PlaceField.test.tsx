import { useState } from 'react'
import { screen, waitFor } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import {
  apiErrorResponse,
  deferred,
  jsonResponse,
  stubApi,
  type ApiStub,
} from '../../../test/fetchStub'
import { renderWithProviders } from '../../../test/renderWithProviders'
import type { PlaceSuggestion } from '../../../utils/trip'
import { PlaceField, SEARCH_DEBOUNCE_MS } from './PlaceField'

const dallas = { label: 'Dallas, TX, United States', lat: 32.77663, lon: -96.79699 }
const dalhart = { label: 'Dalhart, TX, United States', lat: 36.05948, lon: -102.51325 }

function Harness({ onChange }: { onChange: (place: PlaceSuggestion | null) => void }) {
  const [value, setValue] = useState<PlaceSuggestion | null>(null)
  return (
    <PlaceField
      id="from"
      label="From"
      icon="origin"
      value={value}
      onChange={(place) => {
        setValue(place)
        onChange(place)
      }}
      onType={() => {}}
      onBlur={() => {}}
    />
  )
}

const queryOf = (request: Request) => new URL(request.url).searchParams.get('q')
const pause = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms))

function stubPlaces(results: PlaceSuggestion[] = [dallas, dalhart]): ApiStub {
  return stubApi({ '/api/v1/places/': () => jsonResponse({ results }) })
}

describe('PlaceField', () => {
  it('does not search before 3 characters and says why', async () => {
    const api = stubPlaces()
    const { user } = renderWithProviders(<Harness onChange={vi.fn()} />)

    await user.type(screen.getByRole('combobox', { name: 'From' }), 'Da')
    await pause(SEARCH_DEBOUNCE_MS + 100)

    expect(screen.getByText('Type at least 3 characters to search.')).toBeVisible()
    expect(api.requests('/api/v1/places/')).toHaveLength(0)
  })

  it('sends one request per typing pause, for the whole word typed', async () => {
    const api = stubPlaces()
    const { user } = renderWithProviders(<Harness onChange={vi.fn()} />)

    await user.type(screen.getByRole('combobox', { name: 'From' }), 'Dallas')

    expect(await screen.findByRole('option', { name: dallas.label })).toBeVisible()
    const requests = api.requests('/api/v1/places/')
    expect(requests).toHaveLength(1)
    expect(requests.map(queryOf)).toEqual(['Dallas'])
  })

  it('fills the field with a picked suggestion and stops searching', async () => {
    const api = stubPlaces()
    const onChange = vi.fn()
    const { user } = renderWithProviders(<Harness onChange={onChange} />)
    const input = screen.getByRole('combobox', { name: 'From' })

    await user.type(input, 'Dal')
    await user.click(await screen.findByRole('option', { name: dallas.label }))
    await pause(SEARCH_DEBOUNCE_MS + 100)

    expect(input).toHaveValue(dallas.label)
    expect(onChange).toHaveBeenLastCalledWith(dallas)
    expect(api.requests('/api/v1/places/')).toHaveLength(1)
  })

  it('says when nothing matches', async () => {
    stubPlaces([])
    const { user } = renderWithProviders(<Harness onChange={vi.fn()} />)

    await user.type(screen.getByRole('combobox', { name: 'From' }), 'Zzyzx')

    expect(await screen.findByText('No places match “Zzyzx”.')).toBeVisible()
  })

  it('explains a failed search instead of showing an empty list', async () => {
    stubApi({ '/api/v1/places/': () => apiErrorResponse(503, 'provider_unavailable') })
    const { user } = renderWithProviders(<Harness onChange={vi.fn()} />)

    await user.type(screen.getByRole('combobox', { name: 'From' }), 'Dallas')

    expect(await screen.findByText(/Route or weather service unavailable/)).toBeVisible()
  })

  it('aborts a search that a newer one supersedes', async () => {
    const first = deferred<Response>()
    const api = stubApi({
      '/api/v1/places/': (request) =>
        queryOf(request) === 'Dal' ? first.promise : jsonResponse({ results: [dallas] }),
    })
    const { user } = renderWithProviders(<Harness onChange={vi.fn()} />)
    const input = screen.getByRole('combobox', { name: 'From' })

    await user.type(input, 'Dal')
    await waitFor(() => expect(api.requests('/api/v1/places/')).toHaveLength(1))
    await user.type(input, 'las')

    expect(await screen.findByRole('option', { name: dallas.label })).toBeVisible()
    expect(api.requests('/api/v1/places/')[0]?.signal.aborted).toBe(true)
  })
})

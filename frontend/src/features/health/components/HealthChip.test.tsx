import { screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { jsonResponse, stubApi } from '../../../test/fetchStub'
import { renderWithProviders } from '../../../test/renderWithProviders'
import { HealthChip } from './HealthChip'

describe('HealthChip', () => {
  it('shows the API version when the backend is healthy', async () => {
    stubApi({ '/api/v1/health/': () => jsonResponse({ status: 'ok', version: 'abc123' }) })

    renderWithProviders(<HealthChip />)

    expect(await screen.findByText('API online · abc123')).toBeInTheDocument()
  })

  it('shows "API unreachable" when the health request fails', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')))

    renderWithProviders(<HealthChip />)

    expect(await screen.findByText('API unreachable')).toBeInTheDocument()
  })

  it('shows "Connecting to API…" while the first check is pending', () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(() => new Promise<Response>(() => {})),
    )

    renderWithProviders(<HealthChip />)

    expect(screen.getByRole('status')).toHaveTextContent('Connecting to API…')
  })
})

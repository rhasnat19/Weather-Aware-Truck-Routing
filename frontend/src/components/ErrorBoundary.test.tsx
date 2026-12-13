import { useState } from 'react'
import { screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { renderWithProviders } from '../test/renderWithProviders'
import { ErrorBoundary } from './ErrorBoundary'

let failing = true

function Flaky() {
  if (failing) throw new Error('render failed')
  return <p>Region content</p>
}

function Sibling() {
  const [count] = useState(1)
  return <p>{`Sibling ${count}`}</p>
}

describe('ErrorBoundary', () => {
  it('replaces only the failed region with a message and a way to try again', async () => {
    vi.spyOn(console, 'error').mockImplementation(() => {})
    failing = true
    const { user } = renderWithProviders(
      <>
        <Sibling />
        <ErrorBoundary region="the route map">
          <Flaky />
        </ErrorBoundary>
      </>,
    )

    expect(screen.getByRole('alert')).toHaveTextContent("We couldn't show the route map.")
    expect(screen.getByText('Sibling 1')).toBeVisible()

    failing = false
    await user.click(screen.getByRole('button', { name: 'Try again' }))
    expect(screen.getByText('Region content')).toBeVisible()
  })
})

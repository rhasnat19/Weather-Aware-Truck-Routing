import { screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { renderWithProviders } from '../../../test/renderWithProviders'
import { HeroIllustration } from './HeroIllustration'

describe('HeroIllustration', () => {
  it('draws the whole scene, sign included, for the tall side-by-side hero', () => {
    const { container } = renderWithProviders(<HeroIllustration variant="full" />)

    expect(container.querySelector('svg')).toHaveAttribute('viewBox', '0 0 800 900')
    expect(screen.getByText('Chicago')).toBeInTheDocument()
    expect(screen.getByText('WEATHER-AWARE')).toBeInTheDocument()
  })

  it('draws only the truck and the road for the stacked strip, with no sign or bare posts', () => {
    const { container } = renderWithProviders(<HeroIllustration variant="band" />)

    expect(container.querySelector('svg')).toHaveAttribute('viewBox', '0 500 800 320')
    expect(screen.getByText('WEATHER-AWARE')).toBeInTheDocument()
    expect(screen.queryByText('Chicago')).not.toBeInTheDocument()
    expect(screen.queryByText('ROUTE B')).not.toBeInTheDocument()
    expect(container.querySelector('rect[x="586"][y="470"]')).toBeNull()
  })
})

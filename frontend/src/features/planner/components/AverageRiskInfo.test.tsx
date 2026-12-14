import { act, fireEvent, screen, waitFor, within } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { renderWithProviders } from '../../../test/renderWithProviders'
import { AverageRiskInfo } from './AverageRiskInfo'

const NAME = 'What average risk means for Route B'

function renderInfo() {
  const view = renderWithProviders(
    <>
      <AverageRiskInfo routeId="B" />
      <button type="button">Elsewhere</button>
    </>,
  )
  return { ...view, button: screen.getByRole('button', { name: NAME }) }
}

async function expectClosed() {
  await waitFor(() => expect(screen.queryByRole('tooltip')).not.toBeInTheDocument())
}

describe('AverageRiskInfo', () => {
  afterEach(() => {
    vi.useRealTimers()
  })

  it('names its button for what it explains, and for which route', () => {
    renderInfo()

    expect(screen.getByRole('button', { name: NAME })).toBeVisible()
    expect(screen.queryByRole('tooltip')).not.toBeInTheDocument()
  })

  it('opens when the pointer rests on it, and closes when it leaves', async () => {
    const { user, button } = renderInfo()

    await user.hover(button)
    expect(await screen.findByRole('tooltip')).toBeVisible()

    await user.unhover(button)
    await expectClosed()
  })

  it('opens when it takes keyboard focus, and closes when focus moves on', async () => {
    const { user, button } = renderInfo()

    await user.tab()
    expect(button).toHaveFocus()
    expect(await screen.findByRole('tooltip')).toBeVisible()

    await user.tab()
    await expectClosed()
  })

  it('opens on a tap, where there is no hover, and a second tap closes it', async () => {
    const { user, button } = renderInfo()

    await user.pointer({ keys: '[TouchA]', target: button })
    expect(await screen.findByRole('tooltip')).toBeVisible()

    await user.pointer({ keys: '[TouchA]', target: button })
    await expectClosed()
  })

  it('stays open after a tap until the driver taps elsewhere', async () => {
    vi.useFakeTimers()
    const { button } = renderInfo()

    // user-event sends no touch events; a phone sends touchstart and touchend before the click.
    fireEvent.touchStart(button)
    fireEvent.touchEnd(button)
    fireEvent.click(button)
    // Two steps, so a close during the first finishes its transition in the second.
    act(() => {
      vi.advanceTimersByTime(5_000)
    })
    act(() => {
      vi.advanceTimersByTime(1_000)
    })
    expect(screen.getByRole('tooltip')).toBeVisible()
    expect(button).toHaveAccessibleDescription(expect.stringContaining('Average risk, 0 to 4'))

    fireEvent.touchEnd(screen.getByRole('button', { name: 'Elsewhere' }))
    fireEvent.click(screen.getByRole('button', { name: 'Elsewhere' }))
    act(() => {
      vi.advanceTimersByTime(1_000)
    })
    expect(screen.queryByRole('tooltip')).not.toBeInTheDocument()
  })

  it('closes when the driver taps elsewhere', async () => {
    const { user, button } = renderInfo()
    await user.pointer({ keys: '[TouchA]', target: button })
    await screen.findByRole('tooltip')

    await user.pointer({ keys: '[TouchA]', target: document.body })

    await expectClosed()
  })

  it('closes on Escape', async () => {
    const { user } = renderInfo()
    await user.tab()
    await screen.findByRole('tooltip')

    await user.keyboard('{Escape}')

    await expectClosed()
  })

  it('explains the 0 to 4 scale level by level, without weather thresholds', async () => {
    const { user } = renderInfo()
    await user.tab()

    const tooltip = await screen.findByRole('tooltip')
    expect(within(tooltip).getByText('Average risk, 0 to 4')).toBeVisible()
    expect(
      within(tooltip)
        .getAllByRole('listitem')
        .map((item) => item.textContent),
    ).toEqual(['0 Low', '1 Moderate', '2 High', '3 Severe', '4 No Travel'])
    expect(tooltip).toHaveTextContent(
      'Each mile counts its checkpoint’s level; this is the average over the route’s miles that have a forecast, so 0.06 means almost every forecast mile is Low.',
    )
    expect(tooltip).toHaveTextContent(
      'It only decides between routes that tie on No Travel, Severe and High miles.',
    )
    expect(tooltip).not.toHaveTextContent(/mph|in\/hr/)
  })

  it('describes its button with the explanation while open', async () => {
    const { user, button } = renderInfo()
    await user.tab()
    await screen.findByRole('tooltip')

    expect(button).toHaveAccessibleName(NAME)
    expect(button).toHaveAccessibleDescription(expect.stringContaining('Average risk, 0 to 4'))
  })
})

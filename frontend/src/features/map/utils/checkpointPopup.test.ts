import { describe, expect, it } from 'vitest'
import type { components } from '../../../api/schema'
import { planProvisional } from '../../../test/fixtures/planProvisional'
import { planRecommended } from '../../../test/fixtures/planRecommended'
import { formatMile, formatWeekdayTime } from '../../../utils/format'
import { riskDisplay } from '../../../utils/riskDisplay'
import { POPUP_CLASS, buildCheckpointPopup } from './checkpointPopup'

type Checkpoint = components['schemas']['Checkpoint']

const ATTACK = '<img src=x onerror=alert(1)>'

function firstCheckpoint(): Checkpoint {
  const checkpoint = planRecommended.routes[0]?.checkpoints[1]
  if (!checkpoint) throw new Error('The fixture needs a second checkpoint')
  return checkpoint
}

describe('buildCheckpointPopup', () => {
  it('shows the mile, the arrival time, the level and the reason', () => {
    const checkpoint = firstCheckpoint()
    const popup = buildCheckpointPopup(checkpoint, 'A', 'UTC')

    expect(popup.textContent).toContain(`Mile ${formatMile(checkpoint.mile)} on Route A`)
    expect(popup.textContent).toContain(`Arrives ${formatWeekdayTime(checkpoint.eta, 'UTC')}`)
    expect(popup.querySelector(`.${POPUP_CLASS.level}`)?.textContent).toBe(
      riskDisplay(checkpoint.risk_level).label,
    )
    expect(popup.querySelector(`.${POPUP_CLASS.reason}`)?.textContent).toBe(checkpoint.reason)
  })

  it('renders a hostile place name and reason as text, creating no elements from them', () => {
    const checkpoint: Checkpoint = {
      ...firstCheckpoint(),
      place: { name: ATTACK, distance_miles: 2 },
      reason: ATTACK,
    }

    const popup = buildCheckpointPopup(checkpoint, 'A')

    expect(popup.querySelector('img')).toBeNull()
    expect(popup.querySelector(`.${POPUP_CLASS.place}`)?.textContent).toBe(ATTACK)
    expect(popup.querySelector(`.${POPUP_CLASS.reason}`)?.textContent).toBe(ATTACK)
  })

  it('says how far away the town is when it is not close', () => {
    const checkpoint: Checkpoint = {
      ...firstCheckpoint(),
      place: { name: 'Rolla, MO', distance_miles: 14.2 },
    }
    expect(buildCheckpointPopup(checkpoint, 'B').textContent).toContain('14 mi from Rolla, MO')
  })

  it('labels a checkpoint with no forecast', () => {
    const checkpoint = planProvisional.routes
      .flatMap((route) => route.checkpoints)
      .find((candidate) => candidate.risk_level === null)
    if (!checkpoint)
      throw new Error('The provisional fixture should have a checkpoint with no forecast')

    const level = buildCheckpointPopup(checkpoint, 'A').querySelector(`.${POPUP_CLASS.level}`)

    expect(level?.textContent).toBe('No forecast')
    expect(level).toHaveAttribute('data-level', 'none')
  })
})

import type { components } from '../../../api/schema'
import { formatMile, formatWeekdayTime } from '../../../utils/format'
import { nearbyPlaceLabel } from '../../../utils/placeLabels'
import { riskDisplay } from '../../../utils/riskDisplay'
import { textElement } from './popupText'

type Checkpoint = components['schemas']['Checkpoint']

/** Class names the map container styles through child selectors. */
export const POPUP_CLASS = {
  root: 'checkpoint-popup',
  title: 'checkpoint-popup__title',
  place: 'checkpoint-popup__place',
  eta: 'checkpoint-popup__eta',
  level: 'checkpoint-popup__level',
  reason: 'checkpoint-popup__reason',
} as const

/** The checkpoint popup's content, built from text nodes only. */
export function buildCheckpointPopup(
  checkpoint: Checkpoint,
  routeId: string,
  timeZone?: string,
): HTMLElement {
  const display = riskDisplay(checkpoint.risk_level)
  const root = document.createElement('div')
  root.className = POPUP_CLASS.root

  root.append(
    textElement('p', POPUP_CLASS.title, `Mile ${formatMile(checkpoint.mile)} on Route ${routeId}`),
  )
  const place = nearbyPlaceLabel(checkpoint.place)
  if (place) root.append(textElement('p', POPUP_CLASS.place, place))
  root.append(
    textElement('p', POPUP_CLASS.eta, `Arrives ${formatWeekdayTime(checkpoint.eta, timeZone)}`),
  )

  const level = textElement('span', POPUP_CLASS.level, display.label)
  level.dataset.level = checkpoint.risk_level ?? 'none'
  const reason = textElement('span', POPUP_CLASS.reason, checkpoint.reason)
  const row = document.createElement('p')
  row.append(level, reason)
  root.append(row)
  return root
}

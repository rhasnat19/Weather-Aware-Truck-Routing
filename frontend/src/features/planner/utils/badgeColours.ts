import { riskDisplay } from '../../../utils/riskDisplay'
import type { RouteBadgeKind } from './routeSummary'

const NO_TRAVEL = riskDisplay('no_travel')

interface BadgeColours {
  bgcolor: string
  color: string
  borderColor: string
}

/** Chip colours per route badge; the verdict's "Recommended route" chip reuses `best`. */
export const BADGE_COLOURS = {
  best: { bgcolor: 'primary.main', color: 'primary.contrastText', borderColor: 'primary.main' },
  leastExposure: {
    bgcolor: 'transparent',
    color: 'verdict.warningAccent',
    borderColor: 'verdict.warningBorder',
  },
  avoid: { bgcolor: NO_TRAVEL.fill, color: NO_TRAVEL.onFill, borderColor: NO_TRAVEL.fill },
  choice: { bgcolor: 'transparent', color: 'text.label', borderColor: 'outline.dashed' },
} satisfies Record<RouteBadgeKind, BadgeColours>

import { useId } from 'react'
import Box from '@mui/material/Box'
import ButtonBase from '@mui/material/ButtonBase'
import Chip, { chipClasses } from '@mui/material/Chip'
import Typography from '@mui/material/Typography'
import type { components } from '../../../api/schema'
import {
  formatAverageRisk,
  formatDuration,
  formatMiles,
  formatWeekdayTime,
} from '../../../utils/format'
import {
  RISKY_LEVELS,
  riskDisplay,
  ZERO_VALUE_DOT,
  type RiskLevel,
} from '../../../utils/riskDisplay'
import { visuallyHidden } from '../../../utils/visuallyHidden'
import { routeBadge, timeVsFastest, type RouteBadgeKind } from '../utils/routeSummary'
import { dotted } from '../utils/textParts'
import { BadgeIcon } from './BadgeIcon'
import { RiskStrip } from './RiskStrip'
import { TextParts } from './TextParts'

type RoutePlan = components['schemas']['RoutePlan']
type RouteOption = components['schemas']['RouteOption']

export interface RouteCardProps {
  plan: RoutePlan
  route: RouteOption
  selected: boolean
  onSelect: (routeId: string) => void
}

const NO_TRAVEL = riskDisplay('no_travel')

const BADGE_COLOURS = {
  best: { bgcolor: 'primary.main', color: 'primary.contrastText', borderColor: 'primary.main' },
  leastExposure: {
    bgcolor: 'transparent',
    color: 'verdict.warningAccent',
    borderColor: 'verdict.warningBorder',
  },
  avoid: { bgcolor: NO_TRAVEL.fill, color: NO_TRAVEL.onFill, borderColor: NO_TRAVEL.fill },
  choice: { bgcolor: 'transparent', color: 'text.label', borderColor: 'outline.dashed' },
} satisfies Record<RouteBadgeKind, { bgcolor: string; color: string; borderColor: string }>

const BADGE_ICON: Record<RouteBadgeKind, 'check' | 'warning' | null> = {
  best: 'check',
  leastExposure: 'warning',
  avoid: 'warning',
  choice: null,
}

// The selected card swaps 1 px + 18/20 padding for 2 px + 17/19, so its size does not change.
const cardSx = {
  display: 'flex',
  flexDirection: 'column',
  alignItems: 'stretch',
  justifyContent: 'flex-start',
  gap: 1.5,
  width: '100%',
  py: 2.25,
  px: 2.5,
  textAlign: 'left',
  // A native button does not inherit the page font.
  fontFamily: 'inherit',
  color: 'text.primary',
  bgcolor: 'surface.main',
  border: 1,
  borderColor: 'surface.border',
  borderRadius: 1.6,
  '@media (hover: hover)': { '&:hover': { borderColor: 'outline.dashed' } },
  '&[aria-pressed="true"]': {
    py: 2.125,
    px: 2.375,
    bgcolor: 'surface.selected',
    border: 2,
    borderColor: 'primary.main',
  },
} as const

/** One route as a toggle button: chip, name, time, risk strip and the miles in risky weather. */
export function RouteCard({ plan, route, selected, onSelect }: RouteCardProps) {
  const id = useId()
  const ids = {
    badge: `${id}-badge`,
    route: `${id}-route`,
    name: `${id}-name`,
    time: `${id}-time`,
    strip: `${id}-strip`,
    risky: `${id}-risky`,
    average: `${id}-average`,
    unknown: `${id}-unknown`,
  }
  const badge = routeBadge(route, plan.recommendation)
  const icon = BADGE_ICON[badge.kind]
  const vsFastest = timeVsFastest(route, plan)
  const unknownMiles = route.miles_by_level.unknown
  const labelledBy = [ids.badge, ids.route, route.name === null ? null : ids.name]
  const describedBy = [
    ids.time,
    ids.strip,
    ids.risky,
    ids.average,
    unknownMiles > 0 ? ids.unknown : null,
  ]

  return (
    <ButtonBase
      aria-pressed={selected}
      aria-labelledby={labelledBy.filter(Boolean).join(' ')}
      aria-describedby={describedBy.filter(Boolean).join(' ')}
      onClick={() => onSelect(route.id)}
      sx={cardSx}
    >
      <Box
        component="span"
        sx={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 1 }}
      >
        <Chip
          id={ids.badge}
          component="span"
          label={badge.label}
          icon={icon ? <BadgeIcon kind={icon} /> : undefined}
          sx={{
            border: 1,
            maxWidth: '100%',
            [`& .${chipClasses.icon}`]: { color: 'inherit' },
            ...BADGE_COLOURS[badge.kind],
          }}
        />
        <Typography
          id={ids.route}
          variant="h6"
          component="span"
          sx={{ fontSize: '0.9375rem', letterSpacing: '0.3px', color: 'text.muted', flex: 'none' }}
        >
          {`Route ${route.id}`}
        </Typography>
      </Box>
      <Typography
        id={ids.name}
        variant="cardTitle"
        component="span"
        sx={{ color: 'text.heading', overflowWrap: 'anywhere' }}
      >
        {route.name ?? `Route ${route.id}`}
      </Typography>
      <Box
        id={ids.time}
        component="span"
        sx={{
          display: 'flex',
          flexWrap: 'wrap',
          alignItems: 'baseline',
          rowGap: 0.25,
          columnGap: 1.25,
        }}
      >
        <Typography
          variant="metric"
          component="span"
          sx={{ color: 'text.heading', whiteSpace: 'nowrap' }}
        >
          {formatDuration(route.travel_time_s)}
        </Typography>{' '}
        {vsFastest && (
          <Typography
            variant="subtitle2"
            component="span"
            sx={{ color: vsFastest.fastest ? 'primary.main' : 'text.label', whiteSpace: 'nowrap' }}
          >
            {vsFastest.label}
          </Typography>
        )}{' '}
        <Typography
          variant="note"
          component="span"
          sx={{ flexBasis: '100%', color: 'text.secondary' }}
        >
          <TextParts
            parts={dotted([
              formatMiles(route.distance_miles, { whole: true }),
              `arrives ${formatWeekdayTime(route.arrival_time)}`,
            ])}
          />
        </Typography>
      </Box>
      <RiskStrip route={route} summaryId={ids.strip} />
      <Box
        id={ids.risky}
        component="span"
        sx={{ display: 'flex', flexDirection: 'column', gap: 1 }}
      >
        <Typography
          variant="caption"
          component="span"
          sx={{ fontWeight: 600, color: 'text.secondary' }}
        >
          Miles in risky weather
        </Typography>{' '}
        <Box
          component="span"
          sx={{ display: 'grid', gridTemplateColumns: 'repeat(3, minmax(0, 1fr))', gap: 1 }}
        >
          {RISKY_LEVELS.map((level) => (
            <RiskyMiles key={level} level={level} miles={route.miles_by_level[level]} />
          ))}
        </Box>
      </Box>
      <AverageRisk id={ids.average} value={route.average_risk} />
      {unknownMiles > 0 && (
        <Typography
          id={ids.unknown}
          variant="caption"
          component="span"
          sx={{
            color: 'text.label',
            borderTop: 1,
            borderTopStyle: 'dashed',
            borderColor: 'outline.dashed',
            pt: 1,
          }}
        >
          <TextParts
            parts={['No forecast yet for ', { keep: formatMiles(unknownMiles) }, ' of this route']}
          />
        </Typography>
      )}
    </ButtonBase>
  )
}

// The ranking's third criterion, so a card that ranks lower on it shows why; its own block, as it is not miles.
function AverageRisk({ id, value }: { id: string; value: number | null }) {
  const formatted = value === null ? null : formatAverageRisk(value)
  // Muted like a zero mile count, so the eye is not drawn to "0.00".
  const quiet = formatted === null || formatted === formatAverageRisk(0)
  return (
    <Box id={id} component="span" sx={{ display: 'block', minWidth: 0 }}>
      <Box
        component="span"
        aria-hidden="true"
        sx={{ display: 'flex', flexDirection: 'column', gap: 0.375 }}
      >
        <Typography
          variant="caption"
          component="span"
          sx={{ color: 'text.secondary', whiteSpace: 'nowrap' }}
        >
          Average risk (0–4)
        </Typography>
        <Typography
          variant="h4"
          component="span"
          sx={{ fontSize: '1.25rem', color: quiet ? 'text.muted' : 'text.heading' }}
        >
          {formatted ?? '–'}
        </Typography>
      </Box>
      {/* Read out in words: "(0–4)" would be read as "0 dash 4". */}
      <Box component="span" sx={visuallyHidden}>
        {formatted === null
          ? ' Average risk unknown: this route has no forecast.'
          : ` Average risk ${formatted} on a scale of 0 to 4.`}
      </Box>
    </Box>
  )
}

function RiskyMiles({ level, miles }: { level: RiskLevel; miles: number }) {
  const display = riskDisplay(level)
  const any = miles > 0
  return (
    <Box
      component="span"
      sx={{ display: 'flex', flexDirection: 'column', gap: 0.375, minWidth: 0 }}
    >
      <Typography
        variant="caption"
        component="span"
        sx={{ display: 'flex', alignItems: 'center', gap: 0.75, color: 'text.secondary' }}
      >
        <Box
          component="span"
          aria-hidden="true"
          sx={{
            width: 9,
            height: 9,
            borderRadius: '50%',
            flex: 'none',
            bgcolor: any ? display.fill : ZERO_VALUE_DOT,
          }}
        />
        {display.label}
      </Typography>{' '}
      <Typography
        variant="h4"
        component="span"
        // Zero is dimmed, but text.muted rather than the drawn #6F7D76, which is under AA contrast here.
        sx={{ fontSize: '1.25rem', color: any ? 'text.heading' : 'text.muted' }}
      >
        {formatMiles(miles)}
      </Typography>{' '}
    </Box>
  )
}

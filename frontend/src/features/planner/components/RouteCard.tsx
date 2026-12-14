import { useId } from 'react'
import Box from '@mui/material/Box'
import ButtonBase from '@mui/material/ButtonBase'
import Chip, { chipClasses } from '@mui/material/Chip'
import { iconButtonClasses } from '@mui/material/IconButton'
import Typography from '@mui/material/Typography'
import type { SxProps, Theme } from '@mui/material/styles'
import type { components } from '../../../api/schema'
import {
  formatAverageRisk,
  formatDuration,
  formatMiles,
  formatWeekdayTime,
} from '../../../utils/format'
import { assertNever } from '../../../utils/assertNever'
import { riskDisplay } from '../../../utils/riskDisplay'
import { visuallyHidden } from '../../../utils/visuallyHidden'
import {
  riskyMiles,
  routeBadge,
  timeVsFastest,
  type RiskyLevelMiles,
  type RiskyMiles,
  type RouteBadgeKind,
} from '../utils/routeSummary'
import { dotted } from '../utils/textParts'
import { AverageRiskInfo, INFO_BUTTON_INSET, INFO_BUTTON_SIZE } from './AverageRiskInfo'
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
const LOW = riskDisplay('low')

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

// Padding in spacing units (18/20 px) in a 1 px border; selected, it is 17/19 in a 2 px border, so the size holds.
const PAD_X = 2.5
const PAD_Y = 2.25
// The risk row's gap between wrapped lines, and between the average and the ⓘ, in spacing units.
const ROW_GAP = 0.75
const VALUE_GAP = 0.25
const TAP_TARGET = 44

const cardSx = {
  display: 'flex',
  flexDirection: 'column',
  alignItems: 'stretch',
  justifyContent: 'flex-start',
  gap: 1.5,
  width: '100%',
  py: PAD_Y,
  px: PAD_X,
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
    py: PAD_Y - 0.125,
    px: PAD_X - 0.125,
    bgcolor: 'surface.selected',
    border: 2,
    borderColor: 'primary.main',
  },
} as const

// Outside the button (no buttons in buttons), over the room the risk row leaves; its icon meets the content edge.
const infoSx: SxProps<Theme> = (theme) => {
  const extra = TAP_TARGET - INFO_BUTTON_SIZE
  return {
    position: 'absolute',
    right: `calc(${theme.spacing(PAD_X)} + 1px - ${INFO_BUTTON_INSET}px)`,
    bottom: `calc(${theme.spacing(PAD_Y)} + 1px)`,
    display: 'flex',
    // A 44 px tap area: 6 px up and 2 px left (the gaps, so off the pills and value), the rest right and down.
    [`& .${iconButtonClasses.root}::after`]: {
      content: '""',
      position: 'absolute',
      top: `calc(-1 * ${theme.spacing(ROW_GAP)})`,
      bottom: `calc(${theme.spacing(ROW_GAP)} - ${extra}px)`,
      left: `calc(-1 * ${theme.spacing(VALUE_GAP)})`,
      right: `calc(${theme.spacing(VALUE_GAP)} - ${extra}px)`,
    },
  }
}

/** One route as a toggle button (chip, name, time, risk strip, risk above Moderate, average risk) and its ⓘ. */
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
  const risky = riskyMiles(route.miles_by_level)
  const unknownMiles = route.miles_by_level.unknown
  const labelledBy = [ids.badge, ids.route, route.name === null ? null : ids.name]
  const describedBy = [
    ids.time,
    ids.strip,
    unknownMiles > 0 ? ids.unknown : null,
    risky.kind === 'noForecast' ? null : ids.risky,
    ids.average,
  ]

  return (
    <Box sx={{ position: 'relative' }}>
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
            sx={{
              fontSize: '0.9375rem',
              letterSpacing: '0.3px',
              color: 'text.muted',
              flex: 'none',
            }}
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
              sx={{
                color: vsFastest.fastest ? 'primary.main' : 'text.label',
                whiteSpace: 'nowrap',
              }}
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
        {/* Under the strip whose grey it explains, so the risk row stays last beside the ⓘ. */}
        {unknownMiles > 0 && (
          <Typography
            id={ids.unknown}
            variant="caption"
            component="span"
            sx={{ color: 'text.label' }}
          >
            <TextParts
              parts={[
                'No forecast yet for ',
                { keep: formatMiles(unknownMiles) },
                ' of this route',
              ]}
            />
          </Typography>
        )}
        <Box
          component="span"
          sx={{
            display: 'flex',
            flexWrap: 'wrap',
            alignItems: 'center',
            columnGap: 0.75,
            rowGap: ROW_GAP,
          }}
        >
          {risky.kind !== 'noForecast' && (
            <Box id={ids.risky} component="span" sx={visuallyHidden}>
              {risky.summary}
            </Box>
          )}
          <RiskAboveModerate risky={risky} />
          <AverageRisk id={ids.average} value={route.average_risk} />
        </Box>
      </ButtonBase>
      <Box sx={infoSx}>
        <AverageRiskInfo routeId={route.id} />
      </Box>
    </Box>
  )
}

// Unknown miles are never shown as calm: "in the forecast" qualifies the claim, and no forecast makes none.
function RiskAboveModerate({ risky }: { risky: RiskyMiles }) {
  switch (risky.kind) {
    case 'levels':
      return risky.levels.map((level) => <RiskyPill key={level.level} level={level} />)
    case 'clear':
      return <NothingAboveModerate inForecast={false} />
    case 'clearInForecast':
      return <NothingAboveModerate inForecast />
    case 'noForecast':
      return null
    default:
      return assertNever(risky)
  }
}

function RiskyPill({ level }: { level: RiskyLevelMiles }) {
  return (
    <Chip
      component="span"
      size="small"
      aria-hidden="true"
      icon={
        <Box
          component="span"
          sx={{ width: 9, height: 9, borderRadius: '50%', flex: 'none', bgcolor: level.fill }}
        />
      }
      label={level.text}
      sx={{
        border: 1,
        borderColor: 'surface.border',
        bgcolor: 'surface.inner',
        color: 'text.heading',
      }}
    />
  )
}

// Quiet, so a calm route reads as calm; exact, as High, Severe and No Travel are all that is above Moderate.
function NothingAboveModerate({ inForecast }: { inForecast: boolean }) {
  return (
    <Typography
      variant="caption"
      component="span"
      aria-hidden="true"
      sx={{ display: 'inline-flex', alignItems: 'center', gap: 0.5, color: 'text.muted' }}
    >
      {!inForecast && <BadgeIcon kind="check" />}
      {inForecast ? 'Nothing above Moderate in the forecast' : 'Nothing above Moderate'}
    </Typography>
  )
}

// The ranking's fourth criterion, after No Travel, Severe and High miles, so a card that ranks lower on it shows why.
function AverageRisk({ id, value }: { id: string; value: number | null }) {
  const formatted = value === null ? null : formatAverageRisk(value)
  // Muted like "Nothing above Moderate", so the eye is not drawn to "0.00".
  const quiet = formatted === null || formatted === formatAverageRisk(0)
  return (
    <Box
      id={id}
      component="span"
      sx={{
        ml: 'auto',
        alignSelf: 'flex-end',
        display: 'inline-flex',
        alignItems: 'center',
        gap: VALUE_GAP,
      }}
    >
      <Typography
        variant="caption"
        component="span"
        aria-hidden="true"
        sx={{ color: 'text.secondary', whiteSpace: 'nowrap' }}
      >
        Avg risk{' '}
        <Box
          component="span"
          sx={{ fontWeight: 600, color: quiet ? 'text.muted' : 'text.heading' }}
        >
          {formatted ?? '–'}
        </Box>
      </Typography>
      {/* Read out with the scale's ends in words; "0–4" would be read as "0 dash 4". */}
      <Box component="span" sx={visuallyHidden}>
        {formatted === null
          ? 'Average risk unknown: this route has no forecast.'
          : `Average risk ${formatted} on a scale of ${LOW.index}, ${LOW.label}, to ${NO_TRAVEL.index}, ${NO_TRAVEL.label}.`}
      </Box>
      {/* Room for the ⓘ; the button itself is the card's sibling. */}
      <Box
        component="span"
        aria-hidden="true"
        sx={{ width: INFO_BUTTON_SIZE - INFO_BUTTON_INSET, height: INFO_BUTTON_SIZE, flex: 'none' }}
      />
    </Box>
  )
}

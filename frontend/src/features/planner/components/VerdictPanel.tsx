import { useId } from 'react'
import Box from '@mui/material/Box'
import Chip, { chipClasses } from '@mui/material/Chip'
import Stack from '@mui/material/Stack'
import Typography from '@mui/material/Typography'
import { keyframes, type Theme } from '@mui/material/styles'
import type { components } from '../../../api/schema'
import { assertNever } from '../../../utils/assertNever'
import { STAGGER_MS, enter } from '../../../utils/motion'
import { BADGE_COLOURS } from '../utils/badgeColours'
import { verdictCopy, type VerdictFigure } from '../utils/verdictCopy'
import { BadgeIcon } from './BadgeIcon'
import { TextParts } from './TextParts'

type RoutePlan = components['schemas']['RoutePlan']
type RecommendationStatus = components['schemas']['RecommendationStatus']

export interface VerdictPanelProps {
  plan: RoutePlan
  driverName: string // '' when the driver gave no name
}

const HIGHLIGHT_MS = 1200

// Ends at the ring's resting opacity, 0, so reduced motion shows nothing extra.
const sweep = keyframes`
  from {
    opacity: 0.6;
    transform: scale(1);
  }
  to {
    opacity: 0;
    transform: scale(1.02);
  }
`

function frame(status: RecommendationStatus) {
  switch (status) {
    case 'recommended':
      return {
        label: 'Recommended route',
        icon: 'check' as const,
        chip: { ...BADGE_COLOURS.best, borderStyle: 'solid' },
        ring: 'primary.main',
        sx: (theme: Theme) => ({
          bgcolor: 'surface.main',
          backgroundImage: theme.vars.palette.verdict.recommendedBg,
          border: '2px solid',
          borderColor: 'primary.main',
          boxShadow: `0 0 32px ${theme.vars.palette.verdict.recommendedGlow}`,
        }),
      }
    case 'provisional':
      return {
        label: 'Provisional recommendation',
        icon: null,
        chip: {
          bgcolor: 'transparent',
          color: 'primary.main',
          borderColor: 'verdict.provisionalBorder',
          borderStyle: 'dashed',
        },
        ring: 'verdict.provisionalBorder',
        sx: {
          bgcolor: 'surface.main',
          border: '2px dashed',
          borderColor: 'verdict.provisionalBorder',
        },
      }
    case 'no_clear_route':
      return {
        label: 'Weather warning',
        icon: 'warning' as const,
        chip: {
          bgcolor: 'warning.main',
          color: 'warning.contrastText',
          borderColor: 'warning.main',
          borderStyle: 'solid',
        },
        ring: 'verdict.warningBorder',
        sx: {
          bgcolor: 'verdict.warningBg',
          border: '2px solid',
          borderColor: 'verdict.warningBorder',
        },
      }
    default:
      return assertNever(status)
  }
}

/** The verdict: which route to take, why, and three figures. The planner's status announces it. */
export function VerdictPanel({ plan, driverName }: VerdictPanelProps) {
  const titleId = useId()
  const { recommendation } = plan
  const route =
    plan.routes.find((option) => option.id === recommendation.route_id) ?? plan.routes[0]
  if (!route) return null
  const { label, icon, chip, ring, sx } = frame(recommendation.status)
  const copy = verdictCopy(plan, route, driverName)
  // A new key replays the highlight alone; the panel and its content stay mounted.
  const highlightKey = [route.id, recommendation.status, recommendation.decided_by].join(':')
  return (
    <Box
      component="section"
      aria-labelledby={titleId}
      sx={[
        sx,
        {
          position: 'relative',
          borderRadius: 1.8,
          py: 3.75,
          px: { xs: 2.5, sm: 4.25 },
          display: 'flex',
          flexWrap: 'wrap',
          rowGap: 3,
          columnGap: 5.5,
          alignItems: 'center',
        },
        enter(),
      ]}
    >
      <Box
        key={highlightKey}
        component="span"
        aria-hidden="true"
        data-testid="verdict-highlight"
        sx={(theme) => ({
          position: 'absolute',
          // Over the 2 px border, with the panel's own corners.
          inset: -2,
          borderRadius: 'inherit',
          color: ring,
          border: '2px solid currentColor',
          boxShadow: '0 0 24px currentColor',
          opacity: 0,
          pointerEvents: 'none',
          animation: `${sweep} ${HIGHLIGHT_MS}ms ${theme.transitions.easing.easeOut}`,
        })}
      />
      <Stack sx={{ flex: '1 1 420px', minWidth: 0, gap: 1.5 }}>
        <Chip
          label={label}
          icon={icon ? <BadgeIcon kind={icon} /> : undefined}
          sx={{
            alignSelf: 'flex-start',
            maxWidth: '100%',
            border: 1,
            typography: 'subtitle2',
            [`& .${chipClasses.icon}`]: { color: 'inherit' },
            ...chip,
          }}
        />
        <Typography
          id={titleId}
          variant="display"
          sx={{ color: 'text.heading', overflowWrap: 'anywhere' }}
        >
          {copy.title}
        </Typography>
        <Typography sx={{ color: 'text.body', maxWidth: '58ch' }}>{copy.text}</Typography>
      </Stack>
      <Box
        sx={{
          flex: '1 1 480px',
          minWidth: 0,
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fit, minmax(min(150px, 100%), 1fr))',
          gap: 1.5,
        }}
      >
        {copy.figures.map((figure, index) => (
          <FigureCard key={figure.slot} figure={figure} delayMs={(index + 1) * STAGGER_MS} />
        ))}
      </Box>
    </Box>
  )
}

function FigureCard({ figure, delayMs }: { figure: VerdictFigure; delayMs: number }) {
  const labelId = useId()
  return (
    <Stack
      role="group"
      aria-labelledby={labelId}
      sx={{
        minWidth: 0,
        containerType: 'inline-size',
        bgcolor: 'surface.inner',
        border: 1,
        borderColor: 'surface.border',
        borderRadius: 1.4,
        py: 2.25,
        px: 2.5,
        gap: 0.75,
        ...enter({ delayMs }),
      }}
    >
      <Typography id={labelId} variant="subtitle2" component="p" sx={{ color: 'text.secondary' }}>
        {figure.label}
      </Typography>
      <Typography
        variant="figure"
        sx={(theme) => ({
          color: 'text.heading',
          whiteSpace: 'nowrap',
          // Drawn size where it fits; shrinks with a narrow card instead of spilling out of it.
          fontSize: `min(${String(theme.typography.figure.fontSize)}, 25cqi)`,
        })}
      >
        {figure.value}
      </Typography>
      <Typography variant="note" sx={{ color: 'text.secondary' }}>
        <TextParts parts={figure.sub} />
      </Typography>
    </Stack>
  )
}

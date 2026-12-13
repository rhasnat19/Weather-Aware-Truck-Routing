import { useId } from 'react'
import Box from '@mui/material/Box'
import Stack from '@mui/material/Stack'
import Typography from '@mui/material/Typography'
import type { components } from '../../../api/schema'
import { assertNever } from '../../../utils/assertNever'
import { verdictCopy, type VerdictFigure } from '../utils/verdictCopy'
import { TextParts } from './TextParts'

type RoutePlan = components['schemas']['RoutePlan']
type RecommendationStatus = components['schemas']['RecommendationStatus']

export interface VerdictPanelProps {
  plan: RoutePlan
  driverName: string // '' when the driver gave no name
}

function frame(status: RecommendationStatus) {
  switch (status) {
    case 'recommended':
      return {
        label: 'Recommended route',
        accent: 'primary.main',
        sx: { bgcolor: 'surface.main', border: '2px solid', borderColor: 'primary.main' },
      }
    case 'provisional':
      return {
        label: 'Provisional recommendation',
        accent: 'primary.main',
        sx: {
          bgcolor: 'surface.main',
          border: '2px dashed',
          borderColor: 'verdict.provisionalBorder',
        },
      }
    case 'no_clear_route':
      return {
        label: 'Weather warning',
        accent: 'verdict.warningAccent',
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
  const { label, accent, sx } = frame(recommendation.status)
  const copy = verdictCopy(plan, route, driverName)
  return (
    <Box
      component="section"
      aria-labelledby={titleId}
      sx={{
        ...sx,
        borderRadius: 1.8,
        py: 3.75,
        px: { xs: 2.5, sm: 4.25 },
        display: 'flex',
        flexWrap: 'wrap',
        rowGap: 3,
        columnGap: 5.5,
        alignItems: 'center',
      }}
    >
      <Stack sx={{ flex: '1 1 420px', minWidth: 0, gap: 1.5 }}>
        <Typography variant="h5" component="p" sx={{ color: accent }}>
          {label}
        </Typography>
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
        {copy.figures.map((figure) => (
          <FigureCard key={figure.label} figure={figure} />
        ))}
      </Box>
    </Box>
  )
}

function FigureCard({ figure }: { figure: VerdictFigure }) {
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

import Box from '@mui/material/Box'
import type { components } from '../../../api/schema'
import { NO_FORECAST } from '../../../utils/riskDisplay'
import { visuallyHidden } from '../../../utils/visuallyHidden'
import { riskSummary, stripRuns } from '../utils/routeSummary'

type RouteOption = components['schemas']['RouteOption']

export interface RiskStripProps {
  route: RouteOption
  /** Id of the text alternative, for the card's description. */
  summaryId: string
}

/** The route's checkpoint spans as one bar, coloured by level, with a text alternative. */
export function RiskStrip({ route, summaryId }: RiskStripProps) {
  const distance = route.distance_miles
  const drawable = Number.isFinite(distance) && distance > 0
  return (
    <Box component="span" sx={{ display: 'block' }}>
      <Box
        component="span"
        aria-hidden="true"
        sx={{
          display: 'flex',
          height: 10,
          borderRadius: 0.5,
          overflow: 'hidden',
          bgcolor: NO_FORECAST.strip,
        }}
      >
        {drawable && (
          // Rect attributes carry the per-span geometry, so no style is generated per segment.
          <svg
            viewBox={`0 0 ${distance} 1`}
            preserveAspectRatio="none"
            width="100%"
            height="100%"
            focusable="false"
          >
            {stripRuns(route).map((run) => (
              <rect
                key={run.startMile}
                x={run.startMile}
                y={0}
                width={run.endMile - run.startMile}
                height={1}
                fill={run.fill}
              />
            ))}
          </svg>
        )}
      </Box>
      <Box component="span" id={summaryId} sx={visuallyHidden}>
        {riskSummary(route.miles_by_level)}
      </Box>
    </Box>
  )
}

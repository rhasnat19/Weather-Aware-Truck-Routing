import Box from '@mui/material/Box'
import type { ApiFieldErrors } from '../../../api/errors'
import { ErrorBoundary } from '../../../components/ErrorBoundary'
import type { Trip } from '../../../utils/trip'
import { SIDE_BY_SIDE_MIN_WIDTH } from '../utils/setupLayout'
import { HeroPanel } from './HeroPanel'
import { TripForm } from './TripForm'

export interface TripSetupScreenProps {
  initialTrip: Trip | null
  serverErrors: ApiFieldErrors | null
  onSubmit: (trip: Trip) => void
}

/** Screen 1: the hero beside the trip form; the two stack when the window is narrow. */
export function TripSetupScreen({ initialTrip, serverErrors, onSubmit }: TripSetupScreenProps) {
  return (
    // One breakpoint drives both the stacking and the hero's stacked look, so they always agree.
    <Box
      sx={(theme) => ({
        minHeight: '100vh',
        display: 'flex',
        flexDirection: 'column',
        bgcolor: 'background.default',
        [theme.breakpoints.up(SIDE_BY_SIDE_MIN_WIDTH)]: { flexDirection: 'row' },
      })}
    >
      <title>Plan a trip · Weather-Aware Truck Routing</title>
      <HeroPanel />
      <Box
        component="main"
        sx={(theme) => ({
          flex: '1 1 auto',
          minWidth: 0,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          py: 6,
          // The design's padding: 5% of the window, between 24 and 72 px.
          px: `clamp(${theme.spacing(3)}, 5vw, ${theme.spacing(9)})`,
          [theme.breakpoints.up(SIDE_BY_SIDE_MIN_WIDTH)]: { flex: '1 1 480px' },
        })}
      >
        <ErrorBoundary region="the trip form">
          <TripForm initialTrip={initialTrip} serverErrors={serverErrors} onSubmit={onSubmit} />
        </ErrorBoundary>
      </Box>
    </Box>
  )
}

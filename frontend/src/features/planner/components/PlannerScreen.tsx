import { useEffect, useRef, useState, type ReactNode } from 'react'
import Alert from '@mui/material/Alert'
import AlertTitle from '@mui/material/AlertTitle'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import LinearProgress from '@mui/material/LinearProgress'
import Typography from '@mui/material/Typography'
import { useQuery } from '@tanstack/react-query'
import { ApiError, type ApiFieldErrors } from '../../../api/errors'
import type { components } from '../../../api/schema'
import { ErrorBoundary } from '../../../components/ErrorBoundary'
import { formatLoad } from '../../../utils/format'
import { shortPlaceLabel } from '../../../utils/placeLabels'
import type { RenderRouteMap } from '../../../utils/mapSlot'
import { CHECKPOINT_INTERVALS, toPlanRequest, type Trip } from '../../../utils/trip'
import { visuallyHidden } from '../../../utils/visuallyHidden'
import { routePlanOptions } from '../api/routePlan'
import { verdictTitle } from '../utils/verdictCopy'
import { PlanError, type PlanErrorProps } from './PlanError'
import { PlanLoading } from './PlanLoading'
import { PlannerHeader } from './PlannerHeader'
import { PlanResults } from './PlanResults'
import { TripBar } from './TripBar'

type RoutePlan = components['schemas']['RoutePlan']

export interface PlannerScreenProps {
  trip: Trip
  /** A changed trip (a load chip, a wider interval) is a new request, so the plan re-runs. */
  onTripChange: (trip: Trip) => void
  /** Back to the form; carries the API's 400 field errors so they show beside the fields. */
  onEditTrip: (serverErrors: ApiFieldErrors | null) => void
  statusChip: ReactNode
  renderMap: RenderRouteMap
}

/** Screen 2: header, trip bar, then every state of the plan request. */
export function PlannerScreen({
  trip,
  onTripChange,
  onEditTrip,
  statusChip,
  renderMap,
}: PlannerScreenProps) {
  const mainRef = useRef<HTMLElement>(null)
  const { data, error, isError, isPaused, isPlaceholderData, refetch } = useQuery(
    routePlanOptions(toPlanRequest(trip)),
  )
  // Stamped with its plan, so a new plan restarts at its recommendation; a key would remount the map.
  const [pick, setPick] = useState<{ plan: RoutePlan; routeId: string } | null>(null)

  // The form that submitted this screen is gone; start keyboard and screen reader users here.
  useEffect(() => {
    mainRef.current?.focus()
  }, [])

  const serverErrors =
    isError && error instanceof ApiError && error.code === 'validation_error' ? error.fields : null
  const editTrip = () => onEditTrip(serverErrors)
  const widerInterval = CHECKPOINT_INTERVALS.find((miles) => miles > trip.intervalMiles) ?? null

  const errorProps: PlanErrorProps = {
    error,
    widerInterval,
    onRetry: () => refetch(),
    onEditTrip: editTrip,
    onUseInterval: (intervalMiles) => onTripChange({ ...trip, intervalMiles }),
  }
  // Empty until a plan for this trip is on screen, and again while another load's plan stands in, so each verdict is announced.
  const announcement =
    data !== undefined && !isPlaceholderData && data.routes.length > 0
      ? verdictTitle(data.recommendation, trip.driverName)
      : ''

  // Data first: a plan for this request stays on screen if a later fetch of the same request fails.
  let body: ReactNode
  if (data === undefined) {
    body = isError ? <PlanError {...errorProps} /> : <PlanLoading offline={isPaused} />
  } else if (data.routes.length === 0) {
    body = (
      <Alert severity="info" role="status" sx={{ maxWidth: 760 }}>
        <AlertTitle>No routes came back for this trip</AlertTitle>
        <Typography variant="body2" sx={{ mb: 2 }}>
          Try different places or another departure time.
        </Typography>
        <Button variant="outlined" onClick={editTrip}>
          Edit trip
        </Button>
      </Alert>
    )
  } else {
    const pickedId = pick?.plan === data ? pick.routeId : null
    const selectedRoute =
      data.routes.find((route) => route.id === pickedId) ??
      data.routes.find((route) => route.id === data.recommendation.route_id) ??
      data.routes[0]
    // Placeholder data only ever comes from a load chip: the plan never refetches on its own.
    const progress = isPlaceholderData
      ? `${isPaused ? 'You’re offline. ' : ''}Showing the ${formatLoad(data.load_weight_lb)} lb plan until the ${formatLoad(trip.loadWeightLb)} lb plan arrives…`
      : null
    body = (
      <Box>
        {/* Mounted with the plan and filled later, so the update is announced. */}
        <Box role="status">
          {progress && (
            <Box sx={{ mb: 2.5 }}>
              <Typography variant="body2" sx={{ color: 'text.secondary', mb: 1 }}>
                {progress}
              </Typography>
              <LinearProgress aria-hidden="true" />
            </Box>
          )}
        </Box>
        {/* Always rendered, only restyled: another wrapper here would remount the map. */}
        <Box
          aria-busy={isPlaceholderData}
          inert={isPlaceholderData}
          sx={(theme) => ({
            opacity: isPlaceholderData ? 0.45 : 1,
            transition: theme.transitions.create('opacity'),
          })}
        >
          {selectedRoute && (
            <ErrorBoundary region="the route plan">
              <PlanResults
                plan={data}
                replanning={isPlaceholderData}
                selectedRoute={selectedRoute}
                onSelectRoute={(routeId) => setPick({ plan: data, routeId })}
                driverName={trip.driverName}
                destinationLabel={trip.destination.label}
                renderMap={renderMap}
              />
            </ErrorBoundary>
          )}
        </Box>
      </Box>
    )
  }

  return (
    <Box
      sx={{ minHeight: '100vh', bgcolor: 'background.default', fontVariantNumeric: 'tabular-nums' }}
    >
      <title>{`${shortPlaceLabel(trip.origin.label)} to ${shortPlaceLabel(trip.destination.label)} · Weather-Aware Truck Routing`}</title>
      <PlannerHeader driverName={trip.driverName} statusChip={statusChip} />
      <TripBar
        trip={trip}
        onLoadChange={(loadWeightLb) => onTripChange({ ...trip, loadWeightLb })}
        onEditTrip={editTrip}
      />
      <Box
        component="main"
        ref={mainRef}
        tabIndex={-1}
        aria-label="Route plan"
        sx={{
          maxWidth: 1360,
          mx: 'auto',
          px: { xs: 2, sm: 4 },
          pt: 4,
          pb: 7,
          '&:focus': { outline: 'none' },
        }}
      >
        <Box role="status" sx={visuallyHidden}>
          {announcement}
        </Box>
        {body}
      </Box>
    </Box>
  )
}

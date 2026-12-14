import { Suspense, lazy, useEffect, useState } from 'react'
import Box from '@mui/material/Box'
import { useQueryClient } from '@tanstack/react-query'
import type { ApiFieldErrors } from './api/errors'
import { ErrorBoundary } from './components/ErrorBoundary'
import { healthOptions } from './features/health/api/health'
import { HealthChip } from './features/health/components/HealthChip'
import { MapLoading } from './features/map/components/MapLoading'
import { MapUnavailable } from './features/map/components/MapUnavailable'
import { forgetRoutePlans } from './features/planner/api/routePlan'
import { PlanLoading } from './features/planner/components/PlanLoading'
import { TripSetupScreen } from './features/trip/components/TripSetupScreen'
import type { RouteMapSlotProps } from './utils/mapSlot'
import { enter } from './utils/motion'
import type { Trip } from './utils/trip'

type AppState =
  | { screen: 'setup'; trip: Trip | null; serverErrors: ApiFieldErrors | null }
  | { screen: 'planner'; trip: Trip }

// The trip form's chunk holds neither the planner nor MapLibre.
const importPlannerScreen = () => import('./features/planner/components/PlannerScreen')
const importRouteMap = () => import('./features/map/components/RouteMap')

const PlannerScreen = lazy(() =>
  importPlannerScreen().then((module) => ({ default: module.PlannerScreen })),
)
const RouteMap = lazy(() => importRouteMap().then((module) => ({ default: module.RouteMap })))

// Each screen fades in as it mounts; the two keys keep React from reusing one wrapper for both.
const screenEnterSx = enter({ motion: 'fade', speed: 'shorter' })

// Warm-up only: if it fails, whatever uses the result reports the failure.
function preload(load: () => Promise<unknown>): void {
  load().catch(() => undefined)
}

function renderRouteMap(props: RouteMapSlotProps) {
  return (
    <ErrorBoundary region="the route map" fallback={(reset) => <MapUnavailable onRetry={reset} />}>
      <Suspense fallback={<MapLoading />}>
        <RouteMap {...props} />
      </Suspense>
    </ErrorBoundary>
  )
}

function PlannerScreenLoading() {
  return (
    <Box sx={{ minHeight: '100vh', bgcolor: 'background.default' }}>
      <Box sx={{ maxWidth: 1360, mx: 'auto', px: { xs: 2, sm: 4 }, pt: 4, pb: 7 }}>
        <PlanLoading />
      </Box>
    </Box>
  )
}

/** Two screens and one state value; no router. */
export default function App() {
  const [state, setState] = useState<AppState>({ screen: 'setup', trip: null, serverErrors: null })
  const queryClient = useQueryClient()

  // Fetch the planner while the driver fills in the form, so submitting never waits on it.
  useEffect(() => {
    preload(importPlannerScreen)
  }, [])

  // A sleeping API starts waking before the first place search; the planner's HealthChip reuses the answer.
  useEffect(() => {
    preload(() => queryClient.query(healthOptions))
  }, [queryClient])

  if (state.screen === 'planner') {
    return (
      <Box key="planner" sx={screenEnterSx}>
        <ErrorBoundary region="the route planner">
          <Suspense fallback={<PlannerScreenLoading />}>
            <PlannerScreen
              trip={state.trip}
              onTripChange={(trip) => setState({ screen: 'planner', trip })}
              onEditTrip={(serverErrors) => {
                setState({ screen: 'setup', trip: state.trip, serverErrors })
                window.scrollTo({ top: 0 })
              }}
              statusChip={<HealthChip />}
              renderMap={renderRouteMap}
            />
          </Suspense>
        </ErrorBoundary>
      </Box>
    )
  }

  return (
    <Box key="setup" sx={screenEnterSx}>
      <TripSetupScreen
        initialTrip={state.trip}
        serverErrors={state.serverErrors}
        onSubmit={(trip) => {
          // A plan is a snapshot: a new submit always asks the server again, even for the same trip.
          forgetRoutePlans(queryClient)
          // The map downloads while the plan is computed, not after it arrives.
          preload(importRouteMap)
          setState({ screen: 'planner', trip })
          window.scrollTo({ top: 0 })
        }}
      />
    </Box>
  )
}

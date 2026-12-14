import Box from '@mui/material/Box'
import Stack from '@mui/material/Stack'
import type { components } from '../../../api/schema'
import type { RenderRouteMap } from '../../../utils/mapSlot'
import { STAGGER_MS, enter } from '../../../utils/motion'
import { CheckpointTable } from './CheckpointTable'
import { ForecastPanel } from './ForecastPanel'
import { RouteList } from './RouteList'
import { VerdictPanel } from './VerdictPanel'

type RoutePlan = components['schemas']['RoutePlan']
type RouteOption = components['schemas']['RouteOption']

export interface PlanResultsProps {
  plan: RoutePlan
  /** This plan stands in while another load's plan is on the way. */
  replanning: boolean
  selectedRoute: RouteOption
  onSelectRoute: (routeId: string) => void
  driverName: string
  destinationLabel: string
  renderMap: RenderRouteMap
}

/** The four regions of a plan, laid out as drawn; they fade up in turn on mount, so a re-plan never replays it. */
export function PlanResults({
  plan,
  replanning,
  selectedRoute,
  onSelectRoute,
  driverName,
  destinationLabel,
  renderMap,
}: PlanResultsProps) {
  return (
    <Stack sx={{ gap: 3.5 }}>
      <VerdictPanel plan={plan} driverName={driverName} />
      <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 3.5, alignItems: 'flex-start' }}>
        <Box sx={{ flex: '1 1 330px', minWidth: 0, ...enter({ delayMs: STAGGER_MS }) }}>
          <RouteList plan={plan} selectedRouteId={selectedRoute.id} onSelectRoute={onSelectRoute} />
        </Box>
        <Box sx={{ flex: '999 1 640px', minWidth: 0, ...enter({ delayMs: 2 * STAGGER_MS }) }}>
          <ForecastPanel
            plan={plan}
            selectedRouteId={selectedRoute.id}
            onSelectRoute={onSelectRoute}
            destinationLabel={destinationLabel}
            renderMap={renderMap}
            replanning={replanning}
          />
        </Box>
      </Box>
      <Box sx={enter({ delayMs: 3 * STAGGER_MS })}>
        <CheckpointTable route={selectedRoute} intervalMiles={plan.checkpoint_interval_miles} />
      </Box>
    </Stack>
  )
}

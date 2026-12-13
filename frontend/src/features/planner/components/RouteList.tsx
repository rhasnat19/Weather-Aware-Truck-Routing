import { useId } from 'react'
import Box from '@mui/material/Box'
import Stack from '@mui/material/Stack'
import Typography from '@mui/material/Typography'
import type { components } from '../../../api/schema'
import { fewRoutesNote } from '../utils/routeSummary'
import { RouteCard } from './RouteCard'

type RoutePlan = components['schemas']['RoutePlan']

export interface RouteListProps {
  plan: RoutePlan
  selectedRouteId: string
  onSelectRoute: (routeId: string) => void
}

/** The routes as selectable cards in the API's rank order, best first. */
export function RouteList({ plan, selectedRouteId, onSelectRoute }: RouteListProps) {
  const headingId = useId()
  const routes = plan.routes.toSorted((a, b) => a.rank - b.rank)
  const note = fewRoutesNote(routes.length)
  return (
    <Stack component="section" aria-labelledby={headingId} sx={{ gap: 1.75 }}>
      <Stack sx={{ gap: 0.5 }}>
        <Typography id={headingId} variant="h2" sx={{ color: 'text.heading' }}>
          Your routes, best first
        </Typography>
        <Typography variant="note" sx={{ color: 'text.secondary' }}>
          Tap a route to show it on the map
        </Typography>
      </Stack>
      <Stack component="ul" sx={{ listStyle: 'none', m: 0, p: 0, gap: 1.75 }}>
        {routes.map((route) => (
          <Box component="li" key={route.id}>
            <RouteCard
              plan={plan}
              route={route}
              selected={route.id === selectedRouteId}
              onSelect={onSelectRoute}
            />
          </Box>
        ))}
      </Stack>
      {note && (
        <Typography variant="note" sx={{ color: 'text.secondary' }}>
          {note}
        </Typography>
      )}
    </Stack>
  )
}

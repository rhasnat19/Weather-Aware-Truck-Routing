import type { ReactNode } from 'react'
import type { components } from '../api/schema'

type RoutePlan = components['schemas']['RoutePlan']

// Shared by App (which supplies the lazy map) and the planner (which renders it); features never import each other.
export interface RouteMapSlotProps {
  plan: RoutePlan
  selectedRouteId: string
  onSelectRoute: (routeId: string) => void
  /** Hours after departure, 0–48. */
  hour: number
  /** True while the map sits in the side panel; the map resizes when this flips. */
  expanded: boolean
}

export type RenderRouteMap = (props: RouteMapSlotProps) => ReactNode

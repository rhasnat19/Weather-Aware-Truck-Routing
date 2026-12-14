import { useDeferredValue, useEffect, useEffectEvent, useId, useRef, useState } from 'react'
import { flushSync } from 'react-dom'
import Backdrop from '@mui/material/Backdrop'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import Stack from '@mui/material/Stack'
import Typography from '@mui/material/Typography'
import FocusTrap from '@mui/material/Unstable_TrapFocus'
import { alpha, keyframes, type Theme } from '@mui/material/styles'
import type { components } from '../../../api/schema'
import { formatDateTime } from '../../../utils/format'
import type { RenderRouteMap } from '../../../utils/mapSlot'
import { useForecastHour } from '../hooks/useForecastHour'
import { NO_FORECAST_THIS_HOUR, hourInstant, truckSummary } from '../utils/forecastHour'
import { inertOutside } from '../utils/inertOutside'
import { shortPlaceLabel } from '../../../utils/placeLabels'
import { ConditionsCard } from './ConditionsCard'
import { ForecastHourControls } from './ForecastHourControls'
import { ForecastIcon } from './ForecastIcon'
import { MapAttribution } from './MapAttribution'
import { RiskLegend } from './RiskLegend'

type RoutePlan = components['schemas']['RoutePlan']

export interface ForecastPanelProps {
  plan: RoutePlan
  selectedRouteId: string
  onSelectRoute: (routeId: string) => void
  destinationLabel: string // for "Arrived in …"
  renderMap: RenderRouteMap
  /** Another load's plan is on the way: playback stops, since this plan is about to go. */
  replanning?: boolean
}

const PANEL_BREAKPOINT_PX = 760

// The map keeps the design's 600 × 620 shape; in the panel it is capped so the slider stays in view.
const regionSx = { gap: 2, '--map-max': '100%', '& > *': { flexShrink: 0 } }

// Transform only, so the map's size is final from the first frame and needs no extra resize.
const slideFromRight = keyframes`
  from {
    transform: translateX(100%);
  }
`
const slideFromBottom = keyframes`
  from {
    transform: translateY(100%);
  }
`

const slide = (theme: Theme, name: typeof slideFromRight) =>
  `${name} ${theme.transitions.duration.short}ms ${theme.transitions.easing.easeOut}`

const expandedRegionSx = (theme: Theme) => ({
  position: 'fixed',
  top: 0,
  right: 0,
  bottom: 0,
  width: 'max(50vw, 560px)',
  zIndex: theme.zIndex.modal,
  px: 4,
  py: 3,
  overflowY: 'auto',
  bgcolor: 'map.panel',
  borderLeft: 1,
  borderColor: 'surface.border',
  boxShadow: `-24px 0 60px ${theme.vars.palette.map.shadow}`,
  animation: slide(theme, slideFromRight),
  '--map-max': 'min(100%, calc((100vh - 256px) * 0.968))',
  [theme.breakpoints.down(PANEL_BREAKPOINT_PX)]: {
    top: 'auto',
    left: 0,
    width: 'auto',
    height: '66vh',
    px: 2,
    pt: 2.25,
    pb: 3,
    borderLeft: 0,
    borderRadius: '18px 18px 0 0',
    boxShadow: `0 -20px 50px ${theme.vars.palette.map.shadow}`,
    animation: slide(theme, slideFromBottom),
    // A floor keeps the map usable on short phones; the sheet scrolls for the rest.
    '--map-max': 'min(100%, max(260px, calc((66vh - 236px) * 0.968)))',
  },
})

const panelHeaderSx = {
  position: 'sticky',
  top: 0,
  zIndex: 5,
  bgcolor: 'map.panel',
  py: 1,
  my: -1,
  display: 'flex',
  alignItems: 'center',
  justifyContent: 'space-between',
  gap: 1.5,
} as const

const frameSx = {
  position: 'relative',
  flexShrink: 0,
  width: '100%',
  maxWidth: 'var(--map-max)',
  mx: 'auto',
  aspectRatio: '600 / 620',
  bgcolor: 'map.canvas',
  border: 1,
  borderColor: 'map.border',
  borderRadius: 1.4,
  overflow: 'hidden',
} as const

const expandButtonSx = (theme: Theme) => ({
  position: 'absolute',
  top: 12,
  left: 12,
  zIndex: 3,
  minHeight: 40,
  px: 1.75,
  fontSize: '1rem',
  bgcolor: alpha(theme.palette.background.default, 0.88),
  '&:hover': { bgcolor: theme.vars.palette.surface.raised },
})

const pillSx = {
  position: 'absolute',
  // Phones: under "Expand map", clear of the zoom buttons; wider: above the basemap credit.
  top: { xs: 60, sm: 'auto' },
  bottom: { xs: 'auto', sm: 48 },
  left: 12,
  right: { xs: 48, sm: 12 },
  zIndex: 3,
  pointerEvents: 'none',
  textAlign: 'center',
  bgcolor: 'surface.main',
  border: '1px dashed',
  borderColor: 'outline.noForecast',
  borderRadius: '999px',
  px: 1.5,
  py: 0.75,
  typography: 'note',
  fontWeight: 600,
  color: 'text.primary',
} as const

/** "Forecast along your routes": the map, the 0–48 h slider, the conditions card and the legend. */
export function ForecastPanel({
  plan,
  selectedRouteId,
  onSelectRoute,
  destinationLabel,
  renderMap,
  replanning = false,
}: ForecastPanelProps) {
  const headingId = useId()
  const panelTitleId = useId()
  const { hour, playing, setHour, stepHour, togglePlay } = useForecastHour(plan, replanning)
  // The slider and the map follow `hour`; the conditions card may trail it while scrubbing.
  const deferredHour = useDeferredValue(hour)
  const [expanded, setExpanded] = useState(false)
  const expandButtonRef = useRef<HTMLButtonElement>(null)
  const closeButtonRef = useRef<HTMLButtonElement>(null)
  const panelRootRef = useRef<HTMLDivElement>(null)
  const backdropRef = useRef<HTMLDivElement>(null)

  const route = plan.routes.find((option) => option.id === selectedRouteId) ?? plan.routes[0]
  const destination = shortPlaceLabel(destinationLabel)
  const beyondForecast = hour >= plan.heatmap.available_hours
  const deferredAt = route?.hourly[deferredHour]

  const openPanel = () => {
    flushSync(() => setExpanded(true))
    closeButtonRef.current?.focus()
  }
  const closePanel = () => {
    flushSync(() => setExpanded(false))
    expandButtonRef.current?.focus()
  }

  const onEscape = useEffectEvent(() => closePanel())
  useEffect(() => {
    if (!expanded) return
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onEscape()
    }
    document.addEventListener('keydown', onKeyDown)
    return () => document.removeEventListener('keydown', onKeyDown)
  }, [expanded])

  // While the panel is open, the page behind it is out of reach for keyboards, pointers and screen readers.
  useEffect(() => {
    const root = panelRootRef.current
    if (!expanded || !root) return
    return inertOutside(root, [backdropRef.current])
  }, [expanded])

  return (
    <Stack
      component="section"
      aria-labelledby={headingId}
      sx={{
        bgcolor: 'surface.main',
        border: 1,
        borderColor: 'surface.border',
        borderRadius: 1.8,
        p: { xs: 2, sm: 3.25 },
        gap: 2.5,
      }}
    >
      <Box
        sx={{
          display: 'flex',
          flexWrap: 'wrap',
          alignItems: 'baseline',
          justifyContent: 'space-between',
          rowGap: 1,
          columnGap: 2,
        }}
      >
        <Typography id={headingId} variant="h2" sx={{ color: 'text.heading' }}>
          Forecast along your routes
        </Typography>
        <Typography variant="note" sx={{ color: 'text.secondary' }}>
          Each checkpoint uses the forecast for the truck&apos;s arrival time
        </Typography>
      </Box>
      <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 3.25, alignItems: 'flex-start' }}>
        <Stack sx={{ flex: '1 1 420px', minWidth: 0, maxWidth: 560, mx: 'auto', gap: 2 }}>
          {expanded && (
            <Stack
              sx={{
                aspectRatio: '600 / 620',
                border: '1.5px dashed',
                borderColor: 'outline.dashed',
                borderRadius: 1.4,
                alignItems: 'center',
                justifyContent: 'center',
                gap: 1.75,
                p: 3,
                textAlign: 'center',
              }}
            >
              <Typography
                variant="h5"
                component="p"
                sx={{ fontSize: '1.375rem', color: 'text.primary' }}
              >
                The map is open in the side panel
              </Typography>
              <Button variant="outlined" onClick={closePanel}>
                Bring it back here
              </Button>
            </Stack>
          )}
          {/* The same element moves into the panel, so the map inside it is never remounted. */}
          <Box ref={panelRootRef}>
            <FocusTrap open={expanded} disableAutoFocus disableRestoreFocus>
              <Stack
                role={expanded ? 'dialog' : 'region'}
                aria-modal={expanded ? true : undefined}
                aria-label={expanded ? undefined : 'Route map'}
                aria-labelledby={expanded ? panelTitleId : undefined}
                tabIndex={expanded ? -1 : undefined}
                sx={[regionSx, expanded && expandedRegionSx]}
              >
                {expanded && (
                  <Box sx={panelHeaderSx}>
                    <Stack sx={{ gap: 0.25, minWidth: 0 }}>
                      <Typography
                        id={panelTitleId}
                        variant="h2"
                        component="p"
                        sx={{ color: 'text.heading' }}
                      >
                        Route map
                      </Typography>
                      <Typography variant="note" sx={{ color: 'text.secondary' }}>
                        {`Route ${route?.id ?? selectedRouteId} highlighted · forecast for ${formatDateTime(hourInstant(plan.departure_time, hour))}`}
                      </Typography>
                    </Stack>
                    <Button
                      ref={closeButtonRef}
                      variant="outlined"
                      color="inherit"
                      startIcon={<ForecastIcon kind="close" />}
                      onClick={closePanel}
                      sx={{ flex: 'none' }}
                    >
                      Close
                    </Button>
                  </Box>
                )}
                <Box sx={frameSx}>
                  {renderMap({ plan, selectedRouteId, onSelectRoute, hour, expanded })}
                  {!expanded && (
                    <Button
                      ref={expandButtonRef}
                      variant="outlined"
                      color="inherit"
                      startIcon={<ForecastIcon kind="expand" />}
                      onClick={openPanel}
                      aria-label="Expand map to a side panel"
                      sx={expandButtonSx}
                    >
                      Expand map
                    </Button>
                  )}
                  {beyondForecast && <Box sx={pillSx}>{NO_FORECAST_THIS_HOUR}</Box>}
                </Box>
                <MapAttribution attributions={plan.attributions} />
                <ForecastHourControls
                  departureTime={plan.departure_time}
                  hour={hour}
                  playing={playing}
                  onHourChange={setHour}
                  onTogglePlay={togglePlay}
                />
                {expanded && deferredAt && (
                  <Typography
                    aria-live={playing ? 'off' : 'polite'}
                    variant="body2"
                    sx={{
                      width: '100%',
                      maxWidth: 'var(--map-max)',
                      mx: 'auto',
                      color: 'text.primary',
                      bgcolor: 'surface.inner',
                      border: 1,
                      borderColor: 'surface.border',
                      borderRadius: 1,
                      px: 1.75,
                      py: 1.25,
                    }}
                  >
                    {truckSummary(deferredAt, destination)}
                  </Typography>
                )}
                {expanded && <RiskLegend loadWeightLb={plan.load_weight_lb} variant="inline" />}
              </Stack>
            </FocusTrap>
          </Box>
        </Stack>
        <Stack component="aside" sx={{ flex: '1 1 280px', minWidth: 0, gap: 2.5 }}>
          {route && (
            <ConditionsCard
              departureTime={plan.departure_time}
              route={route}
              hour={deferredHour}
              destinationLabel={destination}
              announce={!playing && !expanded}
              onStep={stepHour}
              onPickHour={setHour}
            />
          )}
          <RiskLegend loadWeightLb={plan.load_weight_lb} />
        </Stack>
      </Box>
      {expanded && (
        <Backdrop
          ref={backdropRef}
          open
          onClick={closePanel}
          sx={(theme) => ({
            zIndex: theme.zIndex.modal - 1,
            bgcolor: theme.vars.palette.map.scrim,
          })}
        />
      )}
    </Stack>
  )
}

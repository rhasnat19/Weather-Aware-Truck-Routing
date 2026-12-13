import { useId, useState } from 'react'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import Stack from '@mui/material/Stack'
import ToggleButton, { toggleButtonClasses } from '@mui/material/ToggleButton'
import ToggleButtonGroup, { toggleButtonGroupClasses } from '@mui/material/ToggleButtonGroup'
import Typography from '@mui/material/Typography'
import { formatDateTime, formatLoad, formatTimeZoneName } from '../../../utils/format'
import type { Trip } from '../../../utils/trip'
import { visuallyHidden } from '../../../utils/visuallyHidden'
import { shortPlaceLabel } from '../../../utils/placeLabels'
import { dotted } from '../utils/textParts'
import { TextParts } from './TextParts'

// The design's chips: one load in each band of the 30,000 and 40,000 lb wind-and-load rules.
const PRESET_LOADS_LB = [25_000, 38_000, 42_000] as const

export interface TripBarProps {
  trip: Trip
  onLoadChange: (pounds: number) => void
  onEditTrip: () => void
}

const loadChips = {
  gap: 1,
  flexWrap: 'wrap',
  [`& .${toggleButtonGroupClasses.grouped}`]: {
    minHeight: 44,
    px: 2,
    borderRadius: '999px',
    border: '1.5px solid',
    borderColor: 'tripBar.chipBorder',
    bgcolor: 'transparent',
    color: 'text.heading',
    '&:hover': { bgcolor: 'tripBar.border' },
  },
  [`& .${toggleButtonGroupClasses.grouped}.${toggleButtonClasses.selected}`]: {
    bgcolor: 'primary.main',
    borderColor: 'primary.main',
    color: 'primary.contrastText',
    '&:hover': { bgcolor: 'primary.main' },
  },
} as const

/** Origin → destination, departure and interval, load chips that re-plan, and "Edit trip". */
export function TripBar({ trip, onLoadChange, onEditTrip }: TripBarProps) {
  const loadLabelId = useId()
  // The load typed in the form stays a chip after the driver taps a preset.
  const [enteredLoad] = useState(trip.loadWeightLb)
  const loads = [...new Set<number>([...PRESET_LOADS_LB, enteredLoad, trip.loadWeightLb])].toSorted(
    (a, b) => a - b,
  )

  return (
    <Box sx={{ bgcolor: 'tripBar.bg', borderBottom: 1, borderColor: 'tripBar.border' }}>
      <Box
        sx={{
          maxWidth: 1360,
          mx: 'auto',
          px: { xs: 2, sm: 4 },
          py: 2.25,
          display: 'flex',
          flexWrap: 'wrap',
          alignItems: 'center',
          rowGap: 1.75,
          columnGap: 3.5,
        }}
      >
        <Stack sx={{ flex: '1 1 320px', minWidth: 0, gap: 0.5 }}>
          <Typography variant="title" sx={{ color: 'text.heading', overflowWrap: 'anywhere' }}>
            {shortPlaceLabel(trip.origin.label)}{' '}
            <Box component="span" aria-hidden="true">
              →
            </Box>
            <Box component="span" sx={visuallyHidden}>
              to
            </Box>{' '}
            {shortPlaceLabel(trip.destination.label)}
          </Typography>
          <Typography variant="body2" sx={{ color: 'tripBar.text' }}>
            <TextParts
              parts={dotted([
                `Departs ${formatDateTime(trip.departureTime)}`,
                `times in your time zone (${formatTimeZoneName(trip.departureTime)})`,
                `weather checked every ${trip.intervalMiles} mi`,
              ])}
            />
          </Typography>
        </Stack>
        <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, flexWrap: 'wrap' }}>
          <Typography
            id={loadLabelId}
            variant="h5"
            component="span"
            sx={{ fontSize: '1.0625rem', color: 'tripBar.text' }}
          >
            Load (lb)
          </Typography>
          <ToggleButtonGroup
            exclusive
            value={trip.loadWeightLb}
            onChange={(_event, pounds: unknown) => {
              if (typeof pounds === 'number') onLoadChange(pounds)
            }}
            aria-labelledby={loadLabelId}
            sx={loadChips}
          >
            {loads.map((pounds) => (
              <ToggleButton key={pounds} value={pounds}>
                {formatLoad(pounds)}
              </ToggleButton>
            ))}
          </ToggleButtonGroup>
        </Box>
        <Button variant="outlined" size="large" onClick={onEditTrip}>
          Edit trip
        </Button>
      </Box>
    </Box>
  )
}

import { useId } from 'react'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import Slider, { sliderClasses } from '@mui/material/Slider'
import Stack from '@mui/material/Stack'
import Typography from '@mui/material/Typography'
import { formatDateTime } from '../../../utils/format'
import { LAST_FORECAST_HOUR } from '../../../utils/forecastHours'
import { HOUR_TICKS, hourInstant, hourValueText, tickLabel } from '../utils/forecastHour'
import { ForecastIcon } from './ForecastIcon'
import { TextParts } from './TextParts'

export interface ForecastHourControlsProps {
  departureTime: string
  hour: number
  playing: boolean
  onHourChange: (hour: number) => void
  onTogglePlay: () => void
}

const MARKS = HOUR_TICKS.map((value) => ({ value, label: tickLabel(value) }))

const sliderSx = {
  flex: 1,
  minWidth: 0,
  // The end labels sit inside the track's ends, as drawn, instead of hanging past them.
  [`& .${sliderClasses.markLabel}[data-index="0"]`]: { transform: 'none' },
  [`& .${sliderClasses.markLabel}[data-index="${MARKS.length - 1}"]`]: {
    transform: 'translateX(-100%)',
  },
  // Five labels need about 380 px of track; narrower, keep Departure, +24 h and +48 h.
  '@container forecast-hour (max-width: 440px)': {
    [`& .${sliderClasses.markLabel}:is([data-index="1"], [data-index="3"])`]: { display: 'none' },
  },
} as const

/** "Forecast hour: …", play / pause, and the 0–48 h slider. The map follows it immediately. */
export function ForecastHourControls({
  departureTime,
  hour,
  playing,
  onHourChange,
  onTogglePlay,
}: ForecastHourControlsProps) {
  const inputId = useId()
  // At the last hour, Play starts again from departure, so its name says so.
  const playLabel = playing
    ? 'Pause the forecast animation'
    : hour >= LAST_FORECAST_HOUR
      ? 'Replay the forecast from departure'
      : 'Play the forecast from this hour to +48 hours'
  return (
    <Stack
      sx={{
        gap: 0.75,
        width: '100%',
        maxWidth: 'var(--map-max, 100%)',
        mx: 'auto',
        container: 'forecast-hour / inline-size',
      }}
    >
      <Typography component="label" htmlFor={inputId} variant="h4" sx={{ color: 'text.heading' }}>
        {/* The time and "(+30 h)" each stay whole; the line breaks only between them. */}
        <TextParts
          parts={[
            'Forecast hour: ',
            { keep: formatDateTime(hourInstant(departureTime, hour)) },
            ' ',
            { keep: `(+${hour} h)` },
          ]}
        />
      </Typography>
      <Box sx={{ display: 'flex', alignItems: 'flex-start', gap: 1.5 }}>
        <Button
          variant="contained"
          onClick={onTogglePlay}
          aria-label={playLabel}
          sx={{ flex: 'none', minWidth: 44, width: 44, height: 44, p: 0, borderRadius: '50%' }}
        >
          <ForecastIcon kind={playing ? 'pause' : 'play'} />
        </Button>
        <Slider
          value={hour}
          min={0}
          max={LAST_FORECAST_HOUR}
          step={1}
          marks={MARKS}
          onChange={(_event, value) => onHourChange(value)}
          aria-label="Forecast hour"
          // No value bubble: the line above already shows the time and the bubble would cover it.
          getAriaValueText={(value) => hourValueText(departureTime, value)}
          slotProps={{ input: { id: inputId } }}
          sx={sliderSx}
        />
      </Box>
    </Stack>
  )
}

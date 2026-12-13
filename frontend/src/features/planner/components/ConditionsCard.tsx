import { useId } from 'react'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import { outlinedInputClasses } from '@mui/material/OutlinedInput'
import Stack from '@mui/material/Stack'
import TextField from '@mui/material/TextField'
import Typography from '@mui/material/Typography'
import type { components } from '../../../api/schema'
import {
  formatDay,
  formatMile,
  formatRainInHr,
  formatSnowInHr,
  formatTime,
  formatWeekdayTime,
  formatWindMph,
} from '../../../utils/format'
import { LAST_FORECAST_HOUR } from '../../../utils/forecastHours'
import { toLocalInputValue } from '../../../utils/localInputValue'
import { riskDisplay, type RiskLevel } from '../../../utils/riskDisplay'
import { visuallyHidden } from '../../../utils/visuallyHidden'
import {
  hourFromDateTimeLocal,
  hourInstant,
  hoursAfterDeparture,
  truckHeadline,
  truckWhere,
} from '../utils/forecastHour'
import { ForecastIcon } from './ForecastIcon'

type RouteOption = components['schemas']['RouteOption']
type Weather = components['schemas']['Weather']

export interface ConditionsCardProps {
  departureTime: string
  route: RouteOption
  /** The deferred hour: this card may lag the slider by a frame. */
  hour: number
  destinationLabel: string
  /** Off while playing, so a screen reader is not flooded every 450 ms. */
  announce: boolean
  onStep: (delta: number) => void
  onPickHour: (hour: number) => void
}

const stepButtonSx = {
  flex: 'none',
  minWidth: 44,
  width: 44,
  height: 44,
  p: 0,
  bgcolor: 'surface.main',
  '&[aria-disabled="true"]': { opacity: 0.4, cursor: 'default' },
} as const

interface ConditionRowProps {
  label: string
  level: RiskLevel
  value: string
  detail?: string
}

function ConditionRow({ label, level, value, detail }: ConditionRowProps) {
  const display = riskDisplay(level)
  return (
    <Box
      sx={{
        display: 'flex',
        alignItems: 'baseline',
        justifyContent: 'space-between',
        gap: 1.25,
        borderBottom: 1,
        borderColor: 'surface.border',
        pb: 0.875,
      }}
    >
      <Box
        component="dt"
        sx={{
          display: 'flex',
          alignItems: 'center',
          gap: 1,
          typography: 'note',
          color: 'text.secondary',
        }}
      >
        <Box
          aria-hidden="true"
          sx={{ width: 10, height: 10, borderRadius: '50%', flex: 'none', bgcolor: display.fill }}
        />
        {label}
        <Box component="span" sx={visuallyHidden}>
          {`, ${display.label} band`}
        </Box>
      </Box>
      <Box component="dd" sx={{ m: 0, textAlign: 'right' }}>
        <Typography component="span" variant="h3" sx={{ color: 'text.heading' }}>
          {value}
        </Typography>
        {detail && (
          <Typography component="span" variant="caption" sx={{ color: 'text.secondary' }}>
            {` ${detail}`}
          </Typography>
        )}
      </Box>
    </Box>
  )
}

function WeatherRows({ weather }: { weather: Weather }) {
  return (
    <Stack component="dl" sx={{ m: 0, gap: 1 }}>
      <ConditionRow
        label="Wind"
        level={weather.wind_level}
        value={`${formatWindMph(weather.wind_mph)} mph`}
        detail={weather.gust_mph === null ? undefined : `gusts ${formatWindMph(weather.gust_mph)}`}
      />
      <ConditionRow
        label="Rain"
        level={weather.rain_level}
        value={`${formatRainInHr(weather.rain_in_hr)} in/hr`}
      />
      <ConditionRow
        label="Snow"
        level={weather.snow_level}
        value={`${formatSnowInHr(weather.snow_in_hr)} in/hr`}
      />
    </Stack>
  )
}

/** The truck's conditions at one hour: step through hours, jump to a time, read what the API says. */
export function ConditionsCard({
  departureTime,
  route,
  hour,
  destinationLabel,
  announce,
  onStep,
  onPickHour,
}: ConditionsCardProps) {
  const titleId = useId()
  const instant = hourInstant(departureTime, hour)
  const at = route.hourly[hour]
  const level = at ? riskDisplay(at.risk_level) : null
  const nearest = at ? route.checkpoints[at.checkpoint_index] : undefined
  const atStart = hour <= 0
  const atEnd = hour >= LAST_FORECAST_HOUR

  return (
    <Stack
      component="section"
      aria-labelledby={titleId}
      sx={{
        bgcolor: 'surface.inner',
        border: 1,
        borderColor: 'surface.border',
        borderRadius: 1.4,
        px: 2.5,
        py: 2.25,
        gap: 1.75,
      }}
    >
      <Typography id={titleId} variant="h3" sx={{ color: 'text.heading' }}>
        Conditions at a time
      </Typography>
      <Box sx={{ display: 'flex', alignItems: 'center', gap: 1.25 }}>
        <Button
          variant="outlined"
          color="inherit"
          aria-label="One hour earlier"
          aria-disabled={atStart}
          onClick={() => {
            if (!atStart) onStep(-1)
          }}
          sx={stepButtonSx}
        >
          <ForecastIcon kind="previous" />
        </Button>
        <Stack
          aria-live={announce ? 'polite' : 'off'}
          sx={{ flex: 1, minWidth: 0, textAlign: 'center' }}
        >
          <Typography variant="caption" sx={{ color: 'text.secondary' }}>
            {formatDay(instant)}
          </Typography>
          <Typography
            variant="title"
            sx={{ fontWeight: 600, lineHeight: 1.1, color: 'text.heading' }}
          >
            {formatTime(instant)}
          </Typography>
          <Typography variant="caption" sx={{ fontWeight: 600, color: 'primary.main' }}>
            {hoursAfterDeparture(hour)}
          </Typography>
        </Stack>
        <Button
          variant="outlined"
          color="inherit"
          aria-label="One hour later"
          aria-disabled={atEnd}
          onClick={() => {
            if (!atEnd) onStep(1)
          }}
          sx={stepButtonSx}
        >
          <ForecastIcon kind="next" />
        </Button>
      </Box>
      <TextField
        type="datetime-local"
        label="Or jump to a time"
        value={toLocalInputValue(instant)}
        onChange={(event) => {
          const picked = hourFromDateTimeLocal(event.target.value, departureTime)
          if (picked !== null) onPickHour(picked)
        }}
        slotProps={{
          htmlInput: {
            step: 3600,
            min: toLocalInputValue(hourInstant(departureTime, 0)),
            max: toLocalInputValue(hourInstant(departureTime, LAST_FORECAST_HOUR)),
          },
        }}
        sx={{ [`& .${outlinedInputClasses.root}`]: { height: 44, fontSize: '1rem' } }}
      />
      {at && level && (
        <Stack sx={{ borderTop: 1, borderColor: 'surface.innerRule', pt: 1.75, gap: 1.25 }}>
          <Typography variant="caption" sx={{ fontWeight: 600, color: 'text.secondary' }}>
            {truckHeadline(at, route.id)}
          </Typography>
          <Typography
            variant="cardTitle"
            sx={{ fontSize: '1.5rem', color: 'text.heading', overflowWrap: 'anywhere' }}
          >
            {truckWhere(at, destinationLabel)}
          </Typography>
          {at.weather ? (
            <>
              <Box
                sx={{
                  display: 'flex',
                  flexWrap: 'wrap',
                  alignItems: 'center',
                  rowGap: 1,
                  columnGap: 1.25,
                }}
              >
                <Typography
                  component="span"
                  variant="h3"
                  sx={{
                    fontSize: '1.25rem',
                    fontWeight: 600,
                    borderRadius: '999px',
                    px: 1.75,
                    py: 0.375,
                    bgcolor: level.fill,
                    color: level.onFill,
                  }}
                >
                  {level.label}
                </Typography>
                <Typography variant="note" sx={{ lineHeight: 1.4, color: 'text.label' }}>
                  {at.reason}
                </Typography>
              </Box>
              <WeatherRows weather={at.weather} />
            </>
          ) : (
            <Typography
              variant="note"
              sx={{
                fontWeight: 600,
                color: 'text.primary',
                border: '1px dashed',
                borderColor: 'outline.noForecast',
                borderRadius: 1,
                px: 1.5,
                py: 1,
              }}
            >
              {/* The API says why: past the horizon, or the forecast could not be fetched. */}
              {at.reason}
            </Typography>
          )}
          {nearest && (
            <Typography variant="caption" sx={{ color: 'text.secondary' }}>
              {`Nearest checkpoint: mile ${formatMile(nearest.mile)}, arrives ${formatWeekdayTime(nearest.eta)}, ${riskDisplay(nearest.risk_level).label}`}
            </Typography>
          )}
        </Stack>
      )}
    </Stack>
  )
}

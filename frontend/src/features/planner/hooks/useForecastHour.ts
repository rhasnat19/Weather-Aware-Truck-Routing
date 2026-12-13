import { useEffect, useState } from 'react'
import type { components } from '../../../api/schema'
import { LAST_FORECAST_HOUR } from '../../../utils/forecastHours'
import { PLAY_STEP_MS, clampHour } from '../utils/forecastHour'

type RoutePlan = components['schemas']['RoutePlan']

interface HourState {
  plan: RoutePlan
  hour: number
  playing: boolean
}

export interface ForecastHour {
  hour: number
  playing: boolean
  /** The driver picked an hour: it stops playback. */
  setHour: (hour: number) => void
  /** Steps from the current hour; stable across hours, so it does not re-render deferred views. */
  stepHour: (delta: number) => void
  togglePlay: () => void
}

/** The forecast hour and play flag; a new plan starts at departure, paused, without a remount. */
export function useForecastHour(plan: RoutePlan, replanning = false): ForecastHour {
  const [state, setState] = useState<HourState>({ plan, hour: 0, playing: false })
  // Reset the stored state too, so a plan that comes back from the cache does not bring its old hour.
  if (state.plan !== plan) setState({ plan, hour: 0, playing: false })
  // A re-plan stops playback for good, so it does not resume if the same plan comes back.
  else if (replanning && state.playing) setState({ ...state, playing: false })
  const current = state.plan === plan
  const hour = current ? state.hour : 0
  const playing = current && state.playing && !replanning

  useEffect(() => {
    if (!playing) return
    const timer = setInterval(() => {
      setState((previous) => {
        const next = Math.min(LAST_FORECAST_HOUR, previous.hour + 1)
        return { ...previous, hour: next, playing: next < LAST_FORECAST_HOUR }
      })
    }, PLAY_STEP_MS)
    return () => clearInterval(timer)
  }, [playing])

  return {
    hour,
    playing,
    setHour: (next) => setState({ plan, hour: clampHour(next), playing: false }),
    stepHour: (delta) =>
      setState((previous) => ({
        plan,
        hour: clampHour((previous.plan === plan ? previous.hour : 0) + delta),
        playing: false,
      })),
    togglePlay: () =>
      setState(
        playing
          ? { plan, hour, playing: false }
          : { plan, hour: hour >= LAST_FORECAST_HOUR ? 0 : hour, playing: true },
      ),
  }
}

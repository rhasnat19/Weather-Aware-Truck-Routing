import { toLocalInputValue } from '../../../utils/localInputValue'

const pad = (value: number) => String(value).padStart(2, '0')

/** The next 15-minute mark strictly after `now`, in local time. */
export function nextQuarterHour(now: Date): Date {
  const next = new Date(now)
  next.setSeconds(0, 0)
  next.setMinutes(Math.floor(now.getMinutes() / 15) * 15 + 15)
  return next
}

/** ISO 8601 with the browser's UTC offset for that date (so DST is right): `2026-12-14T06:00:00-06:00`. */
export function toOffsetIso(date: Date): string {
  const offset = -date.getTimezoneOffset()
  const sign = offset >= 0 ? '+' : '-'
  const abs = Math.abs(offset)
  return (
    `${toLocalInputValue(date)}:${pad(date.getSeconds())}` +
    `${sign}${pad(Math.floor(abs / 60))}:${pad(abs % 60)}`
  )
}

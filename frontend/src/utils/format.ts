const LOCALE = 'en-US'

const oneDecimal = new Intl.NumberFormat(LOCALE, { maximumFractionDigits: 1 })
const whole = new Intl.NumberFormat(LOCALE, { maximumFractionDigits: 0 })

// Avoid "-0" when a tiny negative rounds to zero.
function clean(value: number): number {
  return Object.is(value, -0) ? 0 : value
}

/** `1,234.5 mi`, or `968 mi` with `{ whole: true }`. */
export function formatMiles(miles: number, { whole: wholeMiles = false } = {}): string {
  const formatter = wholeMiles ? whole : oneDecimal
  return `${formatter.format(clean(wholeMiles ? Math.round(miles) : miles))} mi`
}

/** A mile marker, whole, no unit: `61`, `1,250`. */
export function formatMile(mile: number): string {
  return whole.format(clean(Math.round(mile)))
}

/** `42,000` (pounds, no unit). */
export function formatLoad(pounds: number): string {
  return whole.format(clean(Math.round(pounds)))
}

/** `35 min` under an hour, else `9 h 05 m`. */
export function formatDuration(seconds: number): string {
  const minutes = Math.round(Math.max(0, seconds) / 60)
  if (minutes < 60) return `${minutes} min`
  return `${Math.floor(minutes / 60)} h ${String(minutes % 60).padStart(2, '0')} m`
}

/** Whole mph, no unit: `28`. */
export function formatWindMph(mph: number): string {
  return String(clean(Math.round(mph)))
}

/** Two decimals, no unit: `0.12`. */
export function formatRainInHr(inchesPerHour: number): string {
  return clean(inchesPerHour).toFixed(2)
}

/** One decimal, no unit: `1.2`. */
export function formatSnowInHr(inchesPerHour: number): string {
  return clean(inchesPerHour).toFixed(1)
}

/** The 0–4 average risk with two decimals: `0.51`. */
export function formatAverageRisk(value: number): string {
  return clean(value).toFixed(2)
}

type DateStyle = 'dateTime' | 'weekdayTime' | 'time' | 'date' | 'weekday'

const DATE_OPTIONS: Record<DateStyle, Intl.DateTimeFormatOptions> = {
  dateTime: {
    weekday: 'short',
    month: 'short',
    day: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  },
  weekdayTime: { weekday: 'short', hour: 'numeric', minute: '2-digit' },
  time: { hour: 'numeric', minute: '2-digit' },
  date: { weekday: 'short', month: 'short', day: 'numeric' },
  weekday: { weekday: 'short' },
}

const formatters = new Map<string, Intl.DateTimeFormat>()

function formatDate(value: string | number | Date, style: DateStyle, timeZone?: string): string {
  const key = `${style}|${timeZone ?? ''}`
  let formatter = formatters.get(key)
  if (!formatter) {
    formatter = new Intl.DateTimeFormat(LOCALE, { ...DATE_OPTIONS[style], timeZone })
    formatters.set(key, formatter)
  }
  // Some engines put a narrow no-break space before AM/PM that display fonts may lack.
  return formatter.format(new Date(value)).replace(/[\u202f\u00a0]/g, ' ')
}

// Date-times show in the browser's time zone unless `timeZone` is given (tests pin one).

/** `Mon, Dec 14, 6:00 AM` */
export function formatDateTime(value: string | number | Date, timeZone?: string): string {
  return formatDate(value, 'dateTime', timeZone)
}

/** `Mon 6:00 AM` */
export function formatWeekdayTime(value: string | number | Date, timeZone?: string): string {
  return formatDate(value, 'weekdayTime', timeZone)
}

/** `6:00 AM` */
export function formatTime(value: string | number | Date, timeZone?: string): string {
  return formatDate(value, 'time', timeZone)
}

/** `Mon, Dec 14` */
export function formatDay(value: string | number | Date, timeZone?: string): string {
  return formatDate(value, 'date', timeZone)
}

/** `Mon` */
export function formatWeekday(value: string | number | Date, timeZone?: string): string {
  return formatDate(value, 'weekday', timeZone)
}

/** The zone's short name at that moment, as times on screen use it: `CST`, `CDT`, `GMT+5:30`. */
export function formatTimeZoneName(value: string | number | Date, timeZone?: string): string {
  const parts = new Intl.DateTimeFormat(LOCALE, { timeZoneName: 'short', timeZone }).formatToParts(
    new Date(value),
  )
  return parts.find((part) => part.type === 'timeZoneName')?.value ?? ''
}

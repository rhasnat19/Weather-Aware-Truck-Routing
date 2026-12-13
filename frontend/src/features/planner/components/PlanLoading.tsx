import { useEffect, useState } from 'react'
import Box from '@mui/material/Box'
import Skeleton from '@mui/material/Skeleton'
import Stack from '@mui/material/Stack'
import Typography from '@mui/material/Typography'

// Three truck routes for a long trip take the router about 8–15 s.
export const LONG_TRIP_NOTICE_AFTER_MS = 6_000
// The API's plan budget is 20 s, so a longer wait means the host itself is waking up.
export const WAKE_NOTICE_AFTER_MS = 25_000

export const LONG_TRIP_NOTICE =
  'Long trips take longer. Working out three truck routes can take around 15 seconds.'
export const WAKE_NOTICE = 'The server may be waking up. The first plan can take up to a minute.'

export interface PlanLoadingProps {
  /** The device is offline, so the request waits for the connection. */
  offline?: boolean
}

/** What a slow request is waiting for: a long trip's routing first, then a sleeping host. */
function SlowNotice() {
  const [notice, setNotice] = useState<string | null>(null)
  useEffect(() => {
    const longTrip = setTimeout(() => setNotice(LONG_TRIP_NOTICE), LONG_TRIP_NOTICE_AFTER_MS)
    const waking = setTimeout(() => setNotice(WAKE_NOTICE), WAKE_NOTICE_AFTER_MS)
    return () => {
      clearTimeout(longTrip)
      clearTimeout(waking)
    }
  }, [])
  if (notice === null) return null
  return (
    <Typography variant="body2" sx={{ color: 'text.secondary', mt: 0.5 }}>
      {notice}
    </Typography>
  )
}

/** Skeletons shaped like the plan, and a note when the answer is slow. */
export function PlanLoading({ offline = false }: PlanLoadingProps) {
  return (
    <Stack aria-busy="true" sx={{ gap: 3.5 }}>
      <Box role="status">
        <Typography sx={{ color: 'text.primary' }}>
          {offline
            ? 'You’re offline. Your plan will load as soon as you’re back online.'
            : 'Checking each route against the forecast for the hour you reach it…'}
        </Typography>
        {/* Mounted only while online, so its waits start again when the request does. */}
        {!offline && <SlowNotice />}
      </Box>
      <Skeleton variant="rounded" height={236} sx={{ borderRadius: 1.8 }} />
      <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 3.5, alignItems: 'flex-start' }}>
        <Stack sx={{ flex: '1 1 330px', minWidth: 0, gap: 1.75 }}>
          <Skeleton variant="text" width="70%" sx={{ fontSize: '1.625rem' }} />
          {[0, 1, 2].map((slot) => (
            <Skeleton key={slot} variant="rounded" height={268} sx={{ borderRadius: 1.6 }} />
          ))}
        </Stack>
        <Skeleton
          variant="rounded"
          sx={{ flex: '999 1 640px', minWidth: 0, height: 720, borderRadius: 1.8 }}
        />
      </Box>
      <Skeleton variant="rounded" height={360} sx={{ borderRadius: 1.8 }} />
    </Stack>
  )
}

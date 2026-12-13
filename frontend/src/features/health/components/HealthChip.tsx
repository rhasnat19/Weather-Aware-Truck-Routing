import Box from '@mui/material/Box'
import { useQuery } from '@tanstack/react-query'
import { healthOptions } from '../api/health'

type Status = 'pending' | 'online' | 'offline'

const DOT: Record<Status, string> = {
  pending: 'text.muted',
  online: 'primary.main',
  offline: 'error.main',
}

/** The API status pill in the planner header; the text carries the state, the dot only echoes it. */
export function HealthChip() {
  const { isPending, isError, data } = useQuery(healthOptions)
  const status: Status = isPending ? 'pending' : isError ? 'offline' : 'online'
  const label = isPending
    ? 'Connecting to API…'
    : isError
      ? 'API unreachable'
      : `API online · ${data.version}`

  return (
    <Box
      role="status"
      sx={{
        display: 'inline-flex',
        alignItems: 'center',
        gap: 1,
        px: 1.5,
        py: 0.625,
        border: 1,
        borderStyle: 'dashed',
        borderColor: 'outline.dashed',
        borderRadius: '999px',
        typography: 'caption',
        fontWeight: 500,
        color: 'text.secondary',
        whiteSpace: 'nowrap',
      }}
    >
      <Box
        aria-hidden="true"
        sx={{ width: 8, height: 8, borderRadius: '50%', bgcolor: DOT[status], flex: 'none' }}
      />
      {label}
    </Box>
  )
}

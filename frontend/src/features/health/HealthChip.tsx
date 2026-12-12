import { Chip } from '@mui/material'
import { useHealth } from './useHealth'

export function HealthChip() {
  const { isPending, isError, data } = useHealth()

  if (isPending) return <Chip size="small" label="Connecting to API…" />
  if (isError) return <Chip size="small" color="error" label="API unreachable" />
  return <Chip size="small" color="success" label={`API online · ${data.version}`} />
}

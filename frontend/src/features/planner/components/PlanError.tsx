import Alert from '@mui/material/Alert'
import AlertTitle from '@mui/material/AlertTitle'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import Stack from '@mui/material/Stack'
import Typography from '@mui/material/Typography'
import { describeError } from '../../../api/errors'
import type { CheckpointInterval } from '../../../utils/trip'

export interface PlanErrorProps {
  error: unknown
  /** The next wider checkpoint interval, offered when the trip is too long; null at 50 mi. */
  widerInterval: CheckpointInterval | null
  onRetry: () => void
  onEditTrip: () => void
  onUseInterval: (miles: CheckpointInterval) => void
}

/** A failed plan, in the driver's words, with the action that fits the error. */
export function PlanError({
  error,
  widerInterval,
  onRetry,
  onEditTrip,
  onUseInterval,
}: PlanErrorProps) {
  const message = describeError(error)
  const editTrip = (
    <Button variant="outlined" onClick={onEditTrip}>
      Edit trip
    </Button>
  )
  const tryAgain = (
    <Button variant="contained" onClick={onRetry}>
      Try again
    </Button>
  )

  let actions = tryAgain
  if (message.kind === 'validation' || message.kind === 'no_route') actions = editTrip
  if (message.kind === 'routing_timeout') {
    // The same trip times out again, so changing it leads; trying again stays possible.
    actions = (
      <>
        <Button variant="contained" onClick={onEditTrip}>
          Edit trip
        </Button>
        <Button variant="outlined" onClick={onRetry}>
          Try again
        </Button>
      </>
    )
  }
  if (message.kind === 'trip_too_long') {
    actions = (
      <>
        {widerInterval !== null && (
          <Button variant="contained" onClick={() => onUseInterval(widerInterval)}>
            {`Check every ${widerInterval} mi`}
          </Button>
        )}
        {editTrip}
      </>
    )
  }

  return (
    <Alert severity="error" role="alert" sx={{ maxWidth: 760 }}>
      <AlertTitle>{message.title}</AlertTitle>
      <Typography variant="body2">{message.detail}</Typography>
      {message.fieldMessages.length > 0 && (
        <Box component="ul" sx={{ m: 0, mt: 1, pl: 2.5 }}>
          {message.fieldMessages.map(({ label, message: text }) => (
            <Typography component="li" variant="body2" key={`${label ?? ''}|${text}`}>
              {label ? `${label}: ${text}` : text}
            </Typography>
          ))}
        </Box>
      )}
      <Stack direction="row" sx={{ flexWrap: 'wrap', gap: 1.5, mt: 2 }}>
        {actions}
      </Stack>
    </Alert>
  )
}

import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import Typography from '@mui/material/Typography'

export interface MapUnavailableProps {
  onRetry: () => void
}

/** Shown in the map frame when the map cannot start (no WebGL 2, or its code failed to load). */
export function MapUnavailable({ onRetry }: MapUnavailableProps) {
  return (
    <Box
      role="alert"
      sx={{
        position: 'absolute',
        inset: 0,
        display: 'grid',
        placeContent: 'center',
        justifyItems: 'center',
        gap: 1.5,
        p: 3,
        textAlign: 'center',
      }}
    >
      <Typography variant="h5" component="p" sx={{ color: 'text.heading' }}>
        The map can&apos;t be shown here
      </Typography>
      <Typography variant="body2" sx={{ color: 'text.secondary', maxWidth: 380 }}>
        It needs WebGL 2, which this browser or device may have turned off. The route list, the
        forecast hour and the checkpoint table still work.
      </Typography>
      <Button variant="outlined" onClick={onRetry}>
        Try again
      </Button>
    </Box>
  )
}

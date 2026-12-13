import Box from '@mui/material/Box'
import Skeleton from '@mui/material/Skeleton'
import Typography from '@mui/material/Typography'

/** Fills the map frame while the map module downloads. Imports nothing from MapLibre. */
export function MapLoading() {
  return (
    <Box
      role="status"
      aria-busy="true"
      sx={{ position: 'absolute', inset: 0, display: 'grid', placeItems: 'center' }}
    >
      <Skeleton
        variant="rectangular"
        aria-hidden="true"
        sx={{ position: 'absolute', inset: 0, height: '100%', bgcolor: 'map.canvas' }}
      />
      <Typography variant="body2" sx={{ position: 'relative', color: 'text.secondary' }}>
        Loading the map…
      </Typography>
    </Box>
  )
}

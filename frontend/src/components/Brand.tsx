import Box from '@mui/material/Box'
import Typography from '@mui/material/Typography'
import type { Theme } from '@mui/material/styles'

export interface BrandProps {
  /** 42 px mark on the setup screen, 38 px in the planner header. */
  size?: 'large' | 'medium'
}

export function Brand({ size = 'medium' }: BrandProps) {
  const mark = size === 'large' ? 42 : 38
  return (
    <Box sx={{ display: 'flex', alignItems: 'center', gap: 1.5, minWidth: 0 }}>
      <Box
        component="svg"
        viewBox="0 0 40 40"
        aria-hidden="true"
        sx={{
          width: mark,
          height: mark,
          flex: 'none',
          color: 'primary.main',
          '& path': { stroke: (theme: Theme) => theme.palette.primary.contrastText },
        }}
      >
        <rect width="40" height="40" rx="10" fill="currentColor" />
        <path d="M13 31 L18 10 M27 31 L22 10" strokeWidth="3.2" strokeLinecap="round" />
        <path
          d="M20 27 L20 24 M20 19 L20 16"
          strokeWidth="2.6"
          strokeLinecap="round"
          opacity="0.55"
        />
      </Box>
      <Typography variant="brand" sx={{ color: 'text.heading' }}>
        Weather-Aware Truck Routing
      </Typography>
    </Box>
  )
}

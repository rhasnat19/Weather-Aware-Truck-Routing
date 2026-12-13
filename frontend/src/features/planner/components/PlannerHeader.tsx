import type { ReactNode } from 'react'
import Avatar from '@mui/material/Avatar'
import Box from '@mui/material/Box'
import Typography from '@mui/material/Typography'
import { Brand } from '../../../components/Brand'
import { initials } from '../utils/driverName'

export interface PlannerHeaderProps {
  driverName: string
  statusChip: ReactNode
}

export function PlannerHeader({ driverName, statusChip }: PlannerHeaderProps) {
  return (
    <Box component="header" sx={{ borderBottom: 1, borderColor: 'divider' }}>
      <Box
        sx={{
          maxWidth: 1360,
          mx: 'auto',
          px: { xs: 2, sm: 4 },
          py: 1.75,
          display: 'flex',
          flexWrap: 'wrap',
          alignItems: 'center',
          rowGap: 1.5,
          columnGap: 2.5,
        }}
      >
        <Box sx={{ flex: '1 1 280px', minWidth: 0 }}>
          <Brand />
        </Box>
        {statusChip}
        {driverName && (
          <Box sx={{ display: 'flex', alignItems: 'center', gap: 1.25, minWidth: 0 }}>
            <Avatar aria-hidden="true">{initials(driverName)}</Avatar>
            <Typography
              noWrap
              sx={{ fontSize: '1rem', fontWeight: 600, color: 'text.primary', maxWidth: '16em' }}
            >
              {driverName}
            </Typography>
          </Box>
        )}
      </Box>
    </Box>
  )
}

import { AppBar, Box, Container, Paper, Toolbar, Typography } from '@mui/material'
import { HealthChip } from './features/health/HealthChip'

export default function App() {
  return (
    <Box sx={{ minHeight: '100vh', bgcolor: 'background.default' }}>
      <AppBar position="static" elevation={0}>
        <Toolbar sx={{ gap: 2 }}>
          <Typography variant="h6" component="h1" sx={{ flexGrow: 1 }}>
            Weather-Aware Truck Routing
          </Typography>
          <HealthChip />
        </Toolbar>
      </AppBar>
      <Container maxWidth="lg" sx={{ py: 4 }}>
        <Paper variant="outlined" sx={{ p: 3 }}>
          <Typography>Route planner coming next.</Typography>
        </Paper>
      </Container>
    </Box>
  )
}

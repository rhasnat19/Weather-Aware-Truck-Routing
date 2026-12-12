import { createTheme } from '@mui/material/styles'

export const theme = createTheme({
  cssVariables: true,
  shape: { borderRadius: 8 },
  typography: {
    fontFamily: 'system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif',
  },
})

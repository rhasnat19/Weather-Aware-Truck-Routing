import '@fontsource-variable/inter'
import '@fontsource-variable/oswald'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import CssBaseline from '@mui/material/CssBaseline'
import { ThemeProvider } from '@mui/material/styles'
import { QueryClientProvider } from '@tanstack/react-query'
import App from './App'
import { createQueryClient } from './lib/queryClient'
import { theme } from './theme'

const container = document.getElementById('root')
if (!container) throw new Error('The page has no #root element to render into.')

const queryClient = createQueryClient()

createRoot(container, {
  onUncaughtError: (error, info) => {
    console.error('Uncaught error', error, info.componentStack)
  },
  onCaughtError: (error, info) => {
    console.error('Error caught by a boundary', error, info.componentStack)
  },
  onRecoverableError: (error, info) => {
    console.warn('Recovered from an error', error, info.componentStack)
  },
}).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <ThemeProvider theme={theme}>
        <CssBaseline />
        <App />
      </ThemeProvider>
    </QueryClientProvider>
  </StrictMode>,
)

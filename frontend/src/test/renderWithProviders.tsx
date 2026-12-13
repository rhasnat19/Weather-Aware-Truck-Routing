import { ThemeProvider } from '@mui/material/styles'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, type RenderOptions } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { ReactElement, ReactNode } from 'react'
import { queryDefaults } from '../lib/queryClient'
import { theme } from '../theme'

export function createTestQueryClient(): QueryClient {
  return new QueryClient({ defaultOptions: { queries: { ...queryDefaults, retry: false } } })
}

interface ProviderOptions extends Omit<RenderOptions, 'wrapper'> {
  queryClient?: QueryClient
  userOptions?: Parameters<typeof userEvent.setup>[0]
}

/** Renders with a fresh QueryClient (no retries) and the app theme; `user` is set up before rendering. */
export function renderWithProviders(
  ui: ReactElement,
  { queryClient = createTestQueryClient(), userOptions, ...options }: ProviderOptions = {},
) {
  const user = userEvent.setup(userOptions)
  function Wrapper({ children }: { children: ReactNode }) {
    return (
      <QueryClientProvider client={queryClient}>
        <ThemeProvider theme={theme}>{children}</ThemeProvider>
      </QueryClientProvider>
    )
  }
  return { user, queryClient, ...render(ui, { wrapper: Wrapper, ...options }) }
}

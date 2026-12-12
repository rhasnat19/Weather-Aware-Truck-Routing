import createClient from 'openapi-fetch'
import type { paths } from './schema'

export const api = createClient<paths>({
  baseUrl: import.meta.env.VITE_API_BASE_URL || window.location.origin,
  // Resolve fetch per call so tests and polyfills can replace it.
  fetch: (request) => globalThis.fetch(request),
})

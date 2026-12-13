import { vi, type Mock } from 'vitest'
import type { paths } from '../api/schema'

export type ApiPath = keyof paths
type Handler = (request: Request) => Response | Promise<Response>

export function jsonResponse(body: unknown, status = 200, headers: HeadersInit = {}): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json', ...headers },
  })
}

/** A real error response in the API's `{ code, message, fields }` envelope. */
export function apiErrorResponse(
  status: number,
  code: string,
  {
    message = `${code} message`,
    fields = {},
    headers = {},
  }: {
    message?: string
    fields?: Record<string, string[]>
    headers?: HeadersInit
  } = {},
): Response {
  return jsonResponse({ code, message, fields }, status, headers)
}

export interface Deferred<T> {
  promise: Promise<T>
  resolve: (value: T) => void
  reject: (reason: unknown) => void
}

export function deferred<T>(): Deferred<T> {
  let resolve: (value: T) => void = () => {}
  let reject: (reason: unknown) => void = () => {}
  const promise = new Promise<T>((res, rej) => {
    resolve = res
    reject = rej
  })
  return { promise, resolve, reject }
}

export interface ApiStub {
  fetchMock: Mock<(input: RequestInfo | URL) => Promise<Response>>
  /** Every request sent to `path`, oldest first. */
  requests: (path: ApiPath) => Request[]
}

/** Stubs global fetch and answers by path (unlisted paths get a 404); `unstubGlobals` removes it after each test. */
export function stubApi(routes: Partial<Record<ApiPath, Handler>>): ApiStub {
  const seen: Request[] = []
  const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
    const request = input instanceof Request ? input : new Request(input)
    seen.push(request)
    const path = new URL(request.url).pathname
    const handler = Object.entries(routes).find(([route]) => route === path)?.[1]
    if (!handler) return apiErrorResponse(404, 'not_found')
    return handler(request)
  })
  vi.stubGlobal('fetch', fetchMock)
  return {
    fetchMock,
    requests: (path) => seen.filter((request) => new URL(request.url).pathname === path),
  }
}

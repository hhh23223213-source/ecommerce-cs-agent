/**
 * Thin fetch wrapper for the FastAPI backend.
 *
 * - Tokens are requested per role via the demo-session endpoint and cached in localStorage
 *   (keyed by role, so portal / workbench / admin tokens never overwrite each other).
 * - 401 responses invalidate the cached token and retry once.
 * - Every failure is normalised into `ApiError` with a human-readable message.
 */

export type ApiRole = 'customer' | 'agent' | 'admin'

const API_BASE: string = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? '/api/v1'
const TOKEN_PREFIX = 'chengzhou:auth:v2:'

export class ApiError extends Error {
  readonly status: number
  readonly code: string

  constructor(status: number, code: string, message: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
  }
}

function storageAvailable(): boolean {
  try {
    return typeof window !== 'undefined' && Boolean(window.localStorage)
  } catch {
    return false
  }
}

function decodeExp(token: string): number {
  try {
    const part = token.split('.')[1]
    if (!part) return 0
    let normalized = part.replace(/-/g, '+').replace(/_/g, '/')
    while (normalized.length % 4 !== 0) normalized += '='
    const payload = JSON.parse(atob(normalized)) as { exp?: number }
    return typeof payload.exp === 'number' ? payload.exp : 0
  } catch {
    return 0
  }
}

function readToken(role: ApiRole): string | null {
  if (!storageAvailable()) return null
  try {
    const raw = window.localStorage.getItem(TOKEN_PREFIX + role)
    if (!raw) return null
    const parsed = JSON.parse(raw) as { token?: string; exp?: number }
    if (!parsed.token) return null
    if (parsed.exp && parsed.exp * 1000 <= Date.now() + 5_000) {
      window.localStorage.removeItem(TOKEN_PREFIX + role)
      return null
    }
    return parsed.token
  } catch {
    return null
  }
}

function writeToken(role: ApiRole, token: string): void {
  if (!storageAvailable()) return
  try {
    window.localStorage.setItem(TOKEN_PREFIX + role, JSON.stringify({ token, exp: decodeExp(token) }))
  } catch {
    /* storage full / private mode: token simply stays in memory for this call */
  }
}

export function clearTokens(): void {
  if (!storageAvailable()) return
  for (const role of ['customer', 'agent', 'admin'] as const) {
    window.localStorage.removeItem(TOKEN_PREFIX + role)
  }
}

const tokenJobs = new Map<ApiRole, Promise<string>>()

async function fetchToken(role: ApiRole): Promise<string> {
  let response: Response
  try {
    response = await fetch(`${API_BASE}/auth/demo-session`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify({ role }),
    })
  } catch {
    throw new ApiError(0, 'network_error', '无法连接后端服务，请确认 FastAPI 已启动（默认 http://127.0.0.1:8010）')
  }
  const data = (await safeJson(response)) as Record<string, unknown> | null
  if (!response.ok) throw toApiError(response, data)
  const token = typeof data?.accessToken === 'string' ? data.accessToken : ''
  if (!token) throw new ApiError(500, 'bad_session', '登录响应缺少访问令牌')
  writeToken(role, token)
  return token
}

async function ensureToken(role: ApiRole, force = false): Promise<string> {
  if (!force) {
    const existing = readToken(role)
    if (existing) return existing
  }
  const pending = tokenJobs.get(role)
  if (pending && !force) return pending
  const job = fetchToken(role).finally(() => tokenJobs.delete(role))
  tokenJobs.set(role, job)
  return job
}

async function safeJson(response: Response): Promise<unknown> {
  try {
    const text = await response.text()
    return text ? JSON.parse(text) : null
  } catch {
    return null
  }
}

function toApiError(response: Response, data: unknown): ApiError {
  const body = (data ?? {}) as {
    error?: { code?: string; message?: string }
    detail?: string | { code?: string; message?: string }
  }
  let code = `http_${response.status}`
  let message = ''
  if (body.error && typeof body.error === 'object') {
    code = body.error.code ?? code
    message = body.error.message ?? ''
  } else if (body.detail && typeof body.detail === 'object') {
    code = body.detail.code ?? code
    message = body.detail.message ?? ''
  } else if (typeof body.detail === 'string') {
    message = body.detail
  }
  if (!message) {
    if (response.status === 401) message = '登录状态已失效，请刷新页面重试'
    else if (response.status === 403) message = '当前账号无权执行该操作'
    else if (response.status === 404) message = '资源不存在或无权访问'
    else if (response.status >= 500) message = '后端服务出现异常，请稍后重试'
    else message = `请求失败（HTTP ${response.status}）`
  }
  return new ApiError(response.status, code, message)
}

export interface RequestOptions {
  method?: 'GET' | 'POST' | 'PATCH' | 'DELETE'
  role?: ApiRole
  body?: unknown
  headers?: Record<string, string>
  query?: Record<string, string | number | boolean | undefined | null>
  auth?: boolean
  retryOn401?: boolean
}

function buildUrl(path: string, query?: RequestOptions['query']): string {
  const normalizedPath = path.startsWith('/') ? path : `/${path}`
  let url = `${API_BASE}${normalizedPath}`
  if (query) {
    const params = new URLSearchParams()
    for (const [key, value] of Object.entries(query)) {
      if (value === undefined || value === null || value === '') continue
      params.set(key, String(value))
    }
    const queryString = params.toString()
    if (queryString) url += `?${queryString}`
  }
  return url
}

export async function apiFetch<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = 'GET', role = 'customer', body, headers = {}, query, auth = true } = options
  const url = buildUrl(path, query)

  const send = async (forceToken: boolean): Promise<Response> => {
    const finalHeaders: Record<string, string> = { Accept: 'application/json', ...headers }
    if (body !== undefined) finalHeaders['Content-Type'] = 'application/json'
    if (auth) finalHeaders.Authorization = `Bearer ${await ensureToken(role, forceToken)}`
    try {
      return await fetch(url, {
        method,
        headers: finalHeaders,
        body: body !== undefined ? JSON.stringify(body) : undefined,
      })
    } catch {
      throw new ApiError(0, 'network_error', '无法连接后端服务，请确认 FastAPI 已启动（默认 http://127.0.0.1:8010）')
    }
  }

  let response = await send(false)
  if (response.status === 401 && auth && options.retryOn401 !== false) {
    clearTokenFor(role)
    response = await send(true)
  }
  const data = await safeJson(response)
  if (!response.ok) throw toApiError(response, data)
  return data as T
}

function clearTokenFor(role: ApiRole): void {
  if (!storageAvailable()) return
  window.localStorage.removeItem(TOKEN_PREFIX + role)
}

export function apiBaseUrl(): string {
  return API_BASE
}

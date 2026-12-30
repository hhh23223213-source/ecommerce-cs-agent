import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError, apiBaseUrl, apiFetch, clearTokens } from '@/api/client'

function base64Url(value: string): string {
  return btoa(value).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/g, '')
}

function makeToken(expSecondsFromNow = 3600, tag = 'a'): string {
  const exp = Math.floor(Date.now() / 1000) + expSecondsFromNow
  return `${base64Url(JSON.stringify({ alg: 'HS256', typ: 'JWT' }))}.${base64Url(JSON.stringify({ sub: tag, exp }))}.sig`
}

function jsonResponse(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

describe('api client', () => {
  let fetchMock: ReturnType<typeof vi.fn>

  beforeEach(() => {
    clearTokens()
    fetchMock = vi.fn()
    vi.stubGlobal('fetch', fetchMock)
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    clearTokens()
  })

  it('uses the /api/v1 prefix by default', () => {
    expect(apiBaseUrl()).toBe('/api/v1')
  })

  it('requests a demo token once per role and reuses it', async () => {
    const token = makeToken(3600, 'u-1001')
    fetchMock
      .mockResolvedValueOnce(jsonResponse(200, { accessToken: token, tokenType: 'bearer', expiresIn: 7200 }))
      .mockResolvedValueOnce(jsonResponse(200, { userMessage: {}, assistantMessage: null }))
      .mockResolvedValueOnce(jsonResponse(200, { conversationId: 'cv-1' }))

    await apiFetch('/chat/sessions/cv-1/messages', { method: 'POST', role: 'customer', body: { text: '你好' } })
    await apiFetch('/chat/sessions/cv-1/messages', { method: 'POST', role: 'customer', body: { text: '再问一次' } })

    expect(fetchMock).toHaveBeenCalledTimes(3)
    const [sessionUrl, sessionInit] = fetchMock.mock.calls[0] as [string, RequestInit]
    expect(sessionUrl).toBe('/api/v1/auth/demo-session')
    expect(sessionInit.method).toBe('POST')
    expect(JSON.parse(String(sessionInit.body))).toEqual({ role: 'customer' })

    const [messageUrl, messageInit] = fetchMock.mock.calls[1] as [string, RequestInit]
    expect(messageUrl).toBe('/api/v1/chat/sessions/cv-1/messages')
    expect((messageInit.headers as Record<string, string>).Authorization).toBe(`Bearer ${token}`)
    expect(JSON.parse(String(messageInit.body))).toEqual({ text: '你好' })
  })

  it('keeps separate tokens for customer and agent roles', async () => {
    fetchMock
      .mockResolvedValueOnce(jsonResponse(200, { accessToken: makeToken(3600, 'customer') }))
      .mockResolvedValueOnce(jsonResponse(200, { tickets: [] }))
      .mockResolvedValueOnce(jsonResponse(200, { accessToken: makeToken(3600, 'agent') }))
      .mockResolvedValueOnce(jsonResponse(200, { tickets: [] }))
      .mockResolvedValueOnce(jsonResponse(200, { tickets: [] }))

    await apiFetch('/tickets', { role: 'customer' })
    await apiFetch('/tickets', { role: 'agent' })
    await apiFetch('/tickets', { role: 'agent' })

    expect(fetchMock).toHaveBeenCalledTimes(5)
    const subjectOf = (storageKey: string): string => {
      const token = (JSON.parse(window.localStorage.getItem(storageKey) ?? '{}') as { token?: string }).token ?? ''
      let payload = token.split('.')[1] ?? ''
      while (payload.length % 4 !== 0) payload += '='
      return (JSON.parse(atob(payload.replace(/-/g, '+').replace(/_/g, '/'))) as { sub: string }).sub
    }
    expect(subjectOf('chengzhou:auth:v2:customer')).toBe('customer')
    expect(subjectOf('chengzhou:auth:v2:agent')).toBe('agent')
  })

  it('refreshes the token once on 401 and retries the request', async () => {
    const stale = makeToken(3600, 'stale')
    const fresh = makeToken(3600, 'fresh')
    fetchMock
      .mockResolvedValueOnce(jsonResponse(200, { accessToken: stale }))
      .mockResolvedValueOnce(jsonResponse(401, { error: { code: 'unauthorized', message: '登录状态已失效' } }))
      .mockResolvedValueOnce(jsonResponse(200, { accessToken: fresh }))
      .mockResolvedValueOnce(jsonResponse(200, { ok: true }))

    const result = await apiFetch<{ ok: boolean }>('/orders')
    expect(result.ok).toBe(true)
    expect(fetchMock).toHaveBeenCalledTimes(4)
    const lastInit = fetchMock.mock.calls[3]![1] as RequestInit
    expect((lastInit.headers as Record<string, string>).Authorization).toBe(`Bearer ${fresh}`)
  })

  it('normalises backend errors into ApiError with code and message', async () => {
    fetchMock
      .mockResolvedValueOnce(jsonResponse(200, { accessToken: makeToken() }))
      .mockResolvedValueOnce(jsonResponse(404, { error: { code: 'not_found', message: '订单不存在' } }))

    await expect(apiFetch('/orders/o-9999')).rejects.toMatchObject({
      name: 'ApiError',
      status: 404,
      code: 'not_found',
      message: '订单不存在',
    })
  })

  it('falls back to readable messages for bare detail responses', async () => {
    fetchMock
      .mockResolvedValueOnce(jsonResponse(200, { accessToken: makeToken() }))
      .mockResolvedValueOnce(jsonResponse(403, { detail: { code: 'forbidden', message: '当前账号无权执行该操作' } }))

    await expect(apiFetch('/admin/rules')).rejects.toMatchObject({ status: 403, code: 'forbidden' })
  })

  it('reports a friendly network error when the backend is unreachable', async () => {
    fetchMock.mockRejectedValue(new TypeError('Failed to fetch'))

    await expect(apiFetch('/health', { auth: false })).rejects.toBeInstanceOf(ApiError)
    await expect(apiFetch('/health', { auth: false })).rejects.toMatchObject({
      status: 0,
      code: 'network_error',
      message: expect.stringContaining('无法连接后端服务'),
    })
  })

  it('discards expired cached tokens before calling the API', async () => {
    window.localStorage.setItem(
      'chengzhou:auth:v2:customer',
      JSON.stringify({ token: makeToken(-60), exp: Math.floor(Date.now() / 1000) - 60 }),
    )
    fetchMock
      .mockResolvedValueOnce(jsonResponse(200, { accessToken: makeToken(3600, 'renewed') }))
      .mockResolvedValueOnce(jsonResponse(200, { ok: true }))

    await apiFetch('/chat/sessions/active')
    expect(fetchMock.mock.calls[0]![0]).toBe('/api/v1/auth/demo-session')
  })
})

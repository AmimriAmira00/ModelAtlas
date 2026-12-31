import { afterEach, describe, expect, it, vi } from 'vitest'
import { api, clearToken, setToken } from '../api/client'

afterEach(() => { vi.unstubAllGlobals(); clearToken() })

describe('frontend API integration', () => {
  it('logs in with bearer token and creates a collection', async () => {
    const calls: Array<{ url: string; method: string; body?: any; auth?: string | null }> = []
    vi.stubGlobal('fetch', vi.fn(async (url: string, init: any) => {
      calls.push({ url, method: init.method || 'GET', body: init.body ? JSON.parse(init.body) : undefined, auth: init.headers?.Authorization || null })
      if (url.endsWith('/api/v1/auth/login')) {
        return new Response(JSON.stringify({
          access_token: 'test-token',
          token_type: 'bearer',
          user: { id: 1, email: 'dev@example.com', role: 'user', is_active: true, created_at: '2026-12-31T00:00:00Z' },
        }), { status: 200 })
      }
      if (url.endsWith('/api/v1/workspace/collections')) {
        return new Response(JSON.stringify({ id: 7, name: 'My Project', description: null, created_at: '2026-12-31T00:00:00Z', updated_at: '2026-12-31T00:00:00Z', item_count: 0 }), { status: 201 })
      }
      if (url.endsWith('/api/v1/workspace/collections/7/items')) {
        return new Response(JSON.stringify({ id: 1, offering_id: 3, created_at: '2026-12-31T00:00:00Z' }), { status: 201 })
      }
      return new Response('{}', { status: 404 })
    }))

    const login = await api.login({ email: 'dev@example.com', password: 'StrongPass123!' })
    setToken(login.access_token)
    const collection = await api.createCollection({ name: 'My Project' })
    expect(collection.id).toBe(7)
    const item = await api.addCollectionItem(collection.id, 3)
    expect(item.offering_id).toBe(3)

    expect(calls[0].method).toBe('POST')
    expect(calls[1].auth).toBe('Bearer test-token')
    expect(calls[2].body).toEqual({ offering_id: 3 })
  })

  it('surfaces structured backend errors', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response(
      JSON.stringify({ error: { code: 'unauthorized', message: 'Authentication required.', details: [] } }),
      { status: 401 }
    )))
    await expect(api.collections()).rejects.toThrow('Authentication required.')
  })
})

import { afterEach, describe, expect, it, vi } from 'vitest'
import { api, clearToken, setToken } from '../api/client'

afterEach(() => { vi.unstubAllGlobals(); clearToken() })

describe('V4 community API client', () => {
  it('searches publicly, submits authenticated contributions and publishes an explicit collection', async () => {
    const calls: Array<{ url: string; method: string; auth?: string; body?: any }> = []
    vi.stubGlobal('fetch', vi.fn(async (url: string, init: any) => {
      calls.push({ url, method: init.method || 'GET', auth: init.headers?.Authorization, body: init.body })
      if (url.startsWith('/api/v1/community/contributions?')) {
        return new Response(JSON.stringify({ items: [], total: 0, page: 1, page_size: 20 }), { status: 200 })
      }
      if (url.endsWith('/api/v1/community/contributions') && init.method === 'POST') {
        return new Response(JSON.stringify({ id: 11, title: 'Discovery', status: 'pending' }), { status: 201 })
      }
      if (url.endsWith('/api/v1/workspace/collections/3/publish')) {
        return new Response(JSON.stringify({ id: 4, title: 'Public shortlist', offerings: [{ offering_id: 8 }] }), { status: 200 })
      }
      return new Response('{}', { status: 404 })
    }))
    setToken('community-token')
    const feed = await api.community({ tag: 'local', popularity: true })
    expect(feed.total).toBe(0)
    const created = await api.createContribution({
      kind: 'local_model', title: 'Discovery', description: 'A local model integration note.',
      tags: ['local'],
    })
    expect(created.status).toBe('pending')
    const publication = await api.publishCollection(3, {
      title: 'Public shortlist', offering_ids: [8],
    })
    expect(publication.offerings[0].offering_id).toBe(8)
    expect(calls[0].url).toContain('tag=local')
    expect(calls[1].auth).toBe('Bearer community-token')
    expect(JSON.parse(calls[1].body).kind).toBe('local_model')
    expect(JSON.parse(calls[2].body)).toEqual({ title: 'Public shortlist', offering_ids: [8] })
  })

  it('sends votes and keeps moderation behind bearer auth', async () => {
    const calls: Array<{ url: string; method: string; auth?: string }> = []
    vi.stubGlobal('fetch', vi.fn(async (url: string, init: any) => {
      calls.push({ url, method: init.method || 'GET', auth: init.headers?.Authorization })
      return new Response(JSON.stringify({ contribution_id: 5, value: 1 }), { status: 200 })
    }))
    setToken('voter-token')
    await api.voteContribution(5, 1)
    expect(calls[0].url).toBe('/api/v1/community/contributions/5/vote')
    expect(calls[0].auth).toBe('Bearer voter-token')
  })
})

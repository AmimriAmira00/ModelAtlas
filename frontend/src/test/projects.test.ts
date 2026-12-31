import { afterEach, describe, expect, it, vi } from 'vitest'
import { api, clearToken, setToken } from '../api/client'

afterEach(() => { vi.unstubAllGlobals(); clearToken() })

describe('V3 advisor API client', () => {
  it('creates a project, imports a README and runs a recommendation with bearer auth', async () => {
    const calls: Array<{ url: string; method: string; auth?: string | null; body?: any }> = []
    vi.stubGlobal('fetch', vi.fn(async (url: string, init: any) => {
      calls.push({ url, method: init.method || 'GET', auth: init.headers?.Authorization || null, body: init.body })
      if (url.endsWith('/api/v1/projects') && init.method === 'POST') {
        return new Response(JSON.stringify({ id: 4, name: 'Notes', status: 'active' }), { status: 201 })
      }
      if (url.endsWith('/api/v1/projects/4/import')) {
        return new Response(JSON.stringify({ evidence_id: 1, profile: { id: 9, confirmed: false }, evidence: [], clarifications: [], warnings: [] }), { status: 200 })
      }
      if (url.endsWith('/api/v1/projects/4/analyze-text')) {
        return new Response(JSON.stringify({ evidence_id: 2, profile: { id: 10, confirmed: false }, evidence: [], clarifications: [], warnings: [] }), { status: 200 })
      }
      if (url.endsWith('/api/v1/projects/4/recommendations') && init.method === 'POST') {
        return new Response(JSON.stringify({ id: 2, mode: 'balanced', candidates: [], excluded: [] }), { status: 201 })
      }
      return new Response('{}', { status: 404 })
    }))

    setToken('advisor-token')
    const project = await api.createProject({ name: 'Notes' })
    expect(project.id).toBe(4)
    const imported = await api.importDocument(4, new File(['# Notes'], 'README.md', { type: 'text/markdown' }))
    expect(imported.profile.confirmed).toBe(false)
    const analyzed = await api.analyzeText(4, { description: 'A local notes project' })
    expect(analyzed.profile.id).toBe(10)
    const rec = await api.createRecommendation(4, { mode: 'balanced' })
    expect(rec.id).toBe(2)

    expect(calls[0].auth).toBe('Bearer advisor-token')
    expect(calls[1].body).toBeInstanceOf(FormData)
    expect(calls[1].auth).toBe('Bearer advisor-token')
    expect(JSON.parse(calls[2].body).description).toBe('A local notes project')
    expect(JSON.parse(calls[3].body).mode).toBe('balanced')
  })

  it('surfaces advisor validation errors', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response(
      JSON.stringify({ error: { code: 'confirmation_required', message: 'Confirm requirements first.', details: [] } }),
      { status: 409 },
    )))
    await expect(api.createRecommendation(1, { mode: 'local_only' })).rejects.toThrow('Confirm requirements first.')
  })
})

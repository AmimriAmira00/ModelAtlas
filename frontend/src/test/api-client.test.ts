import { describe, expect, it, vi } from 'vitest'
import { getToken, setToken, clearToken, request } from '../api/client'

describe('token storage', () => {
  it('stores and clears token', () => {
    clearToken()
    expect(getToken()).toBeNull()
    setToken('abc')
    expect(getToken()).toBe('abc')
    expect(sessionStorage.getItem('modelatlas_token')).toBe('abc')
    expect(localStorage.getItem('modelatlas_token')).toBeNull()
    clearToken()
    expect(getToken()).toBeNull()
  })
})

it('shows the support request ID for a server error', async () => {
  vi.stubGlobal('fetch', async () => new Response('{}', {
    status: 503, headers: { 'X-Request-ID': 'example-id' },
  }))
  try {
    await expect(request('/api/v1/models')).rejects.toThrow('Request failed (503) (request example-id)')
  } finally {
    vi.unstubAllGlobals()
  }
})

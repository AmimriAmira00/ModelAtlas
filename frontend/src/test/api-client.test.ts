import { describe, expect, it } from 'vitest'
import { getToken, setToken, clearToken } from '../api/client'

describe('token storage', () => {
  it('stores and clears token', () => {
    clearToken()
    expect(getToken()).toBeNull()
    setToken('abc')
    expect(getToken()).toBe('abc')
    clearToken()
    expect(getToken()).toBeNull()
  })
})

import React, { createContext, useContext, useEffect, useMemo, useState } from 'react'
import { api, clearToken, getToken, setToken } from '../api/client'
import type { User } from '../api/types'

type AuthCtx = {
  user: User | null
  token: string | null
  loading: boolean
  login: (email: string, password: string) => Promise<void>
  register: (email: string, password: string, display_name?: string) => Promise<void>
  logout: () => Promise<boolean>
  refresh: () => Promise<void>
}

const Ctx = createContext<AuthCtx | undefined>(undefined)

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [token, setTok] = useState<string | null>(getToken())
  const [loading, setLoading] = useState(true)

  async function refresh() {
    const t = getToken()
    if (!t) { setUser(null); setTok(null); setLoading(false); return }
    try {
      const me = await api.me(t)
      if (getToken() !== t) return
      setUser(me); setTok(t)
    } catch {
      if (getToken() !== t) return
      clearToken(); setUser(null); setTok(null)
    } finally { setLoading(false) }
  }

  useEffect(() => { void refresh() }, [])

  async function login(email: string, password: string) {
    const res = await api.login({ email, password })
    setToken(res.access_token); setTok(res.access_token); setUser(res.user)
  }
  async function register(email: string, password: string, display_name?: string) {
    const res = await api.register({ email, password, display_name })
    setToken(res.access_token); setTok(res.access_token); setUser(res.user)
  }
  async function logout() {
    let revoked = false
    try { if (getToken()) revoked = (await api.logout()).logged_out } catch { /* still clear this tab */ }
    clearToken(); setTok(null); setUser(null)
    return revoked
  }

  const value = useMemo(() => ({ user, token, loading, login, register, logout, refresh }), [user, token, loading])
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}

export function useAuth() {
  const v = useContext(Ctx)
  if (!v) throw new Error('useAuth must be used within AuthProvider')
  return v
}

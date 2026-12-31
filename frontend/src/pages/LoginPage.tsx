import { useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { useAuth } from '../auth/AuthContext'
import { ErrorBox } from '../components/State'

export function LoginPage() {
  const { login } = useAuth()
  const nav = useNavigate()
  const loc = useLocation() as any
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault(); setErr(''); setBusy(true)
    try { await login(email, password); nav(loc.state?.from || '/workspace', { replace: true }) }
    catch (e: any) { setErr(e.message || 'Login failed.') }
    finally { setBusy(false) }
  }

  return (
    <div className="auth-box card">
      <h1>Log in</h1>
      <p className="muted">Access your private workspace, collections and notes.</p>
      {err && <ErrorBox message={err} />}
      <form onSubmit={onSubmit}>
        <div className="field"><label htmlFor="email">Email</label><input id="email" type="email" value={email} onChange={e => setEmail(e.target.value)} required autoComplete="email" /></div>
        <div className="field"><label htmlFor="password">Password</label><input id="password" type="password" value={password} onChange={e => setPassword(e.target.value)} required autoComplete="current-password" /></div>
        <button className="btn primary" disabled={busy} type="submit">{busy ? 'Signing in…' : 'Log in'}</button>
      </form>
      <p className="small muted" style={{ marginTop: 12 }}>No account? <Link to="/register">Create one</Link>.</p>
    </div>
  )
}
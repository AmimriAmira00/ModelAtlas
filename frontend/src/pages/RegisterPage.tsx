import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useAuth } from '../auth/AuthContext'
import { ErrorBox } from '../components/State'

export function RegisterPage() {
  const { register } = useAuth()
  const nav = useNavigate()
  const [email, setEmail] = useState('')
  const [displayName, setDisplayName] = useState('')
  const [password, setPassword] = useState('')
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault(); setErr(''); setBusy(true)
    try { await register(email, password, displayName || undefined); nav('/workspace', { replace: true }) }
    catch (e: any) { setErr(e.message || 'Registration failed.') }
    finally { setBusy(false) }
  }

  return (
    <div className="auth-box card">
      <h1>Create account</h1>
      <p className="muted">Save models, organize collections and keep private notes.</p>
      {err && <ErrorBox message={err} />}
      <form onSubmit={onSubmit}>
        <div className="field"><label htmlFor="displayName">Display name (optional)</label><input id="displayName" value={displayName} onChange={e => setDisplayName(e.target.value)} autoComplete="name" /></div>
        <div className="field"><label htmlFor="email">Email</label><input id="email" type="email" value={email} onChange={e => setEmail(e.target.value)} required autoComplete="email" /></div>
        <div className="field"><label htmlFor="password">Password</label><input id="password" type="password" value={password} onChange={e => setPassword(e.target.value)} required minLength={10} autoComplete="new-password" /><div className="small muted">At least 10 characters.</div></div>
        <button className="btn primary" disabled={busy} type="submit">{busy ? 'Creating account…' : 'Register'}</button>
      </form>
      <p className="small muted" style={{ marginTop: 12 }}>Already have an account? <Link to="/login">Log in</Link>.</p>
    </div>
  )
}
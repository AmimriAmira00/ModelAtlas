import { useEffect, useState } from 'react'
import { api } from '../api/client'
import type { ApiConfig } from '../api/types'
import { Empty, ErrorBox, Loading } from '../components/State'
import { useAuth } from '../auth/AuthContext'

const empty = { provider_name: '', model_name: '', endpoint: '', documentation_url: '', env_var_name: '', notes: '' }

export function SettingsPage() {
  const { user, refresh } = useAuth()
  const [displayName, setDisplayName] = useState(user?.display_name || '')
  const [configs, setConfigs] = useState<ApiConfig[]>([])
  const [form, setForm] = useState(empty)
  const [msg, setMsg] = useState('')
  const [err, setErr] = useState('')
  const [loading, setLoading] = useState(true)

  async function load() { setLoading(true); setErr(''); try { setConfigs(await api.apiConfigs()) } catch (e: any) { setErr(e.message) } finally { setLoading(false) } }
  useEffect(() => { void load() }, [])
  useEffect(() => { setDisplayName(user?.display_name || '') }, [user])

  async function saveProfile(e: React.FormEvent) {
    e.preventDefault(); setErr(''); setMsg('')
    try { await api.updateMe({ display_name: displayName || null }); await refresh(); setMsg('Profile updated.') } catch (e: any) { setErr(e.message) }
  }

  async function createConfig(e: React.FormEvent) {
    e.preventDefault(); setErr(''); setMsg('')
    try {
      await api.createApiConfig({
        provider_name: form.provider_name,
        model_name: form.model_name || undefined,
        endpoint: form.endpoint || undefined,
        documentation_url: form.documentation_url || undefined,
        env_var_name: form.env_var_name || undefined,
        notes: form.notes || undefined,
      })
      setForm(empty); setMsg('Configuration saved.'); await load()
    } catch (e: any) { setErr(e.message) }
  }

  async function removeConfig(id: number) {
    if (!confirm('Delete this configuration?')) return
    try { await api.deleteApiConfig(id); await load() } catch (e: any) { setErr(e.message) }
  }

  return (
    <div>
      <div className="page-header"><div><h1>Account settings</h1><p className="muted">Manage your profile and non-secret API configuration metadata.</p></div></div>
      {err && <ErrorBox message={err} />}
      {msg && <div className="panel" role="status">{msg}</div>}

      <div className="panel">
        <h2 style={{ marginTop: 0 }}>Profile</h2>
        <form onSubmit={saveProfile}>
          <div className="field"><label>Email</label><input value={user?.email || ''} disabled /></div>
          <div className="field"><label htmlFor="displayName">Display name</label><input id="displayName" value={displayName} onChange={e => setDisplayName(e.target.value)} /></div>
          <button className="btn primary" type="submit">Save profile</button>
        </form>
      </div>

      <div className="panel">
        <h2 style={{ marginTop: 0 }}>API configuration library (non-secret)</h2>
        <p className="muted small">Store provider/model/endpoint metadata and the environment variable name. Do not store actual API keys here. See <code>docs/credential-vault-design.md</code> for the future secure vault design.</p>
        <form onSubmit={createConfig}>
          <div className="filters">
            <div className="field"><label htmlFor="pname">Provider</label><input id="pname" value={form.provider_name} onChange={e => setForm({ ...form, provider_name: e.target.value })} required /></div>
            <div className="field"><label htmlFor="mname">Model</label><input id="mname" value={form.model_name} onChange={e => setForm({ ...form, model_name: e.target.value })} /></div>
            <div className="field"><label htmlFor="endpoint">Endpoint</label><input id="endpoint" value={form.endpoint} onChange={e => setForm({ ...form, endpoint: e.target.value })} /></div>
            <div className="field"><label htmlFor="env">Env var name</label><input id="env" value={form.env_var_name} onChange={e => setForm({ ...form, env_var_name: e.target.value })} placeholder="OPENAI_API_KEY" /></div>
          </div>
          <div className="field"><label htmlFor="doc">Documentation URL</label><input id="doc" value={form.documentation_url} onChange={e => setForm({ ...form, documentation_url: e.target.value })} /></div>
          <div className="field"><label htmlFor="notes">Notes</label><textarea id="notes" value={form.notes} onChange={e => setForm({ ...form, notes: e.target.value })} /></div>
          <button className="btn primary" type="submit">Save configuration</button>
        </form>
      </div>

      <h2 className="section-title">Saved configurations</h2>
      {loading ? <Loading /> : configs.length === 0 ? <Empty label="No API configurations saved." /> : (
        <div className="grid cards">{configs.map(c => (
          <div className="card" key={c.id}>
            <h3>{c.provider_name}</h3>
            <p className="muted">{c.model_name || 'No model specified'}</p>
            <dl className="kv">
              <dt>Endpoint</dt><dd>{c.endpoint || 'Unknown'}</dd>
              <dt>Env var</dt><dd>{c.env_var_name || 'Unknown'}</dd>
              <dt>Docs</dt><dd>{c.documentation_url && /^https?:\/\//i.test(c.documentation_url) ? <a href={c.documentation_url} target="_blank" rel="noreferrer">Link</a> : 'Unknown'}</dd>
            </dl>
            {c.notes && <p className="small muted">{c.notes}</p>}
            <button className="btn danger" onClick={() => void removeConfig(c.id)}>Delete</button>
          </div>
        ))}</div>
      )}
    </div>
  )
}

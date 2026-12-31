import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import type { Provider } from '../api/types'
import { Empty, ErrorBox, Loading } from '../components/State'

export function ProvidersPage() {
  const [items, setItems] = useState<Provider[]>([])
  const [q, setQ] = useState('')
  const [loading, setLoading] = useState(true)
  const [err, setErr] = useState('')

  async function load() {
    setLoading(true); setErr('')
    try { const res = await api.providers({ q: q || undefined, page_size: 50 }); setItems(res.items) }
    catch (e: any) { setErr(e.message) }
    finally { setLoading(false) }
  }
  useEffect(() => { void load() }, [])

  return (
    <div>
      <div className="page-header"><div><h1>Provider directory</h1><p className="muted">Platforms and runtimes exposing AI models.</p></div></div>
      <div className="panel row">
        <div style={{ flex: 1 }}><label htmlFor="pq">Search providers</label><input id="pq" value={q} onChange={e => setQ(e.target.value)} placeholder="Name or description" /></div>
        <div style={{ alignSelf: 'end' }}><button className="btn primary" onClick={() => void load()}>Apply</button></div>
      </div>
      {loading ? <Loading /> : err ? <ErrorBox message={err} /> : items.length === 0 ? <Empty label="No providers found." /> : (
        <div className="grid cards">{items.map(p => (
          <div className="card" key={p.id}>
            <h3><Link to={`/providers/${p.id}`}>{p.name}</Link></h3>
            <p className="muted">{p.description || 'No description provided.'}</p>
            <div className="meta">
              <span className="badge">{p.authentication_type || 'auth unknown'}</span>
              {p.documentation_url && <a className="badge" href={p.documentation_url} target="_blank" rel="noreferrer">Docs</a>}
            </div>
          </div>
        ))}</div>
      )}
    </div>
  )
}
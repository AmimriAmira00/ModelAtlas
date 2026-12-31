import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import type { ApiConfig, Bookmark, Collection, Note, SavedOffering } from '../api/types'
import { Empty, ErrorBox, Loading } from '../components/State'
import { useAuth } from '../auth/AuthContext'

export function WorkspacePage() {
  const { user } = useAuth()
  const [collections, setCollections] = useState<Collection[]>([])
  const [bookmarks, setBookmarks] = useState<Bookmark[]>([])
  const [notes, setNotes] = useState<Note[]>([])
  const [configs, setConfigs] = useState<ApiConfig[]>([])
  const [saved, setSaved] = useState<SavedOffering[]>([])
  const [q, setQ] = useState('')
  const [err, setErr] = useState('')
  const [loading, setLoading] = useState(true)

  async function load(search?: string) {
    setLoading(true); setErr('')
    try {
      const [c, b, n, cfg, s] = await Promise.all([api.collections(), api.bookmarks(), api.notes(), api.apiConfigs(), api.savedOfferings(search)])
      setCollections(c); setBookmarks(b); setNotes(n); setConfigs(cfg); setSaved(s.items)
    } catch (e: any) { setErr(e.message) } finally { setLoading(false) }
  }
  useEffect(() => { void load() }, [])

  return (
    <div>
      <div className="page-header">
        <div>
          <h1>Personal workspace</h1>
          <p className="muted">Welcome{user?.display_name ? `, ${user.display_name}` : ''}. Your saved models, collections and notes are private.</p>
        </div>
      </div>

      <div className="panel">
        <label htmlFor="saved-search">Search saved offerings</label>
        <div className="row">
          <input id="saved-search" value={q} onChange={e => setQ(e.target.value)} placeholder="Search by model or provider name" />
          <button className="btn" onClick={() => void load(q || undefined)}>Search</button>
        </div>
      </div>

      {loading ? <Loading /> : err ? <ErrorBox message={err} /> : (
        <>
          <div className="grid cards" style={{ marginBottom: 24 }}>
            <div className="card"><div className="muted small">Collections</div><h2>{collections.length}</h2><Link to="/collections">Manage collections</Link></div>
            <div className="card"><div className="muted small">Bookmarks</div><h2>{bookmarks.length}</h2><Link to="/bookmarks">View bookmarks</Link></div>
            <div className="card"><div className="muted small">Notes</div><h2>{notes.length}</h2><Link to="/notes">View notes</Link></div>
            <div className="card"><div className="muted small">API configs</div><h2>{configs.length}</h2><Link to="/settings">Manage settings</Link></div>
          </div>

          <h2 className="section-title">Saved offerings</h2>
          {saved.length === 0 ? <Empty label="No saved offerings yet. Browse models and bookmark or add them to a collection." /> : (
            <div className="table-wrap"><table><thead><tr><th>Model</th><th>Provider</th><th>Deployment</th><th></th></tr></thead><tbody>
              {saved.map(s => <tr key={s.offering_id}><td>{s.model_name}</td><td>{s.provider_name}</td><td>{s.deployment_type || 'Unknown'}</td><td><Link to={`/offerings/${s.offering_id}`}>Open</Link></td></tr>)}
            </tbody></table></div>
          )}
        </>
      )}
    </div>
  )
}

import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import {CatalogQueue} from './ChangesPage'
import { useAuth } from '../auth/AuthContext'
import { Empty, ErrorBox, Loading } from '../components/State'

type Dashboard = {
  pending_contributions: Array<any>
  pending_reviews: Array<any>
  open_reports: Array<any>
  catalog_corrections: Array<any>
  notice: string
}

export function ModerationPage() {
  const { user } = useAuth()
  const [data, setData] = useState<Dashboard | null>(null)
  const [actions, setActions] = useState<any[]>([])
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)

  async function load() {
    setLoading(true); setError('')
    try {
      const [dashboard, history] = await Promise.all([api.moderationDashboard(), api.moderationActions()])
      setData(dashboard); setActions(history)
    } catch (e: any) { setError(e.message) } finally { setLoading(false) }
  }
  useEffect(() => { void load() }, [])

  async function contribution(id: number, decision: string) {
    const note = window.prompt('Moderation note (optional)') || undefined
    const verified = decision==='approved' && window.confirm('Have you independently verified this contribution for knowledge search? Cancel approves without verification.')
    try { await api.moderateContribution(id, { decision, note, verification_status:verified?'verified':undefined }); await load() }
    catch (e: any) { setError(e.message) }
  }
  async function review(id: number, decision: string) {
    try { await api.moderateReview(id, { decision, note: window.prompt('Moderation note (optional)') || undefined }); await load() }
    catch (e: any) { setError(e.message) }
  }
  async function report(id: number, decision: string) {
    try { await api.decideReport(id, { decision, note: window.prompt('Moderation note (optional)') || undefined }); await load() }
    catch (e: any) { setError(e.message) }
  }

  if (user?.role !== 'admin') return <ErrorBox message="Administrator permissions are required for moderation." />
  if (loading) return <Loading label="Loading moderation queue…" />
  if (!data) return <ErrorBox message={error || 'Unable to load moderation dashboard.'} />
  return <div>
    <div className="page-header"><div><h1>Community moderation</h1><p className="muted">Review submissions, reports and catalog corrections. Approval never changes verified catalog data.</p></div><Link to="/community">Community</Link></div>
    {error && <ErrorBox message={error} />}
    <div className="panel"><p>{data.notice}</p></div>
    <CatalogQueue/>
    <div className="panel"><h2 className="section-title">Pending contributions</h2>
      {data.pending_contributions.length === 0 ? <Empty label="No pending contributions." /> : data.pending_contributions.map(item => <article className="card" key={item.id} style={{ marginBottom: 12 }}>
        <div className="row"><strong>{item.title}</strong><span className="badge">{item.kind}</span></div><p>{item.description}</p>
        {item.proposed_correction && <p>Proposed correction to <strong>{item.correction_field}</strong>: {item.proposed_correction} <span className="muted">(does not auto-update catalog)</span></p>}
        {item.official_source_url && <p><a href={item.official_source_url} target="_blank" rel="noreferrer">Source link</a></p>}
        <div className="row"><button className="btn primary" onClick={() => void contribution(item.id, 'approved')}>Approve</button><button className="btn" onClick={() => void contribution(item.id, 'rejected')}>Reject</button><button className="btn danger" onClick={() => void contribution(item.id, 'removed')}>Remove</button></div>
      </article>)}
    </div>
    <div className="panel"><h2 className="section-title">Open reports / stale information</h2>
      {data.open_reports.length === 0 ? <Empty label="No open reports." /> : data.open_reports.map(item => <article className="card" key={item.id} style={{ marginBottom: 12 }}>
        <p><strong>{item.reason}</strong> report on {item.contribution?.title || `contribution #${item.contribution_id}`} — {item.details || 'No reporter details.'}</p>
        <div className="row"><button className="btn" onClick={() => void report(item.id, 'dismissed')}>Dismiss</button><button className="btn primary" onClick={() => void report(item.id, 'reviewed')}>Mark reviewed</button><button className="btn danger" onClick={() => void contribution(item.contribution_id, 'removed')}>Remove contribution</button></div>
      </article>)}
    </div>
    <div className="panel"><h2 className="section-title">Pending subjective reviews</h2>
      {data.pending_reviews.length === 0 ? <Empty label="No pending reviews." /> : data.pending_reviews.map(item => <article className="card" key={item.id} style={{ marginBottom: 12 }}>
        <p>{item.target_type} #{item.provider_id || item.model_id || item.offering_id} · {item.rating}/5 · {item.body}</p><p className="muted small">Subjective user experience; not a provider fact.</p>
        <div className="row"><button className="btn primary" onClick={() => void review(item.id, 'approved')}>Approve</button><button className="btn danger" onClick={() => void review(item.id, 'rejected')}>Reject</button></div>
      </article>)}
    </div>
    <div className="panel"><h2 className="section-title">Recent moderation decisions</h2>{actions.length === 0 ? <Empty label="No moderation actions yet." /> : <ul>{actions.map(a => <li key={a.id}>{a.action}: {a.decision} · moderator #{a.moderator_id} · {a.note || 'No note'}</li>)}</ul>}</div>
  </div>
}

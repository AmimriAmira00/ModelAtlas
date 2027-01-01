import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import type { Category, Model, Offering, Provider } from '../api/types'
import { BoolBadge, Empty, ErrorBox, Loading, Unknown, fmtPrice } from '../components/State'

export function DashboardPage() {
  const [cats, setCats] = useState<Category[]>([])
  const [providers, setProviders] = useState<Provider[]>([])
  const [models, setModels] = useState<Model[]>([])
  const [offerings, setOfferings] = useState<Offering[]>([])
  const [err, setErr] = useState('')
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    (async () => {
      try {
        const [c, p, m, o] = await Promise.all([
          api.categories(), api.providers({ page_size: 6 }), api.models({ page_size: 6 }), api.offerings({ page_size: 6, sort_by: 'id', sort_order: 'desc' })
        ])
        setCats(c.items); setProviders(p.items); setModels(m.items); setOfferings(o.items)
      } catch (e: any) { setErr(e.message || 'Failed to load dashboard.') }
      finally { setLoading(false) }
    })()
  }, [])

  if (loading) return <Loading label="Loading discovery dashboard…" />
  if (err) return <ErrorBox message={err} />

  return (
    <div>
      <div className="page-header">
        <div>
          <h1>Discovery dashboard</h1>
          <p className="muted">Find, compare and save AI APIs and local models for your project.</p>
          <p className="small"><Link to="/discover">Search by task</Link> or <Link to="/models">browse models</Link>. Sign in to save a shortlist and compare it against project requirements.</p>
        </div>
        <div className="row">
          <Link className="btn primary" to="/models">Browse models</Link>
          <Link className="btn" to="/providers">Browse providers</Link>
        </div>
      </div>

      <div className="grid cards" style={{ marginBottom: 24 }}>
        <div className="card"><div className="muted small">Categories</div><h2>{cats.length}</h2><p className="muted">Task areas tracked in the catalog.</p></div>
        <div className="card"><div className="muted small">Providers</div><h2>{providers.length}+</h2><p className="muted">API platforms and local runtimes.</p></div>
        <div className="card"><div className="muted small">Latest offerings</div><h2>{offerings.length}</h2><p className="muted">Recent model deployments to inspect.</p></div>
      </div>

      <h2 className="section-title">Categories</h2>
      <div className="meta" style={{ marginBottom: 20 }}>
        {cats.map(c => <Link key={c.slug} className="badge" to={`/models?category=${encodeURIComponent(c.slug)}`}>{c.name}</Link>)}
      </div>

      <h2 className="section-title">Recent offerings</h2>
      {offerings.length === 0 ? <Empty label="No offerings in the catalog yet." /> : (
        <div className="grid cards">
          {offerings.map(o => (
            <div className="card" key={o.id}>
              <h3><Link to={`/offerings/${o.id}`}>{o.model_name}</Link></h3>
              <p className="muted">{o.provider_name}{o.model_version ? ` · ${o.model_version}` : ''}</p>
              <div className="meta">
                <span className="badge">{o.deployment_type || 'deployment unknown'}</span>
                <span className="badge">Verification: {o.freshness||'unknown'}</span>
                <BoolBadge value={o.free_tier_available} trueLabel="Free tier" falseLabel="No free tier" />
                <BoolBadge value={o.tool_calling} trueLabel="Tool calling" falseLabel="No tool calling" />
              </div>
              <p className="small muted" style={{ marginTop: 10 }}>Input: <Unknown value={fmtPrice(o.input_price, o.currency, o.pricing_unit)} /> · Output: <Unknown value={fmtPrice(o.output_price, o.currency, o.pricing_unit)} /></p>
            </div>
          ))}
        </div>
      )}

      <h2 className="section-title">Providers</h2>
      <div className="grid cards">
        {providers.map(p => (
          <div className="card" key={p.id}>
            <h3><Link to={`/providers/${p.id}`}>{p.name}</Link></h3>
            <p className="muted">{p.description || 'No description provided.'}</p>
            <div className="meta"><span className="badge">{p.authentication_type || 'auth unknown'}</span></div>
          </div>
        ))}
      </div>
    </div>
  )
}

import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api } from '../api/client'
import type { Offering, Provider } from '../api/types'
import { BoolBadge, Empty, ErrorBox, Loading, Unknown, fmtDate, fmtPrice } from '../components/State'

export function ProviderDetailPage() {
  const { id } = useParams()
  const [provider, setProvider] = useState<Provider | null>(null)
  const [offerings, setOfferings] = useState<Offering[]>([])
  const [err, setErr] = useState(''); const [loading, setLoading] = useState(true)
  useEffect(() => { (async () => {
    try {
      const pid = Number(id)
      const [p, o] = await Promise.all([api.provider(pid), api.offerings({ provider_id: pid, page_size: 100 })])
      setProvider(p); setOfferings(o.items)
    } catch (e: any) { setErr(e.message) } finally { setLoading(false) }
  })() }, [id])
  if (loading) return <Loading />
  if (err) return <ErrorBox message={err} />
  if (!provider) return <Empty label="Provider not found." />
  return (
    <div>
      <div className="page-header"><div><h1>{provider.name}</h1><p className="muted">{provider.description || 'No description provided.'}</p></div>
        <div className="row">{provider.website_url && <a className="btn" href={provider.website_url} target="_blank" rel="noreferrer">Website</a>}{provider.documentation_url && <a className="btn" href={provider.documentation_url} target="_blank" rel="noreferrer">Official docs</a>}</div>
      </div>
      <div className="panel"><dl className="kv">
        <dt>Authentication</dt><dd><Unknown value={provider.authentication_type} /></dd>
        <dt>Signup</dt><dd>{provider.signup_url ? <a href={provider.signup_url} target="_blank" rel="noreferrer">{provider.signup_url}</a> : <span className="badge unknown">Unknown</span>}</dd>
        <dt>Updated</dt><dd>{fmtDate(provider.updated_at)}</dd>
      </dl></div>
      <h2 className="section-title">Offerings</h2>
      {offerings.length === 0 ? <Empty label="No offerings for this provider." /> : (
        <div className="table-wrap"><table><thead><tr><th>Model</th><th>Version</th><th>Deployment</th><th>Free tier</th><th>Input price</th><th>Context</th><th></th></tr></thead><tbody>
          {offerings.map(o => <tr key={o.id}><td><Link to={`/models/${o.model_id}`}>{o.model_name}</Link></td><td><Unknown value={o.model_version} /></td><td><Unknown value={o.deployment_type} /></td><td><BoolBadge value={o.free_tier_available} trueLabel="Free tier" falseLabel="No free tier" /></td><td><Unknown value={fmtPrice(o.input_price, o.currency, o.pricing_unit)} /></td><td><Unknown value={o.context_window} /></td><td><Link to={`/offerings/${o.id}`}>Details</Link></td></tr>)}
        </tbody></table></div>
      )}
      <h2 className="section-title">Source snapshots</h2>
      {!provider.snapshots?.length ? <p className="muted">No provenance snapshots recorded.</p> : <ul className="clean">{provider.snapshots.map(s => <li key={s.id}><strong>{s.verification_status || 'unknown'}</strong> — {s.source_name || 'Source'} {s.source_url && <a href={s.source_url} target="_blank" rel="noreferrer">(source)</a>} <span className="muted small">observed {fmtDate(s.observed_at)}</span></li>)}</ul>}
    </div>
  )
}
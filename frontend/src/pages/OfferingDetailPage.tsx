import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api } from '../api/client'
import type { Collection, Offering } from '../api/types'
import { BoolBadge, Empty, ErrorBox, Loading, Unknown, fmtDate, fmtPrice } from '../components/State'
import { useAuth } from '../auth/AuthContext'

export function OfferingDetailPage() {
  const { id } = useParams()
  const { user } = useAuth()
  const [offering, setOffering] = useState<Offering | null>(null)
  const [collections, setCollections] = useState<Collection[]>([])
  const [selectedCollection, setSelectedCollection] = useState('')
  const [msg, setMsg] = useState('')
  const [err, setErr] = useState(''); const [loading, setLoading] = useState(true)

  useEffect(() => { (async () => {
    try {
      const o = await api.offering(Number(id))
      setOffering(o)
      if (user) { const cols = await api.collections(); setCollections(cols); if (cols[0]) setSelectedCollection(String(cols[0].id)) }
    } catch (e: any) { setErr(e.message) } finally { setLoading(false) }
  })() }, [id, user])

  async function bookmark() {
    if (!offering) return
    setMsg(''); try { await api.addBookmark(offering.id); setMsg('Bookmarked.') } catch (e: any) { setMsg(e.message) }
  }
  async function addToCollection() {
    if (!offering || !selectedCollection) return
    setMsg(''); try { await api.addCollectionItem(Number(selectedCollection), offering.id); setMsg('Saved to collection.') } catch (e: any) { setMsg(e.message) }
  }

  if (loading) return <Loading />
  if (err) return <ErrorBox message={err} />
  if (!offering) return <Empty label="Offering not found." />
  return (
    <div>
      <div className="page-header"><div><h1>{offering.model_name}</h1><p className="muted">{offering.provider_name}{offering.model_version ? ` · ${offering.model_version}` : ''}</p></div>
        <div className="row">{offering.documentation_url && <a className="btn" href={offering.documentation_url} target="_blank" rel="noreferrer">Official docs</a>}</div>
      </div>

      {user && <div className="panel">
        <h2 style={{ marginTop: 0 }}>Save to workspace</h2>
        <div className="row">
          <button className="btn" onClick={() => void bookmark()}>Bookmark</button>
          <select style={{ maxWidth: 260 }} value={selectedCollection} onChange={e => setSelectedCollection(e.target.value)} aria-label="Collection">
            <option value="">Select collection…</option>
            {collections.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}
          </select>
          <button className="btn primary" onClick={() => void addToCollection()} disabled={!selectedCollection}>Add to collection</button>
          {msg && <span className="small muted">{msg}</span>}
        </div>
        {collections.length === 0 && <p className="small muted" style={{ marginTop: 8 }}>No collections yet. Create one in Collections.</p>}
      </div>}

      <div className="panel"><dl className="kv">
        <dt>Provider</dt><dd><Link to={`/providers/${offering.provider_id}`}>{offering.provider_name}</Link></dd>
        <dt>Model</dt><dd><Link to={`/models/${offering.model_id}`}>{offering.model_name}</Link></dd>
        <dt>Deployment</dt><dd><Unknown value={offering.deployment_type} /></dd>
        <dt>Availability</dt><dd><Unknown value={offering.availability_status} /></dd>
        <dt>Free tier</dt><dd><BoolBadge value={offering.free_tier_available} trueLabel={offering.free_tier_type || 'Free tier'} falseLabel="No free tier" /></dd>
        <dt>Free tier conditions</dt><dd><Unknown value={offering.free_tier_conditions} /></dd>
        <dt>Input price</dt><dd><Unknown value={fmtPrice(offering.input_price, offering.currency, offering.pricing_unit)} /></dd>
        <dt>Output price</dt><dd><Unknown value={fmtPrice(offering.output_price, offering.currency, offering.pricing_unit)} /></dd>
        <dt>Context window</dt><dd><Unknown value={offering.context_window} /></dd>
        <dt>Supported languages</dt><dd>{offering.supported_languages?.length ? offering.supported_languages.join(', ') : <span className="badge unknown">Unknown</span>}</dd>
        <dt>Tool calling</dt><dd><BoolBadge value={offering.tool_calling} /></dd>
        <dt>Structured output</dt><dd><BoolBadge value={offering.structured_output} /></dd>
        <dt>Rate limits</dt><dd>{offering.requests_per_minute || offering.tokens_per_minute ? `${offering.requests_per_minute ?? 'unknown'} RPM / ${offering.tokens_per_minute ?? 'unknown'} TPM` : <span className="badge unknown">Unknown</span>}</dd>
        <dt>Hardware requirements</dt><dd><Unknown value={offering.hardware_requirements} /></dd>
        <dt>Last verified</dt><dd>{fmtDate(offering.last_verified_at)} · {offering.freshness||'unknown'}</dd>
        <dt>API endpoint</dt><dd><Unknown value={offering.api_endpoint} /></dd>
      </dl></div>

      <h2 className="section-title">Source snapshots</h2>
      {!offering.snapshots?.length ? <p className="muted">No provenance snapshots recorded.</p> : <ul className="clean">{offering.snapshots.map(s => <li key={s.id}><strong>{s.verification_status || 'unknown'}</strong> — {s.source_name || 'Source'} {s.source_url && <a href={s.source_url} target="_blank" rel="noreferrer">(source)</a>} <span className="muted small">observed {fmtDate(s.observed_at)}</span>{s.notes ? <div className="small muted">{s.notes}</div> : null}</li>)}</ul>}
    </div>
  )
}

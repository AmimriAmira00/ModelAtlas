import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api } from '../api/client'
import type { Model, Offering } from '../api/types'
import { BoolBadge, Empty, ErrorBox, Loading, Unknown, fmtDate, fmtPrice } from '../components/State'
import { useAuth } from '../auth/AuthContext'

export function ModelDetailPage() {
  const { id } = useParams()
  const { user } = useAuth()
  const [model, setModel] = useState<Model | null>(null)
  const [offerings, setOfferings] = useState<Offering[]>([])
  const [compareIds, setCompareIds] = useState<number[]>([])
  const [err, setErr] = useState(''); const [loading, setLoading] = useState(true)
  const [saveMsg, setSaveMsg] = useState('')

  useEffect(() => { (async () => {
    try {
      const mid = Number(id)
      const [m, o] = await Promise.all([api.model(mid), api.offerings({ model_id: mid, page_size: 100 })])
      setModel(m); setOfferings(o.items)
    } catch (e: any) { setErr(e.message) } finally { setLoading(false) }
  })() }, [id])

  function toggleCompare(offeringId: number) {
    setCompareIds(ids => ids.includes(offeringId) ? ids.filter(x => x !== offeringId) : [...ids, offeringId].slice(-4))
  }

  async function quickBookmark(offeringId: number) {
    setSaveMsg('')
    try { await api.addBookmark(offeringId); setSaveMsg('Bookmarked.') }
    catch (e: any) { setSaveMsg(e.message) }
  }

  const compared = offerings.filter(o => compareIds.includes(o.id))
  if (loading) return <Loading />
  if (err) return <ErrorBox message={err} />
  if (!model) return <Empty label="Model not found." />

  return (
    <div>
      <div className="page-header"><div><h1>{model.name}</h1><p className="muted">{model.description || 'No description provided.'}</p></div></div>
      <div className="panel"><dl className="kv">
        <dt>Developer</dt><dd><Unknown value={model.developer} /></dd>
        <dt>Family</dt><dd><Unknown value={model.model_family} /></dd>
        <dt>License</dt><dd><Unknown value={model.license} /></dd>
        <dt>Open weight</dt><dd><BoolBadge value={model.is_open_weight} trueLabel="Open weight" falseLabel="Closed weight" /></dd>
        <dt>Modalities</dt><dd>{model.supported_modalities?.length ? model.supported_modalities.join(', ') : <span className="badge unknown">Unknown</span>}</dd>
        <dt>Capabilities</dt><dd>{model.capabilities?.length ? model.capabilities.join(', ') : <span className="badge unknown">Unknown</span>}</dd>
        <dt>Categories</dt><dd>{model.categories.length ? model.categories.join(', ') : <span className="badge unknown">Unknown</span>}</dd>
      </dl></div>

      <h2 className="section-title">Offerings (compare deployments)</h2>
      <p className="muted small">Select offerings to compare. Unknown values are shown explicitly.</p>
      {saveMsg && <p className="small muted">{saveMsg}</p>}
      {offerings.length === 0 ? <Empty label="No offerings found for this model." /> : (
        <div className="table-wrap"><table><thead><tr><th>Compare</th><th>Provider</th><th>Version</th><th>Deployment</th><th>Free tier</th><th>Input price</th><th>Output price</th><th>Context</th><th>Tool calling</th><th>Structured output</th><th></th></tr></thead><tbody>
          {offerings.map(o => <tr key={o.id}>
            <td><input type="checkbox" aria-label={`Compare ${o.provider_name}`} checked={compareIds.includes(o.id)} onChange={() => toggleCompare(o.id)} /></td>
            <td><Link to={`/providers/${o.provider_id}`}>{o.provider_name}</Link></td>
            <td><Unknown value={o.model_version} /></td>
            <td><Unknown value={o.deployment_type} /></td>
            <td><BoolBadge value={o.free_tier_available} trueLabel={o.free_tier_type || 'Free tier'} falseLabel="No free tier" /></td>
            <td><Unknown value={fmtPrice(o.input_price, o.currency, o.pricing_unit)} /></td>
            <td><Unknown value={fmtPrice(o.output_price, o.currency, o.pricing_unit)} /></td>
            <td><Unknown value={o.context_window} /></td>
            <td><BoolBadge value={o.tool_calling} /></td>
            <td><BoolBadge value={o.structured_output} /></td>
            <td className="row">
              <Link to={`/offerings/${o.id}`}>Details</Link>
              {user && <button className="btn" onClick={() => void quickBookmark(o.id)}>Bookmark</button>}
            </td>
          </tr>)}
        </tbody></table></div>
      )}

      {compared.length > 1 && <>
        <h2 className="section-title">Comparison</h2>
        <div className="table-wrap"><table><thead><tr><th>Field</th>{compared.map(o => <th key={o.id}>{o.provider_name}</th>)}</tr></thead><tbody>
          {[
            ['Version', (o: Offering) => o.model_version],
            ['Deployment', (o: Offering) => o.deployment_type],
            ['Free tier', (o: Offering) => o.free_tier_available === null || o.free_tier_available === undefined ? 'Unknown' : (o.free_tier_available ? (o.free_tier_type || 'yes') : 'no')],
            ['Input price', (o: Offering) => fmtPrice(o.input_price, o.currency, o.pricing_unit) || 'Unknown'],
            ['Output price', (o: Offering) => fmtPrice(o.output_price, o.currency, o.pricing_unit) || 'Unknown'],
            ['Context window', (o: Offering) => o.context_window?.toString() || 'Unknown'],
            ['Tool calling', (o: Offering) => o.tool_calling === null || o.tool_calling === undefined ? 'Unknown' : (o.tool_calling ? 'Yes' : 'No')],
            ['Structured output', (o: Offering) => o.structured_output === null || o.structured_output === undefined ? 'Unknown' : (o.structured_output ? 'Yes' : 'No')],
            ['Availability', (o: Offering) => o.availability_status || 'Unknown'],
            ['Verified', (o: Offering) => `${fmtDate(o.last_verified_at)} · ${o.freshness||'unknown'}`],
          ].map(([label, fn]) => <tr key={String(label)}><td>{label as string}</td>{compared.map(o => <td key={o.id}>{(fn as any)(o)}</td>)}</tr>)}
        </tbody></table></div>
      </>}

      <h2 className="section-title">Source snapshots</h2>
      {!model.snapshots?.length ? <p className="muted">No provenance snapshots recorded.</p> : <ul className="clean">{model.snapshots.map(s => <li key={s.id}><strong>{s.verification_status || 'unknown'}</strong> — {s.source_name || 'Source'} {s.source_url && <a href={s.source_url} target="_blank" rel="noreferrer">(source)</a>} <span className="muted small">observed {fmtDate(s.observed_at)}</span></li>)}</ul>}
    </div>
  )
}

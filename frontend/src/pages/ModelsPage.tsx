import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api } from '../api/client'
import type { Category, Model } from '../api/types'
import { BoolBadge, Empty, ErrorBox, Loading } from '../components/State'

export function ModelsPage() {
  const [sp, setSp] = useSearchParams()
  const [items, setItems] = useState<Model[]>([])
  const [categories, setCategories] = useState<Category[]>([])
  const [loading, setLoading] = useState(true)
  const [err, setErr] = useState('')
  const [q, setQ] = useState(sp.get('q') || '')
  const [category, setCategory] = useState(sp.get('category') || '')
  const [modality, setModality] = useState(sp.get('modality') || '')
  const [capability, setCapability] = useState(sp.get('capability') || '')
  const [openWeight, setOpenWeight] = useState(sp.get('open_weight') || '')

  useEffect(() => { api.categories().then(r => setCategories(r.items)).catch(() => {}) }, [])
  async function load() {
    setLoading(true); setErr('')
    try {
      const params: any = { q: q || undefined, category: category || undefined, modality: modality || undefined, capability: capability || undefined, page_size: 50 }
      if (openWeight === 'true') params.open_weight = true
      if (openWeight === 'false') params.open_weight = false
      const res = await api.models(params); setItems(res.items)
    } catch (e: any) { setErr(e.message) } finally { setLoading(false) }
  }
  useEffect(() => { setQ(sp.get('q') || ''); setCategory(sp.get('category') || ''); void load() /* eslint-disable-next-line */ }, [sp.toString()])

  function apply(e: React.FormEvent) {
    e.preventDefault()
    const next: any = {}
    if (q) next.q = q; if (category) next.category = category; if (modality) next.modality = modality; if (capability) next.capability = capability; if (openWeight) next.open_weight = openWeight
    setSp(next)
  }

  return (
    <div>
      <div className="page-header"><div><h1>Model directory</h1><p className="muted">Search and filter AI models by task, modality and openness.</p></div></div>
      <form className="panel filters" onSubmit={apply}>
        <div><label htmlFor="q">Search</label><input id="q" value={q} onChange={e => setQ(e.target.value)} placeholder="Model name, family, developer" /></div>
        <div><label htmlFor="category">Category</label><select id="category" value={category} onChange={e => setCategory(e.target.value)}><option value="">All</option>{categories.map(c => <option key={c.slug} value={c.slug}>{c.name}</option>)}</select></div>
        <div><label htmlFor="modality">Modality</label><input id="modality" value={modality} onChange={e => setModality(e.target.value)} placeholder="text, image, audio…" /></div>
        <div><label htmlFor="capability">Capability</label><input id="capability" value={capability} onChange={e => setCapability(e.target.value)} placeholder="coding, reasoning…" /></div>
        <div><label htmlFor="open">Open weight</label><select id="open" value={openWeight} onChange={e => setOpenWeight(e.target.value)}><option value="">Any</option><option value="true">Yes</option><option value="false">No</option></select></div>
        <div style={{ alignSelf: 'end' }}><button className="btn primary" type="submit">Apply filters</button></div>
      </form>
      {loading ? <Loading /> : err ? <ErrorBox message={err} /> : items.length === 0 ? <Empty label="No models match these filters." /> : (
        <div className="grid cards">{items.map(m => (
          <div className="card" key={m.id}>
            <h3><Link to={`/models/${m.id}`}>{m.name}</Link></h3>
            <p className="muted">{m.description || m.model_family || 'No description provided.'}</p>
            <div className="meta">
              {m.developer && <span className="badge">{m.developer}</span>}
              <BoolBadge value={m.is_open_weight} trueLabel="Open weight" falseLabel="Closed weight" />
              {(m.capabilities || []).slice(0, 4).map(c => <span key={c} className="badge">{c}</span>)}
            </div>
          </div>
        ))}</div>
      )}
    </div>
  )
}
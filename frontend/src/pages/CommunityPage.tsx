import { useEffect, useState } from 'react'
import { api } from '../api/client'
import type { Collection, CommunityComment, CommunityContribution, CommunityReview, PublicCollection } from '../api/types'
import { useAuth } from '../auth/AuthContext'
import { Empty, ErrorBox, Loading } from '../components/State'

const kinds = ['api_discovery', 'free_tier', 'local_model', 'integration_example', 'project_experience', 'catalog_correction']
const pretty = (value: string) => value.replace(/_/g, ' ')

export function CommunityPage() {
  const { user } = useAuth()
  const [items, setItems] = useState<CommunityContribution[]>([])
  const [mine, setMine] = useState<CommunityContribution[]>([])
  const [collections, setCollections] = useState<Collection[]>([])
  const [publicCollections, setPublicCollections] = useState<PublicCollection[]>([])
  const [comments, setComments] = useState<Record<number, CommunityComment[]>>({})
  const [revisions, setRevisions] = useState<Record<number, Array<{ revision_number: number; snapshot: Record<string, unknown>; reason?: string | null }>>>({})
  const [reviews, setReviews] = useState<Record<string, CommunityReview[]>>({})
  const [commentDraft, setCommentDraft] = useState<Record<number, string>>({})
  const [filter, setFilter] = useState({ q: '', provider_id: '', model_id: '', capability: '', category: '', deployment_type: '', tag: '', verification_status: '', published_after: '', published_before: '', popularity: false })
  const [err, setErr] = useState('')
  const [msg, setMsg] = useState('')
  const [loading, setLoading] = useState(true)
  const [kind, setKind] = useState('api_discovery')
  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [providerId, setProviderId] = useState('')
  const [modelId, setModelId] = useState('')
  const [offeringId, setOfferingId] = useState('')
  const [sourceUrl, setSourceUrl] = useState('')
  const [categories, setCategories] = useState('')
  const [tags, setTags] = useState('')
  const [instructions, setInstructions] = useState('')
  const [limitations, setLimitations] = useState('')
  const [observedAt, setObservedAt] = useState('')
  const [correctionField, setCorrectionField] = useState('')
  const [proposedCorrection, setProposedCorrection] = useState('')
  const [editing, setEditing] = useState<number | null>(null)
  const [reviewTarget, setReviewTarget] = useState({ target_type: 'model', target_id: '', rating: 5, body: '' })

  async function load() {
    setLoading(true); setErr('')
    try {
      const params: Record<string, string | number | boolean | undefined> = {
        ...filter,
        provider_id: filter.provider_id ? Number(filter.provider_id) : undefined,
        model_id: filter.model_id ? Number(filter.model_id) : undefined,
        verification_status: filter.verification_status || undefined,
        published_after: filter.published_after || undefined,
        published_before: filter.published_before || undefined,
      }
      const [feed, publicList] = await Promise.all([
        api.community(params), api.publicCollections(),
      ])
      setItems(feed.items); setPublicCollections(publicList.items)
      if (user) {
        const [own, cols] = await Promise.all([api.myContributions(), api.collections()])
        setMine(own); setCollections(cols)
      } else { setMine([]); setCollections([]) }
    } catch (e: any) { setErr(e.message) } finally { setLoading(false) }
  }
  useEffect(() => { void load() }, [user])

  async function submit(e: React.FormEvent) {
    e.preventDefault(); setErr(''); setMsg('')
    const body: Record<string, unknown> = {
      kind, title, description,
      provider_id: providerId ? Number(providerId) : null,
      model_id: modelId ? Number(modelId) : null,
      offering_id: offeringId ? Number(offeringId) : null,
      official_source_url: sourceUrl || null,
      category_slugs: categories.split(',').map(s => s.trim()).filter(Boolean),
      tags: tags.split(',').map(s => s.trim()).filter(Boolean),
      integration_instructions: instructions || null,
      observed_limitations: limitations || null,
      observed_at: observedAt || null,
      correction_field: kind === 'catalog_correction' ? correctionField : null,
      proposed_correction: kind === 'catalog_correction' ? proposedCorrection : null,
      revision_reason: editing ? 'Owner edit' : undefined,
    }
    try {
      if (editing) await api.updateContribution(editing, body)
      else await api.createContribution(body)
      setMsg('Submitted for moderator review. Community content is not treated as verified catalog fact.')
      setEditing(null); setTitle(''); setDescription(''); setInstructions(''); setLimitations('')
      setSourceUrl(''); setCategories(''); setTags(''); setObservedAt('')
      setProviderId(''); setModelId(''); setOfferingId(''); setCorrectionField(''); setProposedCorrection('')
      await load()
    } catch (e: any) { setErr(e.message) }
  }

  function editItem(item: CommunityContribution) {
    setEditing(item.id); setKind(item.kind); setTitle(item.title); setDescription(item.description)
    setProviderId(item.provider_id ? String(item.provider_id) : '')
    setModelId(item.model_id ? String(item.model_id) : '')
    setOfferingId(item.offering_id ? String(item.offering_id) : '')
    setSourceUrl(item.official_source_url || '')
    setCategories(item.category_slugs.join(', ')); setTags(item.tags.join(', '))
    setInstructions(item.integration_instructions || ''); setLimitations(item.observed_limitations || '')
    setObservedAt(item.observed_at || ''); setCorrectionField(item.correction_field || '')
    setProposedCorrection(item.proposed_correction || '')
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }

  async function toggleComments(item: CommunityContribution) {
    setErr('')
    if (comments[item.id]) { setComments(current => { const next = { ...current }; delete next[item.id]; return next }); return }
    try {
      const rows = await api.comments(item.id)
      setComments(current => ({ ...current, [item.id]: rows }))
    }
    catch (e: any) { setErr(e.message) }
  }

  async function comment(item: CommunityContribution) {
    const body = commentDraft[item.id]?.trim()
    if (!body) return
    try {
      await api.addComment(item.id, body)
      setCommentDraft(current => ({ ...current, [item.id]: '' }))
      setComments(current => ({ ...current, [item.id]: [...(current[item.id] || []), { id: Date.now(), owner_id: user?.id || 0, body, created_at: new Date().toISOString() }] }))
      await load()
    } catch (e: any) { setErr(e.message) }
  }

  async function showReviews(item: CommunityContribution) {
    const targetType = item.model_id ? 'model' : item.provider_id ? 'provider' : null
    const targetId = item.model_id || item.provider_id
    if (!targetType || !targetId) { setErr('This discovery is not linked to a model or provider to review.'); return }
    const key = `${targetType}-${targetId}`
    if (reviews[key]) { setReviews(current => { const next = { ...current }; delete next[key]; return next }); return }
    try {
      const rows = await api.reviews(targetType, targetId)
      setReviews(current => ({ ...current, [key]: rows }))
    }
    catch (e: any) { setErr(e.message) }
  }

  async function createReview(e: React.FormEvent) {
    e.preventDefault()
    try {
      await api.createReview({ ...reviewTarget, target_id: Number(reviewTarget.target_id) })
      setMsg('Review submitted for moderation. Reviews are subjective experience, not provider facts.')
      setReviewTarget(current => ({ ...current, body: '' }))
    } catch (e: any) { setErr(e.message) }
  }

  async function report(item: CommunityContribution) {
    const reason = window.prompt('Report reason: spam, inaccurate, stale, secret, abuse, other')
    if (!reason) return
    try {
      await api.reportContribution(item.id, reason, window.prompt('Optional details') || undefined)
      setMsg('Report sent to moderators.')
    } catch (e: any) { setErr(e.message) }
  }

  async function save(item: CommunityContribution) {
    const id = Number(window.prompt(`Save to which private collection? Enter an ID:\n${collections.map(c => `${c.id}: ${c.name}`).join('\n')}`))
    if (!id) return
    try { await api.saveDiscovery(id, item.id); setMsg('Saved to your private collection.') }
    catch (e: any) { setErr(e.message) }
  }

  async function vote(item: CommunityContribution, value: -1 | 1) {
    try { await api.voteContribution(item.id, value); await load() }
    catch (e: any) { setErr(e.message) }
  }

  async function deleteMine(item: CommunityContribution) {
    if (!window.confirm(`Remove "${item.title}"? Its revision history will remain available to moderators.`)) return
    try { await api.deleteContribution(item.id); setMsg('Contribution removed.'); await load() }
    catch (e: any) { setErr(e.message) }
  }
  async function loadRevisions(id: number) {
    if (revisions[id]) { setRevisions(current => { const next = { ...current }; delete next[id]; return next }); return }
    try {
      const rows = await api.contributionRevisions(id)
      setRevisions(current => ({ ...current, [id]: rows }))
    }
    catch (e: any) { setErr(e.message) }
  }

  return <div>
    <div className="page-header">
      <div><h1>Community knowledge</h1><p className="muted">Discover peer-submitted API notes, free tiers, local models, integrations, experiences and catalog corrections. Popularity is not a quality score.</p></div>
      {user?.role === 'admin' && <a className="btn" href="/community/moderation">Moderation dashboard</a>}
    </div>
    {err && <ErrorBox message={err} />}{msg && <div className="panel" role="status">{msg}</div>}

    {user && <div className="panel">
      <h2 className="section-title">{editing ? 'Edit contribution' : 'Share a discovery'}</h2>
      <p className="muted small">Submissions are private until approved. Do not submit credentials. User experiences and corrections remain community claims; approval never overwrites catalog facts.</p>
      <form onSubmit={submit}>
        <div className="form-grid">
          <div><label htmlFor="contrib-kind">Type</label><select id="contrib-kind" value={kind} onChange={e => setKind(e.target.value)}>{kinds.map(k => <option value={k} key={k}>{pretty(k)}</option>)}</select></div>
          <div><label htmlFor="contrib-title">Title</label><input id="contrib-title" required minLength={4} maxLength={180} value={title} onChange={e => setTitle(e.target.value)} /></div>
          <div><label htmlFor="contrib-provider">Provider ID (optional)</label><input id="contrib-provider" type="number" min={1} value={providerId} onChange={e => setProviderId(e.target.value)} /></div>
          <div><label htmlFor="contrib-model">Model ID (optional)</label><input id="contrib-model" type="number" min={1} value={modelId} onChange={e => setModelId(e.target.value)} /></div>
          <div><label htmlFor="contrib-offering">Offering ID (optional)</label><input id="contrib-offering" type="number" min={1} value={offeringId} onChange={e => setOfferingId(e.target.value)} /></div>
          <div><label htmlFor="contrib-url">Official source URL (optional)</label><input id="contrib-url" type="url" value={sourceUrl} onChange={e => setSourceUrl(e.target.value)} placeholder="https://…" /></div>
          <div><label htmlFor="contrib-categories">Catalog categories (comma-separated slugs)</label><input id="contrib-categories" value={categories} onChange={e => setCategories(e.target.value)} placeholder="large_language_models, coding" /></div>
          <div><label htmlFor="contrib-tags">Tags (comma-separated)</label><input id="contrib-tags" value={tags} onChange={e => setTags(e.target.value)} /></div>
          <div><label htmlFor="contrib-observed">Observation date</label><input id="contrib-observed" type="date" value={observedAt} onChange={e => setObservedAt(e.target.value)} /></div>
          {kind === 'catalog_correction' && <>
            <div><label htmlFor="correction-field">Correction field</label><input id="correction-field" required value={correctionField} onChange={e => setCorrectionField(e.target.value)} placeholder="price, free tier, capability…" /></div>
            <div><label htmlFor="correction-value">Proposed correction</label><input id="correction-value" required value={proposedCorrection} onChange={e => setProposedCorrection(e.target.value)} /></div>
          </>}
        </div>
        <label htmlFor="contrib-description">Description</label><textarea id="contrib-description" required minLength={10} maxLength={8000} rows={4} value={description} onChange={e => setDescription(e.target.value)} />
        <label htmlFor="contrib-instructions">Integration instructions (optional)</label><textarea id="contrib-instructions" maxLength={12000} rows={3} value={instructions} onChange={e => setInstructions(e.target.value)} />
        <label htmlFor="contrib-limitations">Observed limitations (optional)</label><textarea id="contrib-limitations" maxLength={5000} rows={2} value={limitations} onChange={e => setLimitations(e.target.value)} />
        <div className="row"><button className="btn primary" type="submit">{editing ? 'Save edit for review' : 'Submit for review'}</button>{editing && <button type="button" className="btn" onClick={() => setEditing(null)}>Cancel edit</button>}</div>
      </form>
      {mine.length > 0 && <details style={{ marginTop: 16 }}><summary>Your submissions and revisions</summary><ul>{mine.map(i => <li key={i.id}>
        {i.title} — {i.status} <button className="btn" onClick={() => editItem(i)}>Edit</button> <button className="btn danger" onClick={() => void deleteMine(i)}>Remove</button> <button className="btn" onClick={() => void loadRevisions(i.id)}>Revision history</button>
        {revisions[i.id]?.map(r => <pre key={r.revision_number} className="small">Revision {r.revision_number}: {r.reason || 'No reason'}{"\n"}{JSON.stringify(r.snapshot, null, 2)}</pre>)}
      </li>)}</ul></details>}
      <form onSubmit={createReview} style={{ borderTop: '1px solid var(--border)', marginTop: 18, paddingTop: 14 }}>
        <h3>Submit a subjective review</h3>
        <div className="form-grid">
          <div><label htmlFor="review-type">Review target</label><select id="review-type" value={reviewTarget.target_type} onChange={e => setReviewTarget(r => ({ ...r, target_type: e.target.value }))}><option value="model">Model</option><option value="provider">Provider</option><option value="offering">Offering</option></select></div>
          <div><label htmlFor="review-id">Catalog ID</label><input id="review-id" type="number" min={1} required value={reviewTarget.target_id} onChange={e => setReviewTarget(r => ({ ...r, target_id: e.target.value }))} /></div>
          <div><label htmlFor="review-rating">Rating (1–5)</label><input id="review-rating" type="number" min={1} max={5} value={reviewTarget.rating} onChange={e => setReviewTarget(r => ({ ...r, rating: Number(e.target.value) }))} /></div>
        </div>
        <label htmlFor="review-body">Your experience (moderated and labelled subjective)</label><textarea id="review-body" required minLength={10} value={reviewTarget.body} onChange={e => setReviewTarget(r => ({ ...r, body: e.target.value }))} />
        <button className="btn" type="submit">Submit review</button>
      </form>
    </div>}

    <div className="panel">
      <h2 className="section-title">Find community discoveries</h2>
      <div className="form-grid">
        <div><label htmlFor="community-q">Search text</label><input id="community-q" value={filter.q} onChange={e => setFilter(f => ({ ...f, q: e.target.value }))} /></div>
        <div><label htmlFor="community-provider">Provider ID</label><input id="community-provider" type="number" value={filter.provider_id} onChange={e => setFilter(f => ({ ...f, provider_id: e.target.value }))} /></div>
        <div><label htmlFor="community-model">Model ID</label><input id="community-model" type="number" value={filter.model_id} onChange={e => setFilter(f => ({ ...f, model_id: e.target.value }))} /></div>
        <div><label htmlFor="community-capability">Capability</label><input id="community-capability" value={filter.capability} onChange={e => setFilter(f => ({ ...f, capability: e.target.value }))} /></div>
        <div><label htmlFor="community-category">Category</label><input id="community-category" value={filter.category} onChange={e => setFilter(f => ({ ...f, category: e.target.value }))} /></div>
        <div><label htmlFor="community-deployment">Deployment</label><select id="community-deployment" value={filter.deployment_type} onChange={e => setFilter(f => ({ ...f, deployment_type: e.target.value }))}><option value="">Any</option><option value="cloud">Cloud</option><option value="local">Local</option><option value="hybrid">Hybrid</option></select></div>
        <div><label htmlFor="community-tag">Tag</label><input id="community-tag" value={filter.tag} onChange={e => setFilter(f => ({ ...f, tag: e.target.value }))} /></div>
        <div><label htmlFor="community-after">Published after</label><input id="community-after" type="date" value={filter.published_after} onChange={e => setFilter(f => ({ ...f, published_after: e.target.value }))} /></div>
        <div><label htmlFor="community-before">Published before</label><input id="community-before" type="date" value={filter.published_before} onChange={e => setFilter(f => ({ ...f, published_before: e.target.value }))} /></div>
        <div><label htmlFor="community-verification">Verification label</label><select id="community-verification" value={filter.verification_status} onChange={e => setFilter(f => ({ ...f, verification_status: e.target.value }))}><option value="">Any</option><option value="unverified">Unverified</option><option value="source_linked">Source linked (not fact-verified)</option><option value="disputed">Disputed</option><option value="stale">Stale</option></select></div>
        <label className="small"><input type="checkbox" checked={filter.popularity} onChange={e => setFilter(f => ({ ...f, popularity: e.target.checked }))} /> Sort by popularity (not quality)</label>
      </div>
      <button className="btn" onClick={() => void load()}>Search</button>
    </div>
    {loading ? <Loading /> : items.length === 0 ? <Empty label="No approved community contributions match these filters." /> : items.map(item => {
      const reviewKey = `${item.model_id ? 'model' : 'provider'}-${item.model_id || item.provider_id}`
      return <article className="panel" key={item.id}>
        <div className="row" style={{ justifyContent: 'space-between', flexWrap: 'wrap' }}>
          <h2 style={{ margin: 0 }}>{item.title}</h2><span className="badge">{pretty(item.kind)}</span>
        </div>
        <p className="small muted">{item.provider_name || 'Provider unknown'}{item.model_name ? ` · ${item.model_name}` : ''}{item.deployment_type ? ` · ${item.deployment_type}` : ''} · {item.verification_status.replace(/_/g, ' ')}</p>
        <p>{item.description}</p>
        {item.integration_instructions && <details><summary>Integration instructions</summary><p>{item.integration_instructions}</p></details>}
        {item.observed_limitations && <p><strong>Observed limitations:</strong> {item.observed_limitations}</p>}
        {item.proposed_correction && <p><strong>Correction proposal ({item.correction_field}):</strong> {item.proposed_correction} <span className="muted">— proposal only; catalog unchanged</span></p>}
        <p className="small muted">{item.tags.map(t => `#${t}`).join(' ')} · {item.fact_status_note}</p>
        {item.official_source_url && <p><a href={item.official_source_url} target="_blank" rel="noreferrer">Source link</a></p>}
        <p className="small muted">{item.popularity_note} Score {item.score}; up {item.upvotes} / down {item.downvotes}; {item.comment_count} comments.</p>
        <div className="row" style={{ flexWrap: 'wrap' }}>
          {user && <><button className="btn" onClick={() => void vote(item, 1)}>Upvote</button><button className="btn" onClick={() => void vote(item, -1)}>Downvote</button><button className="btn" onClick={() => void save(item)}>Save privately</button><button className="btn" onClick={() => void report(item)}>Report / stale info</button></>}
          <button className="btn" onClick={() => void toggleComments(item)}>Comments</button>
          {item.model_id || item.provider_id ? <button className="btn" onClick={() => void showReviews(item)}>Reviews</button> : null}
        </div>
        {comments[item.id] && <div style={{ marginTop: 12 }}><h3>Comments</h3>{comments[item.id].map(c => <p key={c.id}>{c.body}</p>)}{user && <div className="row"><input aria-label="Add comment" value={commentDraft[item.id] || ''} onChange={e => setCommentDraft(d => ({ ...d, [item.id]: e.target.value }))} /><button className="btn" onClick={() => void comment(item)}>Comment</button></div>}</div>}
        {reviews[reviewKey] && <div style={{ marginTop: 12 }}><h3>Subjective reviews</h3>{reviews[reviewKey].length === 0 ? <p>No approved reviews.</p> : reviews[reviewKey].map(r => <p key={r.id}>{'★'.repeat(r.rating)} — {r.body} <span className="muted">{r.note} Helpful: {r.helpful_count}</span>{user && <button className="btn" onClick={() => void api.markReviewHelpful(r.id).then(load).catch((e: any) => setErr(e.message))}>Helpful</button>}</p>)}</div>}
      </article>
    })}
    <div className="panel"><h2 className="section-title">Public collections</h2>{publicCollections.length ? publicCollections.map(c => <article className="card" key={c.id}><h3>{c.title}</h3><p>{c.public_description}</p><p className="small">{c.offerings.map(o => `${o.provider_name} / ${o.model_name}`).join(' · ')}</p></article>) : <Empty label="No published collections yet." />}</div>
  </div>
}

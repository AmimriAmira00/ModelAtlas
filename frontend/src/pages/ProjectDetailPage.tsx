import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api } from '../api/client'
import type { ImportResult, Project, ProjectProfile, Recommendation, RecommendationCandidate, RecommendationMode, Requirements, UsageAssumptions } from '../api/types'
import { Empty, ErrorBox, Loading, fmtDate, fmtPrice } from '../components/State'

const MODES: RecommendationMode[] = [
  'zero_api_budget', 'balanced', 'quality_first', 'speed_first',
  'privacy_first', 'local_only', 'hybrid', 'production_reliability',
]
const DEFAULT_USAGE: UsageAssumptions = {
  input_tokens_per_request: 1000, output_tokens_per_request: 500,
  requests_per_month: 10000, retry_rate: 0, infrastructure_cost_usd: 0,
}

function money(v?: number | null) {
  return v === null || v === undefined ? 'Unknown' : `$${v.toFixed(2)}`
}

export function ProjectDetailPage() {
  const { id } = useParams()
  const projectId = Number(id)
  const [project, setProject] = useState<Project | null>(null)
  const [profiles, setProfiles] = useState<ProjectProfile[]>([])
  const [recommendations, setRecommendations] = useState<Recommendation[]>([])
  const [imported, setImported] = useState<ImportResult | null>(null)
  const [activeRec, setActiveRec] = useState<Recommendation | null>(null)
  const [comparison, setComparison] = useState<RecommendationCandidate[]>([])
  const [selected, setSelected] = useState<number[]>([])
  const [err, setErr] = useState('')
  const [msg, setMsg] = useState('')
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState('')

  // Forms
  const [description, setDescription] = useState('')
  const [objectives, setObjectives] = useState('')
  const [deployment, setDeployment] = useState('')
  const [tasks, setTasks] = useState('')
  const [budget, setBudget] = useState('')
  const [privacy, setPrivacy] = useState('')
  const [mode, setMode] = useState<RecommendationMode>('balanced')
  const [usage, setUsage] = useState<UsageAssumptions>(DEFAULT_USAGE)
  const [answers, setAnswers] = useState<Record<string, string>>({})
  const [file, setFile] = useState<File | null>(null)
  const [manualText, setManualText] = useState('')
  const [useAiAssisted, setUseAiAssisted] = useState(false)
  const [consentExternal, setConsentExternal] = useState(false)
  const [aiProvider, setAiProvider] = useState<'ollama' | 'gemini'>('ollama')

  async function load() {
    setLoading(true); setErr('')
    try {
      const [p, profs, recs] = await Promise.all([
        api.project(projectId), api.profiles(projectId), api.recommendations(projectId),
      ])
      setProject(p); setDescription(p.description || ''); setProfiles(profs); setRecommendations(recs)
      setActiveRec(recs[0] || null)
    } catch (e: any) { setErr(e.message) } finally { setLoading(false) }
  }
  useEffect(() => { void load() }, [projectId])

  async function saveDescription(e: React.FormEvent) {
    e.preventDefault(); setErr(''); setMsg(''); setBusy('desc')
    try { setProject(await api.updateProject(projectId, { description })); setMsg('Project description updated.') }
    catch (e: any) { setErr(e.message) } finally { setBusy('') }
  }

  async function saveRequirements(e: React.FormEvent) {
    e.preventDefault(); setErr(''); setMsg(''); setBusy('req')
    try {
      const req: Requirements = {
        objectives: objectives || undefined,
        deployment_type: deployment || undefined,
        required_tasks: tasks ? tasks.split(',').map(s => s.trim()).filter(Boolean) : [],
        monthly_budget_usd: budget === '' ? undefined : Number(budget),
        data_may_leave_local: privacy === '' ? undefined : privacy === 'true',
      }
      await api.saveRequirements(projectId, req)
      setMsg('Structured requirements saved as a confirmed profile.')
      await load()
    } catch (e: any) { setErr(e.message) } finally { setBusy('') }
  }

  async function upload(e: React.FormEvent) {
    e.preventDefault(); setErr(''); setMsg(''); setBusy('upload')
    try {
      if (!file) return
      const res = await api.importDocument(projectId, file, {
        use_ai_assisted: useAiAssisted,
        consent_to_external: aiProvider === 'gemini' && consentExternal,
        ai_provider: useAiAssisted ? aiProvider : undefined,
      })
      setImported(res)
      setAnswers({})
      setMsg(`Imported ${res.filename || 'document'}. Confirm extracted requirements before recommending.`)
      await load()
    } catch (e: any) { setErr(e.message) } finally { setBusy('') }
  }

  async function analyzeManualText(e: React.FormEvent) {
    e.preventDefault(); setErr(''); setMsg(''); setBusy('manual')
    try {
      const res = await api.analyzeText(projectId, {
        description: manualText,
        use_ai_assisted: useAiAssisted,
        consent_to_external: aiProvider === 'gemini' && consentExternal,
        ai_provider: useAiAssisted ? aiProvider : undefined,
      })
      setImported(res)
      setAnswers({})
      setMsg('Manual description analyzed. Review the extracted evidence and confirm the profile.')
      await load()
    } catch (e: any) { setErr(e.message) } finally { setBusy('') }
  }

  async function confirmDraft(profile: ProjectProfile) {
    setErr(''); setMsg(''); setBusy('confirm')
    try {
      const parsed: Record<string, unknown> = {}
      for (const [field, raw] of Object.entries(answers)) {
        if (raw === '') continue
        if (['monthly_budget_usd', 'expected_request_volume'].includes(field)) parsed[field] = Number(raw)
        else if (['data_may_leave_local', 'zero_api_budget'].includes(field)) parsed[field] = raw === 'true'
        else if (field === 'contradiction') continue
        else parsed[field] = raw
      }
      await api.confirmProfile(projectId, profile.id, { answers: parsed, confirm: true })
      setMsg('Requirements confirmed. You can now generate recommendations.')
      setImported(null); await load()
    } catch (e: any) { setErr(e.message) } finally { setBusy('') }
  }

  async function runRecommendation() {
    setErr(''); setMsg(''); setBusy('rec')
    try {
      const rec = await api.createRecommendation(projectId, { mode, usage })
      setActiveRec(rec); setSelected([]); setComparison([])
      setMsg('Recommendation generated and saved.')
      await load()
    } catch (e: any) { setErr(e.message) } finally { setBusy('') }
  }

  async function compare() {
    if (!activeRec || selected.length < 2) return
    setErr(''); setBusy('compare')
    try {
      const res = await api.compareRecommendation(projectId, activeRec.id, selected)
      setComparison(res.comparison)
    } catch (e: any) { setErr(e.message) } finally { setBusy('') }
  }

  const draft = imported?.profile ?? profiles.find(p => !p.confirmed) ?? null
  const confirmed = profiles.find(p => p.confirmed) ?? null

  if (loading) return <Loading />
  if (!project) return <ErrorBox message={err || 'Project not found.'} />

  return (
    <div>
      <div className="page-header">
        <div>
          <h1>{project.name}</h1>
          <p className="muted">{project.status} · Created {fmtDate(project.created_at)} · Private to your account</p>
        </div>
        <Link to="/projects">Back to projects</Link>
      </div>
      {err && <ErrorBox message={err} />}
      {msg && <div className="panel" role="status">{msg}</div>}

      <div className="panel">
        <h2 className="section-title">Project description</h2>
        <form onSubmit={saveDescription}>
          <label htmlFor="proj-desc">Editable description</label>
          <textarea id="proj-desc" rows={3} value={description} onChange={e => setDescription(e.target.value)} />
          <button className="btn" type="submit" disabled={busy === 'desc'}>Save description</button>
        </form>
      </div>

      <div className="grid two">
        <div className="panel">
          <h2 className="section-title">Import README or plain text</h2>
          <p className="muted small">Allowed: .md, .markdown, .txt (max 512 KB). Uploaded text is untrusted and never executed.</p>
          <form onSubmit={upload}>
            <label htmlFor="readme-file">Document</label>
            <input id="readme-file" type="file" accept=".md,.markdown,.txt,text/plain,text/markdown" onChange={e => setFile(e.target.files?.[0] || null)} />
            <button className="btn primary" type="submit" disabled={!file || busy === 'upload'}>{busy === 'upload' ? 'Analyzing…' : 'Analyze document'}</button>
          </form>
        </div>
        <div className="panel">
          <h2 className="section-title">Analyze a manual description</h2>
          <form onSubmit={analyzeManualText}>
            <label htmlFor="manual-text">Project description or requirements</label>
            <textarea id="manual-text" rows={6} required maxLength={100000} value={manualText} onChange={e => setManualText(e.target.value)} placeholder="Describe your project, AI tasks, privacy needs, budget, deployment, hardware, and expected usage…" />
            <button className="btn primary" type="submit" disabled={!manualText.trim() || busy === 'manual'}>{busy === 'manual' ? 'Analyzing…' : 'Analyze description'}</button>
          </form>
        </div>
        <div className="panel">
          <h2 className="section-title">Structured requirements</h2>
          <form onSubmit={saveRequirements}>
            <div className="form-grid">
              <div><label htmlFor="req-obj">Objective</label><input id="req-obj" value={objectives} onChange={e => setObjectives(e.target.value)} /></div>
              <div><label htmlFor="req-dep">Deployment (cloud/local/hybrid/offline)</label><input id="req-dep" value={deployment} onChange={e => setDeployment(e.target.value)} /></div>
              <div><label htmlFor="req-tasks">AI tasks (comma-separated)</label><input id="req-tasks" value={tasks} onChange={e => setTasks(e.target.value)} placeholder="large_language_models, embeddings" /></div>
              <div><label htmlFor="req-budget">Monthly API budget (USD)</label><input id="req-budget" type="number" min="0" step="0.01" value={budget} onChange={e => setBudget(e.target.value)} /></div>
              <div>
                <label htmlFor="req-privacy">May user data leave local environment?</label>
                <select id="req-privacy" value={privacy} onChange={e => setPrivacy(e.target.value)}>
                  <option value="">Unknown</option><option value="false">No</option><option value="true">Yes</option>
                </select>
              </div>
            </div>
            <button className="btn" type="submit" disabled={busy === 'req'}>Save confirmed requirements</button>
          </form>
        </div>
      </div>
      <div className="panel">
        <h2 className="section-title">Optional AI-assisted extraction</h2>
        <p className="muted small">Deterministic extraction works without an LLM. AI assistance is optional and depends on deployment configuration.</p>
        <div className="form-grid">
          <label className="small"><input type="checkbox" checked={useAiAssisted} onChange={e => setUseAiAssisted(e.target.checked)} /> Use AI-assisted extraction</label>
          {useAiAssisted && (
            <div>
              <label htmlFor="ai-provider">Adapter</label>
              <select id="ai-provider" value={aiProvider} onChange={e => setAiProvider(e.target.value as 'ollama' | 'gemini')}>
                <option value="ollama">Local Ollama</option><option value="gemini">External Gemini</option>
              </select>
            </div>
          )}
          {useAiAssisted && aiProvider === 'gemini' && (
            <label className="small"><input type="checkbox" checked={consentExternal} onChange={e => setConsentExternal(e.target.checked)} /> I consent to sending the redacted project text to the configured external Gemini service.</label>
          )}
        </div>
      </div>

      {imported && (
        <div className="panel">
          <h2 className="section-title">Extracted requirements — review and confirm</h2>
          <p className="muted small">Explicit statements are distinguished from inferences; each item keeps its line and section.</p>
          {imported.warnings.length > 0 && <ul className="small">{imported.warnings.map((w, i) => <li key={i}>{w}</li>)}</ul>}
          {imported.missing.length > 0 && <p className="small">Missing: {imported.missing.join(', ')}</p>}
          {imported.contradictions.length > 0 && <ul className="small">{imported.contradictions.map((c, i) => <li key={i}>{c}</li>)}</ul>}
          <h3>Evidence locations</h3>
          <div className="table-wrap"><table><thead><tr><th>Field</th><th>Origin</th><th>Line</th><th>Section</th><th>Snippet</th></tr></thead><tbody>
            {imported.evidence.map((ev, i) => <tr key={i}><td>{ev.field}</td><td><span className="badge">{ev.origin}</span></td><td>{ev.line}</td><td>{ev.section || '—'}</td><td>{ev.snippet}</td></tr>)}
          </tbody></table></div>
          <h3>Clarifying questions</h3>
          {imported.clarifications.map(q => (
            <div key={q.field + q.question} style={{ marginBottom: 12 }}>
              <label htmlFor={`ans-${q.field}`}>{q.question} <span className="muted small">({q.severity}: {q.reason})</span></label>
              <input id={`ans-${q.field}`} list={`opts-${q.field}`} value={answers[q.field] || ''} onChange={e => setAnswers(a => ({ ...a, [q.field]: e.target.value }))} />
              <datalist id={`opts-${q.field}`}>{q.suggested_options.map(o => <option key={o} value={o} />)}</datalist>
            </div>
          ))}
          <button className="btn primary" disabled={busy === 'confirm'} onClick={() => void confirmDraft(imported.profile)}>Confirm edited requirements</button>
        </div>
      )}

      {!imported && draft && (
        <div className="panel">
          <h2 className="section-title">Pending draft profile v{draft.version}</h2>
          <p className="muted small">Confirm requirements before generating recommendations.</p>
          {draft.clarifications.map(q => (
            <div key={q.field + q.question} style={{ marginBottom: 10 }}>
              <label htmlFor={`draft-${q.field}`}>{q.question}</label>
              <input id={`draft-${q.field}`} value={answers[q.field] || ''} onChange={e => setAnswers(a => ({ ...a, [q.field]: e.target.value }))} />
            </div>
          ))}
          <button className="btn" disabled={busy === 'confirm'} onClick={() => void confirmDraft(draft)}>Confirm draft</button>
        </div>
      )}

      <div className="panel">
        <h2 className="section-title">Generate recommendation</h2>
        <p className="muted small">
          {confirmed ? `Uses confirmed profile v${confirmed.version}.` : 'Save or confirm requirements first.'}
          {' '}Hard constraints are applied before weighted scoring; missing measurements are never fabricated.
        </p>
        <div className="form-grid">
          <div>
            <label htmlFor="rec-mode">Mode</label>
            <select id="rec-mode" value={mode} onChange={e => setMode(e.target.value as RecommendationMode)}>
              {MODES.map(m => <option key={m} value={m}>{m.replace(/_/g, ' ')}</option>)}
            </select>
          </div>
          <div><label htmlFor="usage-req">Requests / month</label><input id="usage-req" type="number" min={1} value={usage.requests_per_month} onChange={e => setUsage(u => ({ ...u, requests_per_month: Number(e.target.value) }))} /></div>
          <div><label htmlFor="usage-in">Input tokens / request</label><input id="usage-in" type="number" min={1} value={usage.input_tokens_per_request} onChange={e => setUsage(u => ({ ...u, input_tokens_per_request: Number(e.target.value) }))} /></div>
          <div><label htmlFor="usage-out">Output tokens / request</label><input id="usage-out" type="number" min={0} value={usage.output_tokens_per_request} onChange={e => setUsage(u => ({ ...u, output_tokens_per_request: Number(e.target.value) }))} /></div>
          <div><label htmlFor="usage-retry">Retry rate (0–1)</label><input id="usage-retry" type="number" min={0} max={1} step={0.05} value={usage.retry_rate} onChange={e => setUsage(u => ({ ...u, retry_rate: Number(e.target.value) }))} /></div>
          <div><label htmlFor="usage-infra">Infrastructure USD / month</label><input id="usage-infra" type="number" min={0} step={1} value={usage.infrastructure_cost_usd} onChange={e => setUsage(u => ({ ...u, infrastructure_cost_usd: Number(e.target.value) }))} /></div>
        </div>
        <button className="btn primary" type="button" disabled={!confirmed || busy === 'rec'} onClick={() => void runRecommendation()}>{busy === 'rec' ? 'Scoring…' : 'Generate recommendation'}</button>
      </div>

      {recommendations.length > 0 && (
        <div className="panel">
          <h2 className="section-title">Previous analyses</h2>
          <div className="row" style={{ flexWrap: 'wrap' }}>
            {recommendations.map(r => (
              <button key={r.id} className={`btn ${activeRec?.id === r.id ? 'primary' : ''}`} onClick={() => { setActiveRec(r); setComparison([]); setSelected([]) }}>
                #{r.id} · {r.mode.replace(/_/g, ' ')} · {fmtDate(r.created_at)}
              </button>
            ))}
          </div>
        </div>
      )}

      {activeRec && (
        <>
          <div className="panel">
            <h2 className="section-title">Recommendation #{activeRec.id} — {activeRec.mode.replace(/_/g, ' ')}</h2>
            <p className="small muted">
              Scoring version {activeRec.scoring_version} · Catalog snapshot {activeRec.catalog_snapshot.content_sha256.slice(0, 12)} ·
              {' '}Evaluated {activeRec.summary.evaluated}: {activeRec.summary.included} compatible, {activeRec.summary.excluded} excluded.
            </p>
            {activeRec.summary.unknown_critical_constraints.length > 0 && (
              <p className="small">Confirm unknown critical constraints: {activeRec.summary.unknown_critical_constraints.join(', ')}</p>
            )}
            <h3>Minimal validation plan</h3>
            <ol className="small">{activeRec.summary.validation_plan.map((step, i) => <li key={i}>{step}</li>)}</ol>
          </div>

          <div className="panel">
            <h2 className="section-title">Recommended offerings</h2>
            {activeRec.candidates.length === 0 ? <Empty label="No compatible offerings under the selected hard constraints." /> : (
              <>
                <div className="row"><button className="btn" disabled={selected.length < 2 || busy === 'compare'} onClick={() => void compare()}>Compare selected ({selected.length})</button></div>
                {activeRec.candidates.map(c => (
                  <article className="card" key={c.id} style={{ marginTop: 12 }}>
                    <div className="row" style={{ justifyContent: 'space-between', flexWrap: 'wrap' }}>
                      <h3 style={{ margin: 0 }}>#{c.rank} {c.provider} — {c.model}</h3>
                      <div className="row">
                        <label className="small"><input type="checkbox" checked={selected.includes(c.offering_id)} onChange={e => setSelected(s => e.target.checked ? [...s, c.offering_id] : s.filter(x => x !== c.offering_id))} /> Compare</label>
                        <span className="badge">Score {c.score?.toFixed(3) ?? 'Unknown'}</span>
                        <span className="badge">{c.deployment_type || 'Unknown'}</span>
                      </div>
                    </div>
                    <p>{c.explanation}</p>
                    <p className="small">
                      Evidence coverage: {c.evidence_coverage ? `${Math.round(c.evidence_coverage.ratio * 100)}% (${c.evidence_coverage.uncertainty} uncertainty)` : 'Unknown'} ·
                      {' '}Estimated monthly cost: {money(c.cost_estimate?.estimated_monthly_cost_usd)} ({c.cost_estimate?.uncertainty || 'unknown'}) ·
                      {' '}Pricing: in {fmtPrice(c.pricing?.input_price_per_million as number, 'USD', '1M tokens') || 'Unknown'}, out {fmtPrice(c.pricing?.output_price_per_million as number, 'USD', '1M tokens') || 'Unknown'}
                    </p>
                    {c.criteria_scores && <p className="small muted">Criteria: {Object.entries(c.criteria_scores).map(([k, v]) => `${k}=${v ?? 'unknown'}`).join(' · ')}</p>}
                    {c.advantages.length > 0 && <p className="small">Advantages: {c.advantages.join(' ')}</p>}
                    {c.limitations.length > 0 && <p className="small muted">Limitations: {c.limitations.join(' ')}</p>}
                    {c.alternatives && (
                      <p className="small">
                        Cheaper alternatives: {c.alternatives.cheaper_replacements.length ? c.alternatives.cheaper_replacements.join(', ') : 'None known'} ·
                        {' '}Local alternatives: {c.alternatives.local_alternatives.length ? c.alternatives.local_alternatives.join(', ') : 'None known'}
                      </p>
                    )}
                    <div className="row small">
                      <Link to={`/offerings/${c.offering_id}`}>Offering details</Link>
                      {c.documentation_url && <a href={c.documentation_url} target="_blank" rel="noreferrer">Official docs</a>}
                    </div>
                  </article>
                ))}
              </>
            )}
          </div>

          {comparison.length > 0 && (
            <div className="panel">
              <h2 className="section-title">Side-by-side comparison</h2>
              <div className="table-wrap"><table><thead><tr><th>Offering</th><th>Score</th><th>Coverage</th><th>Est. monthly cost</th><th>Deployment</th><th>Trade-offs</th></tr></thead><tbody>
                {comparison.map(c => <tr key={c.offering_id}>
                  <td>{c.provider} / {c.model}</td>
                  <td>{c.score?.toFixed(3) ?? 'Unknown'}</td>
                  <td>{c.evidence_coverage ? `${Math.round(c.evidence_coverage.ratio * 100)}%` : 'Unknown'}</td>
                  <td>{money(c.cost_estimate?.estimated_monthly_cost_usd)}</td>
                  <td>{c.deployment_type || 'Unknown'}</td>
                  <td>{c.limitations.join(' ')}</td>
                </tr>)}
              </tbody></table></div>
            </div>
          )}

          <div className="panel">
            <h2 className="section-title">Why other models were excluded</h2>
            {activeRec.excluded.length === 0 ? <Empty label="No offerings were excluded." /> : (
              <ul className="small">{activeRec.excluded.map(c => <li key={c.id}><strong>{c.provider} / {c.model}</strong>: {c.exclusion_reasons.join(' ')}</li>)}</ul>
            )}
          </div>
        </>
      )}
    </div>
  )
}

import { useEffect, useState } from 'react'
import { api } from '../api/client'
import type { BenchmarkDefinition, BenchmarkRun } from '../api/types'
import { Empty, ErrorBox, Loading } from '../components/State'

const taskMethods: Record<string, string> = {
  text_classification: 'classification',
  structured_json_extraction: 'structured_json',
  information_extraction: 'information_extraction',
  coding_correctness: 'safe_code_checks',
}
const defaultModels = JSON.stringify([{
  provider: 'mock', model: 'mock-echo', parameters: { temperature: 0, max_output_tokens: 128 },
}], null, 2)
const defaultCases = JSON.stringify([
  { input: 'sample input', expected_output: 'sample input', evaluation_config: {} },
], null, 2)

function metricText(value: unknown, digits = 3) {
  return typeof value === 'number' ? value.toFixed(digits) : 'Unknown'
}

export function BenchmarkPage() {
  const [definitions, setDefinitions] = useState<BenchmarkDefinition[]>([])
  const [selected, setSelected] = useState<BenchmarkDefinition | null>(null)
  const [runs, setRuns] = useState<BenchmarkRun[]>([])
  const [activeRun, setActiveRun] = useState<any>(null)
  const [estimate, setEstimate] = useState<any>(null)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const [loading, setLoading] = useState(true)
  const [task, setTask] = useState('text_classification')
  const [modelsText, setModelsText] = useState(defaultModels)
  const [casesText, setCasesText] = useState(defaultCases)
  const [name, setName] = useState('')
  const [datasetName, setDatasetName] = useState('my-test-set')
  const [datasetVersion, setDatasetVersion] = useState('v1')
  const [prompt, setPrompt] = useState('Answer the task for this input. Input: {{input}}')
  const [repetitions, setRepetitions] = useState(1)
  const [maxBudget, setMaxBudget] = useState(0.25)
  const [maxTokens, setMaxTokens] = useState(10000)
  const [maxRequests, setMaxRequests] = useState(20)
  const [busy, setBusy] = useState(false)

  async function refreshDefinitions(selectId?: number) {
    setError('')
    const rows = await api.benchmarks()
    setDefinitions(rows)
    const id = selectId ?? selected?.id ?? rows[0]?.id
    if (id) {
      const [definition, history] = await Promise.all([api.benchmark(id), api.benchmarkRuns(id)])
      setSelected(definition); setRuns(history)
      if (!activeRun && history[0]) await loadRun(history[0].id)
    } else { setSelected(null); setRuns([]); setActiveRun(null) }
  }

  async function load() {
    setLoading(true); setError('')
    try { await refreshDefinitions() }
    catch (e: any) { setError(e.message) } finally { setLoading(false) }
  }
  useEffect(() => { void load() }, [])

  async function loadRun(id: number) {
    try { setActiveRun(await api.benchmarkRun(id)) }
    catch (e: any) { setError(e.message) }
  }

  useEffect(() => {
    if (!activeRun || !['queued', 'running'].includes(activeRun.status)) return
    const timer = window.setInterval(() => { void loadRun(activeRun.id) }, 2500)
    return () => window.clearInterval(timer)
  }, [activeRun?.id, activeRun?.status])

  async function create(e: React.FormEvent) {
    e.preventDefault(); setBusy(true); setError(''); setMessage('')
    try {
      const models = JSON.parse(modelsText)
      const cases = JSON.parse(casesText)
      const row = await api.createBenchmark({
        name, task_category: task, dataset_name: datasetName, dataset_version: datasetVersion,
        evaluation_method: taskMethods[task], prompt_template: prompt, models, cases,
        repetitions, max_execution_budget_usd: maxBudget, max_total_tokens: maxTokens,
        max_requests: maxRequests,
      })
      setMessage('Benchmark definition saved. Its dataset and prompts are private to your account.')
      setName('')
      await refreshDefinitions(row.id)
    } catch (e: any) { setError(e instanceof SyntaxError ? 'Models and test cases must be valid JSON.' : e.message) }
    finally { setBusy(false) }
  }

  async function run() {
    if (!selected) return
    setError(''); setMessage('')
    try {
      const quote = await api.estimateBenchmark(selected.id)
      setEstimate(quote)
      if (!quote.execution_allowed) {
        setError(quote.cost_known ? 'Preflight blocked this run because a request, token or budget limit would be exceeded.' : 'Execution blocked: external provider prices are unknown. Configure server-side input/output prices before running.')
        return
      }
      const confirm = window.confirm(
        `Queue ${quote.requests} requests; up to ${quote.estimated_tokens} tokens; estimated provider cost $${quote.estimated_cost_usd.toFixed(4)}. Maximum spend $${quote.budget_usd}. ${quote.note}\n\nProceed?`,
      )
      if (!confirm) return
      const queued = await api.startBenchmark(selected.id, { confirm_execution_and_budget: true, use_cached_result: true })
      setMessage(queued.cached ? 'Using an identical completed run from cache.' : `Run #${queued.id} queued. Start the worker with: ${queued.worker_command}`)
      if (queued.cached) await loadRun(queued.id)
      await refreshDefinitions(selected.id)
    } catch (e: any) { setError(e.message) }
  }

  async function cancel() {
    if (!activeRun) return
    try { await api.cancelBenchmarkRun(activeRun.id); await loadRun(activeRun.id) }
    catch (e: any) { setError(e.message) }
  }

  async function publish() {
    if (!activeRun) return
    try {
      const result = await api.publishBenchmarkSummary(activeRun.id)
      setMessage(`Sanitized summary submitted to the community for moderation (#${result.contribution_id}).`)
    } catch (e: any) { setError(e.message) }
  }

  if (loading) return <Loading />
  return <div>
    <div className="page-header"><div><h1>AI Benchmark Laboratory</h1><p className="muted">Reproducible, private experiments. Test code is never executed. Provider credentials are configured server-side only.</p></div><button className="btn" onClick={() => void load()}>Refresh</button></div>
    {error && <ErrorBox message={error} />}{message && <div className="panel" role="status">{message}</div>}
    <div className="panel">
      <h2 className="section-title">Create benchmark</h2>
      <p className="small muted">Use JSON for model configurations and test cases. Mock is deterministic and safe for development. External providers require server environment credentials, known token prices and confirmation for every run.</p>
      <form onSubmit={create}>
        <div className="form-grid">
          <div><label htmlFor="bench-name">Benchmark name</label><input id="bench-name" required minLength={3} maxLength={160} value={name} onChange={e => setName(e.target.value)} /></div>
          <div><label htmlFor="bench-task">Task category</label><select id="bench-task" value={task} onChange={e => setTask(e.target.value)}>{Object.keys(taskMethods).map(t => <option value={t} key={t}>{t.replace(/_/g, ' ')}</option>)}</select></div>
          <div><label htmlFor="dataset-name">Dataset name</label><input id="dataset-name" required value={datasetName} onChange={e => setDatasetName(e.target.value)} /></div>
          <div><label htmlFor="dataset-version">Dataset version</label><input id="dataset-version" required value={datasetVersion} onChange={e => setDatasetVersion(e.target.value)} /></div>
          <div><label htmlFor="repetitions">Repetitions</label><input id="repetitions" type="number" min={1} max={10} value={repetitions} onChange={e => setRepetitions(Number(e.target.value))} /></div>
          <div><label htmlFor="max-budget">Maximum provider budget (USD)</label><input id="max-budget" type="number" min={0.001} step={0.001} value={maxBudget} onChange={e => setMaxBudget(Number(e.target.value))} /></div>
          <div><label htmlFor="max-tokens">Maximum total tokens</label><input id="max-tokens" type="number" min={100} value={maxTokens} onChange={e => setMaxTokens(Number(e.target.value))} /></div>
          <div><label htmlFor="max-requests">Maximum requests</label><input id="max-requests" type="number" min={1} value={maxRequests} onChange={e => setMaxRequests(Number(e.target.value))} /></div>
        </div>
        <label htmlFor="prompt-template">Prompt template (use {'{{input}}'}; expected outputs are never sent)</label>
        <textarea id="prompt-template" rows={3} value={prompt} onChange={e => setPrompt(e.target.value)} />
        <div className="grid two">
          <div><label htmlFor="model-json">Selected models (JSON)</label><textarea id="model-json" rows={12} value={modelsText} onChange={e => setModelsText(e.target.value)} /></div>
          <div><label htmlFor="cases-json">Test cases (JSON)</label><textarea id="cases-json" rows={12} value={casesText} onChange={e => setCasesText(e.target.value)} /></div>
        </div>
        <p className="small muted">Coding correctness uses exact-text/substring checks only. No generated code is compiled, imported, evaluated or executed.</p>
        <button className="btn primary" type="submit" disabled={busy}>{busy ? 'Saving…' : 'Save benchmark definition'}</button>
      </form>
    </div>

    <div className="grid two">
      <div className="panel">
        <h2 className="section-title">Your benchmarks</h2>
        {definitions.length === 0 ? <Empty label="No benchmark definitions yet." /> : definitions.map(def => <button key={def.id} className={`btn ${selected?.id === def.id ? 'primary' : ''}`} style={{ display: 'block', marginBottom: 8 }} onClick={() => { setActiveRun(null); void refreshDefinitions(def.id) }}>{def.name} · {def.task_category.replace(/_/g, ' ')}</button>)}
      </div>
      {selected && <div className="panel">
        <h2 className="section-title">{selected.name}</h2>
        <p>{selected.task_category.replace(/_/g, ' ')} · dataset {selected.dataset_name} {selected.dataset_version} · evaluator {selected.evaluation_method} · {selected.cases?.length || 0} cases · {selected.repetitions} repetitions</p>
        <p className="small muted">Maximum budget ${selected.max_execution_budget_usd}; max {selected.max_requests} requests / {selected.max_total_tokens.toLocaleString()} tokens.</p>
        <div className="row"><button className="btn primary" onClick={() => void run()}>Estimate, confirm and queue run</button>{activeRun && ['queued', 'running'].includes(activeRun.status) && <button className="btn danger" onClick={() => void cancel()}>Cancel run</button>}</div>
        {estimate && <p className="small">Latest preflight: {estimate.requests} requests · {estimate.estimated_tokens} token estimate · {estimate.cost_known ? `$${estimate.estimated_cost_usd.toFixed(4)}` : 'Cost unknown'} · {estimate.note}</p>}
      </div>}
    </div>

    {selected && <div className="panel"><h2 className="section-title">Historical runs</h2>
      {runs.length === 0 ? <Empty label="No runs yet." /> : <div className="row" style={{ flexWrap: 'wrap' }}>{runs.map(r => <button className={`btn ${activeRun?.id === r.id ? 'primary' : ''}`} key={r.id} onClick={() => void loadRun(r.id)}>Run #{r.id} · {r.status} · {r.completed_cases}/{r.total_cases}</button>)}</div>}
    </div>}

    {activeRun && <div className="panel">
      <div className="row" style={{ justifyContent: 'space-between' }}><h2 className="section-title">Run #{activeRun.id} · {activeRun.status}</h2><span className="badge">{activeRun.completed_cases}/{activeRun.total_cases} samples</span></div>
      <progress max={Math.max(activeRun.total_cases, 1)} value={activeRun.completed_cases} aria-label="Benchmark progress" style={{ width: '100%' }} />
      <p className="small muted">Run hash {activeRun.config_hash} · estimated provider cost {activeRun.cost_estimate_known ? `$${activeRun.estimated_cost_usd?.toFixed(4)}` : 'Unknown'} · max confirmed ${activeRun.max_execution_budget_usd}. API keys and provider error bodies are never included.</p>
      {activeRun.summary?.models && <>
        <div className="table-wrap"><table><thead><tr><th>Provider / model</th><th>Accuracy</th><th>Precision</th><th>Recall</th><th>F1</th><th>Exact match</th><th>JSON valid</th><th>Schema</th><th>Mean latency</th><th>Token use</th><th>Cost</th><th>Failure rate</th></tr></thead><tbody>
          {Object.entries(activeRun.summary.models).map(([key, m]: [string, any]) => <tr key={key}><td>{m.provider} / {m.model} {m.model_version || ''}</td><td>{metricText(m.accuracy)}</td><td>{metricText(m.precision)}</td><td>{metricText(m.recall)}</td><td>{metricText(m.f1)}</td><td>{metricText(m.exact_match)}</td><td>{metricText(m.json_valid)}</td><td>{metricText(m.schema_compliance)}</td><td>{metricText(m.mean_latency_ms, 1)} ms</td><td>{metricText(m.mean_input_tokens, 1)} in / {metricText(m.mean_output_tokens, 1)} out</td><td>{m.estimated_cost_usd == null ? 'Unknown' : `$${m.estimated_cost_usd.toFixed(4)}`}</td><td>{metricText(m.failure_rate * 100, 1)}%</td></tr>)}
        </tbody></table></div>
        <h3>Separate metric views</h3>
        {Object.entries(activeRun.summary.models).map(([key, m]: [string, any]) => <div className="benchmark-chart" key={key}><strong>{m.provider} / {m.model}</strong><div>Quality (F1 or applicable exact metric)<progress max={1} value={m.f1 ?? m.accuracy ?? m.exact_match ?? m.safe_checks_passed ?? 0} /></div><div>Reliability (success rate)<progress max={1} value={1 - m.failure_rate} /></div><p className="small">Latency, cost and token usage are reported separately in the table; unknown measurements remain unknown.</p></div>)}
        <p className="small muted">{activeRun.summary.provenance?.note}</p>
        <button className="btn" onClick={() => void publish()}>Publish sanitized summary to community</button>
      </>}
      {activeRun.results?.length > 0 && <details style={{ marginTop: 12 }}><summary>Per-sample results ({activeRun.results.length})</summary><div className="table-wrap"><table><thead><tr><th>Model</th><th>Case</th><th>Repeat</th><th>Execution</th><th>Evaluation</th><th>Latency</th><th>Error code</th></tr></thead><tbody>{activeRun.results.map((r: any) => <tr key={r.id}><td>{r.model_key}</td><td>{r.case_number}</td><td>{r.repetition}</td><td>{r.status}</td><td>{r.metrics.correct === undefined ? 'Not evaluated' : r.metrics.correct ? 'Pass' : 'Incorrect'}</td><td>{r.latency_ms == null ? 'Unknown' : `${r.latency_ms.toFixed(1)} ms`}</td><td>{r.error_code || '—'}</td></tr>)}</tbody></table></div></details>}
      {activeRun.status === 'failed' && <p role="alert">Run stopped at a configured limit or worker failure. Check recorded safe error codes and budget limits.</p>}
    </div>}
  </div>
}

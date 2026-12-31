import { useEffect, useState } from 'react'
import { Background, Controls, MarkerType, Position, ReactFlow, useNodesState, type Node } from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { workflows, type Draft, type Library, type Link, type Report, type Step } from '../api/workflows'
import './workflow.css'

const templates = {auto:'Automatic', sequential:'Sequential', parallel:'Parallel branches', routing:'Conditional routing',
  cascade:'Model cascade', fallback:'Failover', review:'Evaluate and revise once', workers:'Orchestrator and workers',
  multi_agent:'Multiple specialist roles', approval:'Human approval', validation:'Software validation'}
const families: Record<string,string> = {single:'Single model', specialized:'Specialized models', local:'Local only', hybrid:'Hybrid', custom:'Unrestricted mix'}
const contracts = ['text','json','audio','image','video','document','vector']
const usageLabels = {requests_per_month:'Requests / month', input_tokens_per_request:'Input tokens / step',
  output_tokens_per_request:'Output tokens / step', retry_rate:'Retry rate (0–1)', infrastructure_cost_usd:'Monthly overhead ($)'}
const blank: Draft = {name:'New workflow', objective:'', template:'auto', architecture:'auto',
  profile_id:null, usage:{}, nodes:[], edges:[]}
const number = (value: string) => value === '' ? null : Number(value)
const metric = (v: number | null, suffix = '') => v == null ? 'Unknown' : `${Number(v.toFixed(6))}${suffix}`

function layout(draft: Draft, report: Report | null, active: string): Node[] {
  const columns = new Map<string,number>()
  const rows = new Map<number,number>()
  for (const key of report?.order ?? draft.nodes.map(n => n.key)) {
    const parents = draft.edges.filter(e => e.target === key).map(e => (columns.get(e.source) ?? 0) + 1)
    columns.set(key, Math.max(0, ...parents))
  }
  return draft.nodes.map(n => {
    const col = columns.get(n.key) ?? 0, row = rows.get(col) ?? 0
    rows.set(col, row + 1)
    const selected = report?.selected && report.alternatives[report.selected]
    const model = selected ? selected.assignments[n.key]?.primary : null
    return {id:n.key, position:n.position ?? {x:col*285, y:row*155}, sourcePosition:Position.Right,
      targetPosition:Position.Left, className:`wf-${n.kind} ${active === n.key ? 'wf-active' : ''}`,
      data:{label:<><small>{n.key} · {n.kind}</small><strong>{n.name}</strong>
        <span>{model?.model ?? n.capability}</span><small>{n.input_schema} → {n.output_schema}</small></>}}
  })
}

function Inspector({step, change, offerings, remove}: {
  step: Step; change: (patch: Partial<Step>) => void; offerings: Library['offerings']; remove: () => void
}) {
  return <div className="wf-inspector stack">
    <div className="row"><strong>Step {step.key}</strong><button className="btn danger" onClick={remove}>Remove</button></div>
    <label>Task name<input value={step.name} onChange={e => change({name:e.target.value})}/></label>
    <label>Responsibility<input value={step.description} onChange={e => change({description:e.target.value})}/></label>
    <label>Component<select value={step.kind} onChange={e => change({kind:e.target.value, offering_id:null,
      fallback_id:null, fallback_probability:null, benchmark_run_ids:[], capability:e.target.value === 'model' ? 'large_language_models' : e.target.value === 'human' ? 'approval' : 'validation'})}>
      <option value="model">AI model</option><option value="software">Deterministic software</option><option value="human">Human approval</option>
    </select></label>
    <label>Capability<input list="wf-caps" value={step.capability} onChange={e => change({capability:e.target.value})}/></label>
    <datalist id="wf-caps">{['large_language_models','summary','coding','embeddings','text_classification','information_extraction','structured_json_extraction','speech_recognition','translation','image_generation','reasoning','validation'].map(c => <option key={c}>{c}</option>)}</datalist>
    <div className="wf-pair">{(['input_schema','output_schema'] as const).map(field => <label key={field}>{field === 'input_schema' ? 'Input' : 'Output'}
      <select value={step[field]} onChange={e => change({[field]:e.target.value})}>{contracts.map(c => <option key={c}>{c}</option>)}</select></label>)}</div>
    {step.kind === 'model' && <>
      {(['offering_id','fallback_id'] as const).map(field => <label key={field}>{field === 'offering_id' ? 'Primary offering' : 'Fallback offering'}
        <select value={step[field] ?? ''} onChange={e => change({[field]:number(e.target.value)})}>
          <option value="">{field === 'offering_id' ? 'Advisor choice' : 'Template default'}</option>
          {offerings.map(o => <option key={o.id} value={o.id}>#{o.id} {o.label}</option>)}
        </select></label>)}
      <label>Fallback probability (0–1)<input type="number" min="0" max="1" step=".01" value={step.fallback_probability ?? ''} onChange={e => change({fallback_probability:number(e.target.value)})}/></label>
      <label>Compatible benchmark run IDs<input key={`${step.key}:${step.benchmark_run_ids.join()}`} defaultValue={step.benchmark_run_ids.join(', ')} placeholder="Auto · or specify 4, 7"
        onBlur={e => {const ids = e.target.value.split(',').filter(v => v.trim()).map(Number)
          if (ids.join() !== step.benchmark_run_ids.join()) change({benchmark_run_ids:ids})}}/></label>
    </>}
    <div className="wf-pair"><label>Timeout (ms)<input type="number" min={1} value={step.timeout_ms} onChange={e => change({timeout_ms:+e.target.value})}/></label>
      <label>Assumed ms<input type="number" min={0} placeholder="Auto" value={step.latency_ms ?? ''} onChange={e => change({latency_ms:number(e.target.value)})}/></label></div>
  </div>
}

function Comparison({report, choose}: {report:Report; choose:(key:string)=>void}) {
  const design = report.selected ? report.alternatives[report.selected] : null
  return <section className="panel stack">
    <h2>Architecture report</h2>
    <strong>{report.explanation}</strong>
    <div>{report.draft.objective}</div>
    <div className="row">
      {report.selected && <span className="badge">Selected: {families[report.selected]}</span>}
      {report.recommended && <span className="badge good">Recommended: {families[report.recommended]}</span>}
      <span className="muted small">Select a design to inspect it. Utility reflects planning preferences, not accuracy.</span>
    </div>
    <div className="table-wrap"><table><thead><tr><th>Design</th><th>USD / month</th><th>Latency</th><th>Privacy · hardware</th><th>Build · maintain</th><th>Evidence per step</th></tr></thead>
      <tbody>{Object.entries(families).map(([key,label]) => {
        const d = report.alternatives[key]
        return <tr key={key}><td><button className={'btn '+(key === report.selected ? 'primary' : '')} disabled={!d} onClick={() => choose(key)}>{label}</button>
          {d && <div className="small muted">Utility {d.utility}</div>}</td>
          {!d ? <td colSpan={5}>No feasible match found</td> : <>
            <td>{metric(d.monthly_usd)}</td><td>{metric(d.latency_ms,' ms')}</td>
            <td>{d.privacy}<br/>{d.hardware.join(', ') || 'No local model'}</td><td>{d.implementation}<br/>{d.maintenance}</td>
            <td>{Object.entries(d.assignments).map(([id,a]) => a.primary && <div key={id}>{id} · {a.primary.model}: {a.primary.quality_metric ?? 'quality'} {metric(a.primary.quality)}, uptime {metric(a.primary.uptime_percent,'%')}</div>)}</td>
          </>}</tr>
      })}</tbody></table></div>
    <div>Integration order: {report.order.join(' → ')} · Critical path: {design?.critical_path.join(' → ') || 'Unknown'}</div>
    {design && report.draft.nodes.map(n => {
      const a = design.assignments[n.key]
      return <div className="card" key={n.key}><strong>{n.key} · {n.name}</strong>
        <p>{a.primary?.explanation ?? n.kind} {a.primary?.benchmark && `Benchmark runs: ${a.primary.benchmark.run_ids.join(', ')}`}</p>
        <div className="small">Monthly USD: {metric(a.monthly_usd)} · {metric(a.latency_ms,' ms')} · Alternative: {a.alternative?.model ?? 'None'} · Fallback: {a.fallback?.model ?? 'None'}</div>
        <div>{a.failure}</div></div>
    })}
    <details><summary>Constraints, assumptions and limitations</summary>
      {Object.entries(report.constraints).map(([k,v]) => String(v) && <div key={k}>{k}: {String(v)}</div>)}
      <ul>{report.assumptions.map(v => <li key={v}>{v}</li>)}</ul></details>
    <details><summary>Validation tests</summary><ul>{report.tests.map((v,i) => <li key={i}>{v}</li>)}</ul></details>
  </section>
}

export default function WorkflowPage() {
  const [library,setLibrary] = useState<Library>({profiles:[],workflows:[],offerings:[]})
  const [draft,setDraft] = useState<Draft>(blank)
  const [report,setReport] = useState<Report|null>(null)
  const [id,setId] = useState<number>()
  const [active,setActive] = useState('')
  const [busy,setBusy] = useState(false)
  const [error,setError] = useState('')
  const [nodes,setNodes,onNodesChange] = useNodesState<Node>([])
  const step = draft.nodes.find(n => n.key === active)
  useEffect(() => {workflows.list().then(setLibrary).catch(e => setError(e.message))}, [])
  useEffect(() => {setNodes(layout(draft, report, active))}, [draft,report,active,setNodes])

  function edit(patch:Partial<Draft>) {
    setDraft(d => ({...d, architecture:'auto', ...patch}))
    setReport(null); setError('')
  }
  function change(key:string, patch:Partial<Step>) {
    edit({nodes:draft.nodes.map(n => n.key === key ? {...n,...patch} : n)})
  }
  function add() {
    let i = 1
    while (draft.nodes.some(n => n.key === `n${i}`)) i++
    const key = `n${i}`
    edit({nodes:[...draft.nodes,{key, name:'New task', description:'', kind:'model', capability:'large_language_models',
      input_schema:'text',output_schema:'text',offering_id:null,fallback_id:null,timeout_ms:30000,
      latency_ms:null,fallback_probability:null,benchmark_run_ids:[]}]})
    setActive(key)
  }
  function dependency(index:number, patch:Partial<Link>) {
    edit({edges:draft.edges.map((e,i) => i === index ? {...e,...patch} : e)})
  }
  async function run(action:()=>Promise<Report>, save=false) {
    setBusy(true); setError('')
    try {
      const result = await action()
      setReport(result); setDraft(result.draft)
      if (result.workflow_id) setId(result.workflow_id)
      setActive(result.order.includes(active) ? active : result.order[0])
      if (save) setLibrary(await workflows.list())
    } catch(e) {setError((e as Error).message)} finally {setBusy(false)}
  }
  const options = draft.nodes.map(n => <option key={n.key} value={n.key}>{n.key} · {n.name}</option>)
  const flowEdges = draft.edges.map((e,i) => ({id:`e${i}`, source:e.source, target:e.target,
    markerEnd:{type:MarkerType.ArrowClosed}, label:e.condition ?? undefined}))
  return <div className="wf">
    <div className="page-header"><div><h1>Workflow architect</h1><span className="muted">Plan and compare designs. No model calls or workflow execution.</span></div>
      <div className="row"><select aria-label="Open saved version" disabled={busy} value={report?.number ? `${id}:${report.number}` : ''}
        onChange={e => {const [w,v] = e.target.value.split(':').map(Number); void run(() => workflows.open(w,v))}}>
        <option disabled value="">Saved versions</option>
        {library.workflows.flatMap(w => Array.from({length:w.latest},(_,i) => <option key={`${w.id}:${i}`} value={`${w.id}:${w.latest-i}`}>{w.name} · v{w.latest-i}</option>))}
      </select><button className="btn" disabled={busy} onClick={() => {setId(undefined); setActive(''); edit(blank)}}>New workflow</button></div>
    </div>
    <fieldset disabled={busy}>
      <section className="panel">
        <div className="form-grid"><label>Workflow name<input value={draft.name} onChange={e => edit({name:e.target.value})}/></label>
          <label>Source<select value={draft.profile_id ?? ''} onChange={e => edit({profile_id:number(e.target.value), objective:'',nodes:[],edges:[],usage:{}})}>
            <option value="">Task description</option>{library.profiles.map(p => <option key={p.id} value={p.id}>{p.name} · profile {p.version}</option>)}</select></label>
          <label>Pattern<select value={draft.template} onChange={e => edit({template:e.target.value})}>
            {Object.entries(templates).map(([k,v]) => <option key={k} value={k}>{v}</option>)}</select></label></div>
        {!draft.profile_id && <label>Objective<input value={draft.objective} placeholder="Transcribe an interview, summarize it, then request human approval" onChange={e => edit({objective:e.target.value})}/></label>}
        <details><summary>Usage and cost assumptions</summary><div className="form-grid">{Object.entries(usageLabels).map(([k,v]) =>
          <label key={k}>{v}<input type="number" min={0} step="any" placeholder="Default" value={draft.usage[k as keyof Draft['usage']] ?? ''}
            onChange={e => edit({usage:{...draft.usage,[k]:number(e.target.value) ?? undefined}})}/></label>)}</div></details>
        <div className="row">
          <button className="btn primary" onClick={() => {
            if (!draft.nodes.length || window.confirm('Replace the current diagram with a new plan? Saved versions are preserved.')) {
              void run(() => workflows.plan({...draft,nodes:[],edges:[],architecture:'auto'}))
            }
          }}>{draft.nodes.length ? 'Regenerate from pattern' : 'Generate plan'}</button>
          <button className="btn" onClick={add}>+ Add step</button>
          <button className="btn" disabled={!draft.nodes.length} onClick={() => run(() => workflows.plan(draft))}>Recalculate</button>
          <button className="btn" disabled={!report?.selected} onClick={() => run(() => workflows.save(draft,id),true)}>Save version</button>
          {id && <span className="badge">Workflow #{id} {report?.number ? `· v${report.number}` : '· draft'}</span>}
        </div>
      </section>
      {error && <p role="alert" className="error">{error}</p>}
      {report?.warnings.map((w,i) => <p key={i} role="status" className="wf-warning">{w}</p>)}
      {draft.nodes.length > 0 && <>
        <section className="panel">
          <div className="row"><strong>Workflow diagram</strong><span className="small muted">Select a step to edit it. Drag between handles to connect steps.</span></div>
          <div className="wf-editor">
            <div className="wf-canvas"><ReactFlow key={`${id}-${report?.number}-${draft.nodes.map(n => n.key).join()}`} nodes={nodes} edges={flowEdges} onNodesChange={onNodesChange}
              fitView minZoom={0.1} deleteKeyCode={null} nodesDraggable={!busy} nodesConnectable={!busy}
              onNodeClick={(_,n) => setActive(n.id)} onNodeDragStop={(_,n) => change(n.id,{position:n.position})}
              onConnect={({source,target}) => edit({edges:[...draft.edges,{source,target,condition:null,probability:null}]})}>
              <Background/><Controls showInteractive={false}/>
            </ReactFlow></div>
            <div><select aria-label="Edit step" value={active} onChange={e => setActive(e.target.value)}>{options}</select>
              {step && <Inspector step={step} offerings={library.offerings} change={patch => change(step.key,patch)} remove={() => {
                const keep = draft.nodes.filter(n => n.key !== active)
                edit({nodes:keep,edges:draft.edges.filter(e => e.source !== active && e.target !== active)})
                setActive(keep[0]?.key ?? '')
              }}/>}</div>
          </div>
          <h3>Dependencies</h3>
          {draft.edges.map((e,i) => <div key={i} className="wf-edge">
            <label>From<select value={e.source} onChange={ev => dependency(i,{source:ev.target.value})}>{options}</select></label>
            <label>To<select value={e.target} onChange={ev => dependency(i,{target:ev.target.value})}>{options}</select></label>
            <label>Route label<input placeholder="Always" value={e.condition ?? ''} onChange={ev => dependency(i,{condition:ev.target.value || null})}/></label>
            <label>Probability<input type="number" step=".01" min={0} max={1} value={e.probability ?? ''} onChange={ev => dependency(i,{probability:number(ev.target.value)})}/></label>
            <button className="btn" onClick={() => edit({edges:draft.edges.filter((_,j) => j !== i)})}>Disconnect</button>
          </div>)}
          <button className="btn" disabled={draft.nodes.length < 2} onClick={() => edit({edges:[...draft.edges,{source:draft.nodes[0].key,target:draft.nodes[1].key,condition:null,probability:null}]})}>+ Dependency</button>
        </section>
        {report?.number && id && <div className="panel row"><strong>Export version {report.number}</strong>
          {(['markdown','mermaid','json'] as const).map(fmt => <button className="btn" key={fmt} onClick={() => workflows.download(id,report.number!,fmt).catch(e => setError(e.message))}>{fmt.toUpperCase()}</button>)}</div>}
        {report && <Comparison report={report} choose={key => run(() => workflows.plan({...draft,architecture:key}))}/>}
      </>}
    </fieldset>
  </div>
}

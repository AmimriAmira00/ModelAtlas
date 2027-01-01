import {useEffect, useState} from 'react'
import {Link} from 'react-router-dom'
import {discovery, type Results} from '../api/discovery'
import {workflows, type Library} from '../api/workflows'
import {useAuth} from '../auth/AuthContext'
import {ErrorBox} from '../components/State'

export function DiscoveryPage() {
  const {user} = useAuth()
  const [profiles,setProfiles] = useState<Library['profiles']>([])
  const [query,setQuery] = useState('')
  const [ask,setAsk] = useState(false)
  const [turns,setTurns] = useState<{query:string; result:Results}[]>([])
  const [error,setError] = useState('')
  const [busy,setBusy] = useState(false)
  useEffect(()=>{if(user) workflows.list().then(data=>setProfiles(data.profiles)).catch(e=>setError(e.message))},[user])
  const result = turns[turns.length-1]?.result
  async function submit(e:React.FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const form = new FormData(e.currentTarget)
    setBusy(true); setError('')
    try {
      const data = await discovery.search({
        query, previous:ask ? turns.map(t=>t.query):[], profile_id:Number(form.get('profile'))||null,
        deployment:form.get('deployment')||null, budget:form.get('budget')||null, license:form.get('license')||null,
        free:form.has('free'), rerank:form.has('rerank'),
        capabilities:String(form.get('caps')||'').split(',').map(v=>v.trim()).filter(Boolean)
      },ask)
      setTurns([...(ask?turns:[]),{query,result:data}])
      if(ask) setQuery('')
    } catch(e) {setError((e as Error).message)} finally {setBusy(false)}
  }
  return <div>
    <h1>Knowledge search</h1>
    <p className="muted">Search catalog facts, official documentation and moderated examples. Exact filters always apply.</p>
    <form className="panel" onSubmit={submit}>
      <fieldset disabled={busy} style={{border:0,padding:0,minWidth:0}}>
        <div className="row">
          <input style={{flex:1,minWidth:200}} aria-label="Discovery query" value={query} required maxLength={600}
            onChange={e=>setQuery(e.target.value)} placeholder={ask && turns.length?'Narrow these results…':'Find models that support structured JSON output'}/>
          <button className="btn primary" disabled={ask && turns.length>=5}>{busy?'Searching…':ask?'Ask':'Find matches'}</button>
          <label><input type="checkbox" checked={ask} onChange={e=>{setAsk(e.target.checked); setTurns([])}}/> Assistant</label>
          <button className="btn" type="reset" onClick={()=>{setTurns([]);setQuery('');setError('')}}>Start over</button>
        </div>
        <div className="row" style={{marginTop:14}}>
          <select name="deployment" aria-label="Deployment"><option value="">Any deployment</option>
            {['local','cloud','hybrid'].map(v=><option key={v}>{v}</option>)}</select>
          <input name="budget" type="number" min="0" step="any" placeholder="Max USD / month" aria-label="Monthly budget"/>
          <input name="license" placeholder="Exact license" aria-label="License"/>
          <input name="caps" placeholder="Capabilities, comma separated" aria-label="Capabilities"/>
          {user && <select name="profile" aria-label="Project profile"><option value="">No project profile</option>
            {profiles.map(p=><option key={p.id} value={p.id}>{p.name} v{p.version}</option>)}</select>}
          <label><input type="checkbox" name="free"/> Free tier</label>
          <label><input type="checkbox" name="rerank" defaultChecked/> Rerank</label>
        </div>
      </fieldset>
      {ask && <p className="muted small">Follow-ups retain prior query constraints for up to five turns. Start over to change topics.</p>}
    </form>
    {error && <ErrorBox message={error}/>}
    {ask && turns.map((t,i)=><article className="panel" key={i}><strong>{t.query}</strong>
      {t.result.answer.map((s,j)=><p key={j}>{s} {j<3 && t.result.results[j] && <Link to={`/offerings/${t.result.results[j].id}`}>View record</Link>}</p>)}</article>)}
    {result && <>
      <p>{result.results.length} matches · {result.version.split(':')[0]} · {result.usage.requests_per_month} requests/month,
        {' '}{result.usage.input_tokens_per_request} input and {result.usage.output_tokens_per_request} output tokens per request. Quotas excluded.</p>
      <p className="small muted">Required: {[...result.filters.deployment,...result.filters.capabilities,result.filters.free?'free tier':'',
        result.filters.budget!==null?`≤ $${result.filters.budget}/month`:''].filter(Boolean).join(', ')||'No inferred filters'}</p>
      {result.observations.map(d=><article className="panel" key={d.key}>Community observation · {d.freshness}
        <p>{d.text}</p>{d.url && <a href={d.url}>[{d.key}]</a>}</article>)}
      {result.results.map(r=><article className="panel" key={r.id}>
        <div className="row"><h2 className="section-title"><Link to={`/offerings/${r.id}`}>{r.name} · {r.provider}</Link></h2>
          <span className="badge">{r.deployment||'Deployment unknown'}</span><span className="badge">Verification: {r.freshness}</span></div>
        <p>{r.capabilities.join(' · ')||'Capabilities unknown'}</p>
        <p>{r.monthly_usd===null?'Cost unknown':`Estimated $${r.monthly_usd}/month`} · Free tier: {r.free===null?'unknown':r.free?'yes':'no'} · {r.license||'License unknown'} · {r.availability||'Availability unknown'}</p>
        {r.deployment==='local' && <p>Hardware: {r.hardware||'unknown — verify before deployment'}</p>}
        <details><summary>Evidence ({r.evidence.length})</summary>{r.evidence.map(d=><p key={d.key} style={{overflowWrap:'anywhere'}}>
          <strong>[{d.key}] {d.verification}</strong> · {d.freshness} {d.date?.slice(0,10)}<br/>{d.text}{' '}
          {d.url && <a href={d.url} target="_blank" rel="noreferrer">Source</a>}</p>)}</details>
      </article>)}
    </>}
  </div>
}

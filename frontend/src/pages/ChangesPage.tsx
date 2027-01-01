import {useEffect,useState} from 'react'
import {Link} from 'react-router-dom'
import {discovery,type Inbox,type Queue} from '../api/discovery'
import {ErrorBox} from '../components/State'

export function ChangesPage() {
  const [data,setData] = useState<Inbox>()
  const [saving,setSaving] = useState(false)
  async function save(in_app:boolean,email:boolean) {
    if (!data || saving) return
    setSaving(true); setError(''); setData({...data,in_app,email})
    try {await discovery.preferences(in_app,email)}
    catch(e){setData(data);setError((e as Error).message)}
    finally {setSaving(false)}
  }
  const [error,setError] = useState('')
  async function load(change?:Promise<unknown>) {
    setError('')
    try {await change;setData(await discovery.inbox())} catch(e){setError((e as Error).message)}
  }
  useEffect(()=>{void load()},[])
  return <div><h1>Catalog alerts</h1>
    {error && <ErrorBox message={error}/>}
    {data && <>
      <div className="panel"><p>Notify me when a bookmarked offering, saved recommendation or workflow assignment changes.</p>
        <div className="row">
          <label><input type="checkbox" disabled={saving} checked={data.in_app} onChange={e=>void save(e.target.checked,data.email)}/> In app</label>
          <label><input type="checkbox" disabled={saving || (!data.email_available && !data.email)} checked={data.email}
            onChange={e=>void save(data.in_app,e.target.checked)}/> Email {data.email_available?'':'(unavailable)'}</label>
          {saving && <span role="status">Saving…</span>}
        </div>
      </div>
      <h2>{data.alerts.filter(a=>!a.read).length} unread</h2>
      {data.alerts.map(({id,read,impact:r,created_at})=><article key={id} className="panel">
        <div className="row"><strong>{r.name}</strong> {created_at.slice(0,10)} · {read?'Read':'New'}
          <button className="btn" onClick={()=>void load(discovery.mark(id,!read))}>Mark {read?'unread':'read'}</button></div>
        <p>{r.issues.join(' · ')} · Changed: {r.changes.join(', ')}</p>
        <div className="row">
          {!!r.bookmarks.length && <Link to="/bookmarks">Bookmarks</Link>}
          {r.projects.map(p=><Link key={p} to={`/projects/${p}`}>Project {p}</Link>)}
          {!!r.recommendations.length && <span>Recommendations: {r.recommendations.join(', ')}</span>}
          {!!r.workflows.length && <Link to="/workflows">Workflows: {r.workflows.join(', ')}</Link>}
        </div>
        {!!r.alternatives.length && <p>Similar offerings to check against your constraints: {r.alternatives.map(i=><Link key={i} to={`/offerings/${i}`}> #{i} </Link>)}</p>}
      </article>)}
    </>}
  </div>
}

export function CatalogQueue() {
  const [data,setData] = useState<Queue>()
  const [history,setHistory] = useState(false)
  const [error,setError] = useState('')
  async function load(before?:number,change?:Promise<unknown>) {
    setError('')
    try {await change;setData(await discovery.reviews(history,before))} catch(e){setError((e as Error).message)}
  }
  useEffect(()=>{void load()},[history])
  return <section className="panel"><h2>Catalog review</h2>
    {data?.jobs.map(j=><p key={j.source}>{j.source} · Last checked {j.checked_at||'never'} · Next {j.next_at} {j.error && `${j.error} (${j.attempts})`}</p>)}
    <label><input type="checkbox" checked={history} onChange={e=>setHistory(e.target.checked)}/> Include history</label>
    {error && <ErrorBox message={error}/>}
    {data?.reviews.map(r=><details key={r.id}>
      <summary>{r.source} · {r.external_id} · {r.reason} · {r.status}</summary>
      {r.date} {r.url && <a href={r.url} target="_blank" rel="noreferrer">Check source</a>}
      <pre style={{whiteSpace:'pre-wrap',overflowWrap:'anywhere'}}>{JSON.stringify({previous:r.previous,proposed:r.proposed},null,2)}</pre>
      {r.status==='pending' && <div className="row">
        <button className="btn" onClick={()=>{if(window.confirm('Verified every proposed field against the official source? Apply this change?')) void load(undefined,discovery.decide(r.id,'accepted'))}}>Verify and apply</button>
        <button className="btn" onClick={()=>void load(undefined,discovery.decide(r.id,'resolved'))}>Resolved manually</button>
        <button className="btn" onClick={()=>void load(undefined,discovery.decide(r.id,'rejected'))}>Reject</button>
      </div>}
    </details>)}
    {data?.reviews.length===50 && <button className="btn" onClick={()=>void load(data.reviews[49].id)}>Older entries</button>}
    <button className="btn" onClick={()=>void load()}>Refresh queue</button>
  </section>
}

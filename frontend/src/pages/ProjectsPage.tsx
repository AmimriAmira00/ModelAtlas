import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import type { Project } from '../api/types'
import { Empty, ErrorBox, Loading, fmtDate } from '../components/State'

export function ProjectsPage() {
  const [projects, setProjects] = useState<Project[]>([])
  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [showArchived, setShowArchived] = useState(false)
  const [loading, setLoading] = useState(true)
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState('')

  async function load(archived = false) {
    setLoading(true); setErr('')
    try {
      setProjects(await api.projects(archived ? 'archived' : 'active'))
    } catch (e: any) { setErr(e.message) } finally { setLoading(false) }
  }
  useEffect(() => { void load(showArchived) }, [showArchived])

  async function create(e: React.FormEvent) {
    e.preventDefault(); setErr(''); setBusy('create')
    try {
      await api.createProject({ name: name.trim(), description: description.trim() || undefined })
      setName(''); setDescription(''); await load(showArchived)
    } catch (e: any) { setErr(e.message) } finally { setBusy('') }
  }

  async function act(id: number, action: 'archive' | 'restore' | 'delete') {
    setErr(''); setBusy(`${action}-${id}`)
    try {
      if (action === 'archive') await api.archiveProject(id)
      else if (action === 'restore') await api.restoreProject(id)
      else await api.deleteProject(id)
      await load(showArchived)
    } catch (e: any) { setErr(e.message) } finally { setBusy('') }
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <h1>Project advisor</h1>
          <p className="muted">Private projects, README analysis and deterministic model recommendations.</p>
        </div>
      </div>

      <div className="panel">
        <h2 className="section-title">Create a project</h2>
        <form onSubmit={create}>
          <div className="form-grid">
            <div><label htmlFor="project-name">Project name</label><input id="project-name" required maxLength={160} value={name} onChange={e => setName(e.target.value)} /></div>
            <div><label htmlFor="project-desc">Description</label><input id="project-desc" maxLength={4000} value={description} onChange={e => setDescription(e.target.value)} placeholder="What are you building?" /></div>
          </div>
          <button className="btn primary" type="submit" disabled={busy === 'create'}>{busy === 'create' ? 'Creating…' : 'Create project'}</button>
        </form>
      </div>

      <div className="row" style={{ margin: '20px 0 12px' }}>
        <h2 className="section-title" style={{ margin: 0 }}>{showArchived ? 'Archived projects' : 'Active projects'}</h2>
        <button className="btn" type="button" onClick={() => setShowArchived(v => !v)}>{showArchived ? 'Show active' : 'Show archived'}</button>
      </div>
      {err && <ErrorBox message={err} />}
      {loading ? <Loading /> : projects.length === 0 ? (
        <Empty label={showArchived ? 'No archived projects.' : 'No projects yet. Create one above to start analyzing requirements.'} />
      ) : (
        <div className="grid cards">
          {projects.map(p => (
            <article className="card" key={p.id}>
              <div className="row"><span className="badge">{p.status}</span><span className="muted small">{fmtDate(p.updated_at)}</span></div>
              <h2><Link to={`/projects/${p.id}`}>{p.name}</Link></h2>
              <p className="muted">{p.description || 'No description yet.'}</p>
              <p className="small">Profile versions: {p.latest_profile_version} · Analyses: {p.recommendation_count}</p>
              <div className="row">
                <Link to={`/projects/${p.id}`}>Open</Link>
                {p.status === 'active'
                  ? <button className="btn" disabled={busy === `archive-${p.id}`} onClick={() => void act(p.id, 'archive')}>Archive</button>
                  : <button className="btn" disabled={busy === `restore-${p.id}`} onClick={() => void act(p.id, 'restore')}>Restore</button>}
                <button className="btn danger" disabled={busy === `delete-${p.id}`} onClick={() => void act(p.id, 'delete')}>Delete</button>
              </div>
            </article>
          ))}
        </div>
      )}
    </div>
  )
}

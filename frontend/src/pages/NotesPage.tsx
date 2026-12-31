import { useEffect, useState } from 'react'
import { api } from '../api/client'
import type { Note } from '../api/types'
import { Empty, ErrorBox, Loading, fmtDate } from '../components/State'

export function NotesPage() {
  const [notes, setNotes] = useState<Note[]>([])
  const [title, setTitle] = useState('')
  const [body, setBody] = useState('')
  const [offeringId, setOfferingId] = useState('')
  const [err, setErr] = useState('')
  const [loading, setLoading] = useState(true)

  async function load() {
    setLoading(true); setErr('')
    try { setNotes(await api.notes()) } catch (e: any) { setErr(e.message) } finally { setLoading(false) }
  }
  useEffect(() => { void load() }, [])

  async function create(e: React.FormEvent) {
    e.preventDefault(); setErr('')
    try {
      await api.createNote({ title: title || 'Note', body, offering_id: offeringId ? Number(offeringId) : undefined })
      setTitle(''); setBody(''); setOfferingId(''); await load()
    } catch (e: any) { setErr(e.message) }
  }
  async function save(note: Note) {
    try { await api.updateNote(note.id, { title: note.title, body: note.body }); await load() } catch (e: any) { setErr(e.message) }
  }
  async function remove(id: number) {
    if (!confirm('Delete this note?')) return
    try { await api.deleteNote(id); await load() } catch (e: any) { setErr(e.message) }
  }

  return (
    <div>
      <div className="page-header"><div><h1>Private notes</h1><p className="muted">Keep implementation notes attached to offerings or as general project notes.</p></div></div>
      {err && <ErrorBox message={err} />}
      <div className="panel">
        <h2 style={{ marginTop: 0 }}>New note</h2>
        <form onSubmit={create}>
          <div className="filters">
            <div className="field"><label htmlFor="ntitle">Title</label><input id="ntitle" value={title} onChange={e => setTitle(e.target.value)} /></div>
            <div className="field"><label htmlFor="noff">Offering ID (optional)</label><input id="noff" value={offeringId} onChange={e => setOfferingId(e.target.value)} placeholder="e.g. 12" /></div>
          </div>
          <div className="field"><label htmlFor="nbody">Body</label><textarea id="nbody" value={body} onChange={e => setBody(e.target.value)} /></div>
          <button className="btn primary" type="submit">Add note</button>
        </form>
      </div>

      <h2 className="section-title">Your notes</h2>
      {loading ? <Loading /> : notes.length === 0 ? <Empty label="No notes yet." /> : (
        <div className="grid">
          {notes.map(n => (
            <div className="card" key={n.id}>
              <div className="field"><label>Title</label><input value={n.title} onChange={e => setNotes(ns => ns.map(x => x.id === n.id ? { ...x, title: e.target.value } : x))} /></div>
              <div className="field"><label>Body</label><textarea value={n.body} onChange={e => setNotes(ns => ns.map(x => x.id === n.id ? { ...x, body: e.target.value } : x))} /></div>
              <div className="small muted">Offering: {n.offering_id ?? 'general'} · Updated {fmtDate(n.updated_at)}</div>
              <div className="row" style={{ marginTop: 10 }}>
                <button className="btn" onClick={() => void save(n)}>Save</button>
                <button className="btn danger" onClick={() => void remove(n.id)}>Delete</button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

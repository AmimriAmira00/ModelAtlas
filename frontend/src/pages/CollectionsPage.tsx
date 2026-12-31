import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import type { Collection, CollectionDetail } from '../api/types'
import { Empty, ErrorBox, Loading } from '../components/State'

export function CollectionsPage() {
  const [items, setItems] = useState<Collection[]>([])
  const [selected, setSelected] = useState<CollectionDetail | null>(null)
  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [err, setErr] = useState('')
  const [loading, setLoading] = useState(true)

  async function load(selectId?: number) {
    setLoading(true); setErr('')
    try {
      const list = await api.collections(); setItems(list)
      const id = selectId ?? selected?.id ?? list[0]?.id
      if (id) setSelected(await api.collection(id))
      else setSelected(null)
    } catch (e: any) { setErr(e.message) } finally { setLoading(false) }
  }
  useEffect(() => { void load() }, [])

  async function create(e: React.FormEvent) {
    e.preventDefault(); setErr('')
    try { const c = await api.createCollection({ name, description: description || undefined }); setName(''); setDescription(''); await load(c.id) }
    catch (e: any) { setErr(e.message) }
  }
  async function rename() {
    if (!selected) return
    const next = prompt('New collection name', selected.name)
    if (!next) return
    try { await api.updateCollection(selected.id, { name: next }); await load(selected.id) } catch (e: any) { setErr(e.message) }
  }
  async function remove() {
    if (!selected) return
    if (!confirm(`Delete collection "${selected.name}"?`)) return
    try { await api.deleteCollection(selected.id); setSelected(null); await load() } catch (e: any) { setErr(e.message) }
  }
  async function removeItem(offeringId: number) {
    if (!selected) return
    try { await api.removeCollectionItem(selected.id, offeringId); await load(selected.id) } catch (e: any) { setErr(e.message) }
  }

  return (
    <div>
      <div className="page-header"><div><h1>Collections</h1><p className="muted">Organize saved offerings by project or purpose. An offering can belong to multiple collections.</p></div></div>
      {err && <ErrorBox message={err} />}
      <div className="split">
        <div>
          <div className="panel">
            <h2 style={{ marginTop: 0 }}>Create collection</h2>
            <form onSubmit={create}>
              <div className="field"><label htmlFor="cname">Name</label><input id="cname" value={name} onChange={e => setName(e.target.value)} required maxLength={120} /></div>
              <div className="field"><label htmlFor="cdesc">Description (optional)</label><textarea id="cdesc" value={description} onChange={e => setDescription(e.target.value)} maxLength={2000} /></div>
              <button className="btn primary" type="submit">Create</button>
            </form>
          </div>
          <div className="panel">
            <h2 style={{ marginTop: 0 }}>Your collections</h2>
            {loading ? <Loading /> : items.length === 0 ? <Empty label="No collections yet." /> : (
              <ul className="clean">{items.map(c => (
                <li key={c.id} className="row" style={{ justifyContent: 'space-between' }}>
                  <button className="btn" style={{ textAlign: 'left' }} onClick={() => void load(c.id)}>{c.name} <span className="muted small">({c.item_count})</span></button>
                </li>
              ))}</ul>
            )}
          </div>
        </div>
        <div className="panel">
          <h2 style={{ marginTop: 0 }}>Collection details</h2>
          {!selected ? <Empty label="Select a collection." /> : (
            <>
              <p><strong>{selected.name}</strong></p>
              <p className="muted">{selected.description || 'No description.'}</p>
              <div className="row" style={{ marginBottom: 12 }}>
                <button className="btn" onClick={() => void rename()}>Rename</button>
                <button className="btn danger" onClick={() => void remove()}>Delete</button>
              </div>
              <h3 className="section-title">Saved offerings</h3>
              {selected.items.length === 0 ? <Empty label="No offerings in this collection." /> : (
                <ul className="clean">{selected.items.map(it => (
                  <li key={it.id} className="row" style={{ justifyContent: 'space-between' }}>
                    <Link to={`/offerings/${it.offering_id}`}>Offering #{it.offering_id}</Link>
                    <button className="btn danger" onClick={() => void removeItem(it.offering_id)}>Remove</button>
                  </li>
                ))}</ul>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  )
}

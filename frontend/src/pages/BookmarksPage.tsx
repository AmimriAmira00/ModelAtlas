import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import type { Bookmark, Offering } from '../api/types'
import { Empty, ErrorBox, Loading } from '../components/State'

type Row = Bookmark & { offering?: Offering }

export function BookmarksPage() {
  const [rows, setRows] = useState<Row[]>([])
  const [loading, setLoading] = useState(true)
  const [err, setErr] = useState('')

  async function load() {
    setLoading(true); setErr('')
    try {
      const bms = await api.bookmarks()
      const enriched = await Promise.all(bms.map(async (b) => {
        try {
          return { ...b, offering: await api.offering(b.offering_id) }
        } catch {
          return b
        }
      }))
      setRows(enriched)
    } catch (e: any) { setErr(e.message) } finally { setLoading(false) }
  }
  useEffect(() => { void load() }, [])

  async function remove(offeringId: number) {
    try { await api.removeBookmark(offeringId); await load() } catch (e: any) { setErr(e.message) }
  }

  return (
    <div>
      <div className="page-header"><div><h1>Bookmarks</h1><p className="muted">Quick access to offerings you want to revisit.</p></div></div>
      {err && <ErrorBox message={err} />}
      {loading ? <Loading /> : rows.length === 0 ? <Empty label="No bookmarks yet. Open an offering and click Bookmark." /> : (
        <div className="table-wrap"><table><thead><tr><th>Model</th><th>Provider</th><th>Deployment</th><th></th></tr></thead><tbody>
          {rows.map(r => (
            <tr key={r.id}>
              <td><Link to={`/offerings/${r.offering_id}`}>{r.offering?.model_name || `Offering #${r.offering_id}`}</Link></td>
              <td>{r.offering?.provider_name || 'Unknown'}</td>
              <td>{r.offering?.deployment_type || 'Unknown'}</td>
              <td><button className="btn danger" onClick={() => void remove(r.offering_id)}>Remove</button></td>
            </tr>
          ))}
        </tbody></table></div>
      )}
    </div>
  )
}

export function Loading({ label = 'Loading…' }: { label?: string }) {
  return <div className="loading" role="status" aria-live="polite">{label}</div>
}
export function Empty({ label }: { label: string }) {
  return <div className="empty" role="status">{label}</div>
}
export function ErrorBox({ message }: { message: string }) {
  return <div className="error" role="alert">{message}</div>
}
export function Unknown({ value, suffix }: { value?: string | number | null; suffix?: string }) {
  if (value === null || value === undefined || value === '') return <span className="badge unknown">Unknown</span>
  return <span>{value}{suffix ?? ''}</span>
}
export function BoolBadge({ value, trueLabel = 'Yes', falseLabel = 'No' }: { value?: boolean | null; trueLabel?: string; falseLabel?: string }) {
  if (value === true) return <span className="badge good">{trueLabel}</span>
  if (value === false) return <span className="badge">{falseLabel}</span>
  return <span className="badge unknown">Unknown</span>
}
export function fmtDate(v?: string | null) {
  if (!v) return 'Unknown'
  const d = new Date(v)
  return Number.isNaN(d.getTime()) ? v : d.toLocaleDateString()
}
export function fmtPrice(v?: number | null, currency?: string | null, unit?: string | null) {
  if (v === null || v === undefined) return null
  const c = currency || 'USD'
  const u = unit ? ` / ${unit.replace('per_', 'per ')}` : ''
  return `${c} ${v}${u}`
}

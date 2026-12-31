import { request } from './client'
import type { UsageAssumptions } from './types'

export type Step = {
  key: string; name: string; description: string; kind: string; capability: string
  input_schema: string; output_schema: string; offering_id: number | null; fallback_id: number | null
  fallback_probability: number | null; timeout_ms: number; latency_ms: number | null
  benchmark_run_ids: number[]; position?: {x: number; y: number} | null
}
export type Link = {source: string; target: string; condition: string | null; probability: number | null}
export type Draft = {
  name: string; objective: string; template: string; profile_id: number | null
  architecture: string; usage: Partial<UsageAssumptions>; nodes: Step[]; edges: Link[]
}
type Choice = {
  provider: string; model: string; quality: number | null; uptime_percent: number | null
  explanation: string; quality_metric: string | null; benchmark: {run_ids: number[]} | null
}
type Estimate = {monthly_usd: number | null; latency_ms: number | null}
type Design = Estimate & {
  assignments: Record<string, Estimate & {primary: Choice | null; alternative: Choice | null; fallback: Choice | null; failure: string}>
  critical_path: string[]; privacy: string; hardware: string[]; implementation: string; maintenance: string; utility: number
}
export type Report = {
  draft: Draft; workflow_id?: number; number?: number; recommended: string | null; selected: string | null
  order: string[]; tests: string[]; warnings: string[]; assumptions: string[]; explanation: string
  alternatives: Record<string, Design>; constraints: Record<string, unknown>
}
export type Library = {
  workflows: {id: number; name: string; latest: number}[]
  profiles: {id: number; name: string; version: number}[]
  offerings: {id: number; label: string}[]
}
const base = '/api/v1/workflows'
export const workflows = {
  list: () => request<Library>(base),
  plan: (body: Draft) => request<Report>(`${base}/plan`, {method: 'POST', body}),
  save: (body: Draft, id?: number) => request<Report>(id ? `${base}/${id}/versions` : base, {method: 'POST', body}),
  open: (id: number, version: number) => request<Report>(`${base}/${id}/versions/${version}`),
  async download(id: number, version: number, format: 'markdown' | 'mermaid' | 'json') {
    const data = await request<{content: string}>(`${base}/${id}/versions/${version}/export?format=${format}`)
    const content = format === 'json' ? JSON.stringify(data, null, 2) : data.content
    const a = document.createElement('a')
    a.href = URL.createObjectURL(new Blob([content], {type: 'text/plain;charset=utf-8'}))
    a.download = `workflow-${id}-v${version}.${({markdown:'md', mermaid:'mmd', json:'json'})[format]}`
    a.click()
    setTimeout(() => URL.revokeObjectURL(a.href), 1000)
  },
}

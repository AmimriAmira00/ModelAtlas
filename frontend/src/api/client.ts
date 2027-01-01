import type { ApiConfig, AuthResponse, BenchmarkDefinition, BenchmarkRun, Bookmark, Category, Collection, CollectionDetail, CollectionItem, CommunityComment, CommunityContribution, CommunityReview, ImportResult, Model, Note, Offering, OfferingTag, Page, Project, ProjectProfile, Provider, PublicCollection, Recommendation, RecommendationCandidate, RecommendationMode, Requirements, SavedOffering, Tag, UsageAssumptions, User } from './types'

const TOKEN_KEY = 'modelatlas_token'

function storage() {
  try {
    if (typeof sessionStorage !== 'undefined') return sessionStorage
  } catch {
    /* ignore */
  }
  return { getItem: (_k: string) => null, setItem: (_k: string, _v: string) => {}, removeItem: (_k: string) => {} }
}

export function getToken() { return storage().getItem(TOKEN_KEY) }
export function setToken(token: string) { storage().setItem(TOKEN_KEY, token) }
export function clearToken() { storage().removeItem(TOKEN_KEY) }
try {localStorage.removeItem(TOKEN_KEY)} catch { /* disabled storage */ }

type Opts = { method?: string; body?: unknown; token?: string | null }
export async function request<T>(path: string, opts: Opts = {}): Promise<T> {
  const headers: Record<string, string> = { 'Content-Type': 'application/json' }
  const token = opts.token ?? getToken()
  if (token) headers.Authorization = `Bearer ${token}`
  const res = await fetch(path, { method: opts.method ?? 'GET', headers, body: opts.body ? JSON.stringify(opts.body) : undefined })
  if (res.status === 204) return undefined as T
  const data = await res.json().catch(() => ({}))
  if (!res.ok) {
    const msg = data?.error?.message || data?.detail || `Request failed (${res.status})`
    const detail = data?.error?.details?.[0]
    const id = res.headers?.get('X-Request-ID')
    throw new Error(detail?.field ? `${detail.field}: ${detail.message}` :
      res.status>=500 && id ? `${msg} (request ${id})` : msg)
  }
  return data as T
}

function qs(params: Record<string, string | number | boolean | undefined | null>) {
  const sp = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) {
    if (v === undefined || v === null || v === '') continue
    sp.set(k, String(v))
  }
  const s = sp.toString()
  return s ? `?${s}` : ''
}

export const api = {
  // auth
  register: (body: { email: string; password: string; display_name?: string }) => request<AuthResponse>('/api/v1/auth/register', { method: 'POST', body }),
  login: (body: { email: string; password: string }) => request<AuthResponse>('/api/v1/auth/login', { method: 'POST', body }),
  me: (token?: string | null) => request<User>('/api/v1/auth/me', { token }),
  updateMe: (body: { display_name?: string | null }) => request<User>('/api/v1/auth/me', { method: 'PATCH', body }),
  logout: () => request<{ logged_out: boolean }>('/api/v1/auth/logout', { method: 'POST' }),

  // catalog
  categories: () => request<Page<Category>>('/api/v1/categories'),
  providers: (p: Record<string, any> = {}) => request<Page<Provider>>(`/api/v1/providers${qs(p)}`),
  provider: (id: number) => request<Provider>(`/api/v1/providers/${id}`),
  models: (p: Record<string, any> = {}) => request<Page<Model>>(`/api/v1/models${qs(p)}`),
  model: (id: number) => request<Model>(`/api/v1/models/${id}`),
  offerings: (p: Record<string, any> = {}) => request<Page<Offering>>(`/api/v1/offerings${qs(p)}`),
  offering: (id: number) => request<Offering>(`/api/v1/offerings/${id}`),

  // workspace
  collections: () => request<Collection[]>('/api/v1/workspace/collections'),
  createCollection: (body: { name: string; description?: string }) => request<Collection>('/api/v1/workspace/collections', { method: 'POST', body }),
  collection: (id: number) => request<CollectionDetail>(`/api/v1/workspace/collections/${id}`),
  updateCollection: (id: number, body: { name?: string; description?: string }) => request<Collection>(`/api/v1/workspace/collections/${id}`, { method: 'PATCH', body }),
  deleteCollection: (id: number) => request<void>(`/api/v1/workspace/collections/${id}`, { method: 'DELETE' }),
  addCollectionItem: (id: number, offering_id: number) => request<CollectionItem>(`/api/v1/workspace/collections/${id}/items`, { method: 'POST', body: { offering_id } }),
  removeCollectionItem: (id: number, offeringId: number) => request<void>(`/api/v1/workspace/collections/${id}/items/${offeringId}`, { method: 'DELETE' }),

  bookmarks: () => request<Bookmark[]>('/api/v1/workspace/bookmarks'),
  addBookmark: (offering_id: number) => request<Bookmark>('/api/v1/workspace/bookmarks', { method: 'POST', body: { offering_id } }),
  removeBookmark: (offeringId: number) => request<void>(`/api/v1/workspace/bookmarks/${offeringId}`, { method: 'DELETE' }),

  notes: (offering_id?: number) => request<Note[]>(`/api/v1/workspace/notes${qs({ offering_id })}`),
  createNote: (body: { offering_id?: number; title: string; body: string }) => request<Note>('/api/v1/workspace/notes', { method: 'POST', body }),
  updateNote: (id: number, body: { title?: string; body?: string }) => request<Note>(`/api/v1/workspace/notes/${id}`, { method: 'PATCH', body }),
  deleteNote: (id: number) => request<void>(`/api/v1/workspace/notes/${id}`, { method: 'DELETE' }),

  tags: () => request<Tag[]>('/api/v1/workspace/tags'),
  createTag: (name: string) => request<Tag>('/api/v1/workspace/tags', { method: 'POST', body: { name } }),
  deleteTag: (id: number) => request<void>(`/api/v1/workspace/tags/${id}`, { method: 'DELETE' }),
  offeringTags: (offering_id?: number) => request<OfferingTag[]>(`/api/v1/workspace/offering-tags${qs({ offering_id })}`),
  addOfferingTag: (offering_id: number, tag_id: number) => request<OfferingTag>('/api/v1/workspace/offering-tags', { method: 'POST', body: { offering_id, tag_id } }),
  removeOfferingTag: (id: number) => request<void>(`/api/v1/workspace/offering-tags/${id}`, { method: 'DELETE' }),

  savedOfferings: (q?: string) => request<{ items: SavedOffering[]; total: number }>(`/api/v1/workspace/saved-offerings${qs({ q })}`),

  apiConfigs: () => request<ApiConfig[]>('/api/v1/workspace/api-configs'),
  createApiConfig: (body: Partial<ApiConfig> & { provider_name: string }) => request<ApiConfig>('/api/v1/workspace/api-configs', { method: 'POST', body }),
  updateApiConfig: (id: number, body: Partial<ApiConfig>) => request<ApiConfig>(`/api/v1/workspace/api-configs/${id}`, { method: 'PATCH', body }),
  deleteApiConfig: (id: number) => request<void>(`/api/v1/workspace/api-configs/${id}`, { method: 'DELETE' }),

  // V3 projects & advisor
  projects: (status?: string) => request<Project[]>(`/api/v1/projects${qs({ status })}`),
  createProject: (body: { name: string; description?: string }) => request<Project>('/api/v1/projects', { method: 'POST', body }),
  project: (id: number) => request<Project>(`/api/v1/projects/${id}`),
  updateProject: (id: number, body: { name?: string; description?: string }) => request<Project>(`/api/v1/projects/${id}`, { method: 'PATCH', body }),
  archiveProject: (id: number) => request<Project>(`/api/v1/projects/${id}/archive`, { method: 'POST' }),
  restoreProject: (id: number) => request<Project>(`/api/v1/projects/${id}/restore`, { method: 'POST' }),
  deleteProject: (id: number) => request<void>(`/api/v1/projects/${id}`, { method: 'DELETE' }),
  saveRequirements: (id: number, body: Requirements) => request<ProjectProfile>(`/api/v1/projects/${id}/requirements`, { method: 'POST', body }),
  profiles: (id: number) => request<ProjectProfile[]>(`/api/v1/projects/${id}/profiles`),
  evidence: (id: number) => request<Array<{ id: number; filename: string; file_type: string; size_bytes: number; evidence: any[]; missing: string[]; contradictions: string[]; ai_assisted: boolean; ai_warnings?: string[] }>>(`/api/v1/projects/${id}/evidence`),
  analyzeText: (id: number, body: {
    description: string; use_ai_assisted?: boolean; consent_to_external?: boolean; ai_provider?: string;
  }) => request<ImportResult>(`/api/v1/projects/${id}/analyze-text`, { method: 'POST', body }),
  importDocument: async (id: number, file: File, options: {
    use_ai_assisted?: boolean; consent_to_external?: boolean; ai_provider?: string;
  } = {}): Promise<ImportResult> => {
    const form = new FormData()
    form.append('file', file)
    const headers: Record<string, string> = {}
    const token = getToken()
    if (token) headers.Authorization = `Bearer ${token}`
    const query = qs(options)
    const res = await fetch(`/api/v1/projects/${id}/import${query}`, { method: 'POST', headers, body: form })
    const data = await res.json().catch(() => ({}))
    if (!res.ok) throw new Error(data?.error?.message || `Request failed (${res.status})`)
    return data as ImportResult
  },
  confirmProfile: (id: number, profileId: number, body: { answers: Record<string, unknown>; confirm: boolean }) =>
    request<ProjectProfile>(`/api/v1/projects/${id}/profiles/${profileId}/confirm`, { method: 'POST', body }),
  recommendations: (id: number) => request<Recommendation[]>(`/api/v1/projects/${id}/recommendations`),
  createRecommendation: (id: number, body: {
    mode: RecommendationMode; usage?: UsageAssumptions; weights?: Record<string, number>;
    confirm_requirements?: boolean;
  }) => request<Recommendation>(`/api/v1/projects/${id}/recommendations`, { method: 'POST', body }),
  compareRecommendation: (id: number, recId: number, offering_ids: number[]) =>
    request<{ comparison: RecommendationCandidate[] }>(`/api/v1/projects/${id}/recommendations/${recId}/compare`, { method: 'POST', body: { offering_ids } }),
  costEstimate: (offering_id: number, usage: UsageAssumptions) =>
    request<{ offering_id: number; estimate: any }>('/api/v1/advisor/cost-estimate', { method: 'POST', body: { offering_id, usage } }),

  // V4 community
  community: (params: Record<string, string | number | boolean | undefined> = {}) =>
    request<{ items: CommunityContribution[]; total: number; page: number; page_size: number }>(`/api/v1/community/contributions${qs(params)}`),
  myContributions: () => request<CommunityContribution[]>('/api/v1/community/mine'),
  contributionRevisions: (id: number) => request<Array<{ revision_number: number; editor_id: number; snapshot: Record<string, unknown>; reason?: string | null; created_at: string }>>(`/api/v1/community/contributions/${id}/revisions`),
  createContribution: (body: Record<string, unknown>) => request<CommunityContribution>('/api/v1/community/contributions', { method: 'POST', body }),
  updateContribution: (id: number, body: Record<string, unknown>) => request<CommunityContribution>(`/api/v1/community/contributions/${id}`, { method: 'PATCH', body }),
  deleteContribution: (id: number) => request<void>(`/api/v1/community/contributions/${id}`, { method: 'DELETE' }),
  voteContribution: (id: number, value: -1 | 1) => request<{ contribution_id: number; value: number }>(`/api/v1/community/contributions/${id}/vote`, { method: 'POST', body: { value } }),
  comments: (id: number) => request<CommunityComment[]>(`/api/v1/community/contributions/${id}/comments`),
  addComment: (id: number, body: string) => request<CommunityComment>(`/api/v1/community/contributions/${id}/comments`, { method: 'POST', body: { body } }),
  reportContribution: (id: number, reason: string, details?: string) => request<{ id: number; status: string }>(`/api/v1/community/contributions/${id}/reports`, { method: 'POST', body: { reason, details } }),
  saveDiscovery: (collection_id: number, contribution_id: number) => request<{ private: boolean }>(`/api/v1/workspace/collections/${collection_id}/discoveries/${contribution_id}`, { method: 'POST' }),
  savedDiscoveries: (collection_id: number) => request<CommunityContribution[]>(`/api/v1/workspace/collections/${collection_id}/discoveries`),
  removeSavedDiscovery: (collection_id: number, contribution_id: number) => request<void>(`/api/v1/workspace/collections/${collection_id}/discoveries/${contribution_id}`, { method: 'DELETE' }),
  createReview: (body: { target_type: string; target_id: number; rating: number; body: string }) => request<{ id: number; status: string; subjective: boolean }>('/api/v1/community/reviews', { method: 'POST', body }),
  reviews: (target_type: string, target_id: number) => request<CommunityReview[]>(`/api/v1/community/reviews${qs({ target_type, target_id })}`),
  markReviewHelpful: (id: number) => request<{ review_id: number; helpful_count: number }>(`/api/v1/community/reviews/${id}/helpful`, { method: 'POST' }),
  publicCollections: (q?: string) => request<{ items: PublicCollection[]; total: number; page: number; page_size: number }>(`/api/v1/community/collections${qs({ q })}`),
  publishCollection: (id: number, body: { title: string; public_description?: string; offering_ids: number[] }) => request<PublicCollection>(`/api/v1/workspace/collections/${id}/publish`, { method: 'POST', body }),
  ownedPublication: (id: number) => request<PublicCollection>(`/api/v1/workspace/collections/${id}/publication`),
  unpublishCollection: (id: number) => request<void>(`/api/v1/workspace/collections/${id}/publish`, { method: 'DELETE' }),
  moderationDashboard: () => request<any>('/api/v1/admin/community/moderation'),
  moderateContribution: (id: number, body: { decision: string; note?: string; verification_status?: string }) => request<CommunityContribution>(`/api/v1/admin/community/contributions/${id}/decision`, { method: 'POST', body }),
  moderateReview: (id: number, body: { decision: string; note?: string }) => request<any>(`/api/v1/admin/community/reviews/${id}/decision`, { method: 'POST', body }),
  decideReport: (id: number, body: { decision: string; note?: string }) => request<any>(`/api/v1/admin/community/reports/${id}/decision`, { method: 'POST', body }),
  moderationActions: () => request<any[]>('/api/v1/admin/community/actions'),

  // V5 Benchmark Laboratory
  benchmarks: () => request<BenchmarkDefinition[]>('/api/v1/benchmarks'),
  benchmark: (id: number) => request<BenchmarkDefinition>(`/api/v1/benchmarks/${id}`),
  createBenchmark: (body: Record<string, unknown>) => request<BenchmarkDefinition>('/api/v1/benchmarks', { method: 'POST', body }),
  estimateBenchmark: (id: number) => request<any>(`/api/v1/benchmarks/${id}/estimate`, { method: 'POST' }),
  benchmarkRuns: (id: number) => request<BenchmarkRun[]>(`/api/v1/benchmarks/${id}/runs`),
  startBenchmark: (id: number, body: { confirm_execution_and_budget: boolean; use_cached_result?: boolean }) => request<BenchmarkRun & { estimate: any; worker_command: string }>(`/api/v1/benchmarks/${id}/runs`, { method: 'POST', body }),
  benchmarkRun: (id: number) => request<BenchmarkRun & { configuration: any; results: any[] }>(`/api/v1/benchmarks/runs/${id}`),
  cancelBenchmarkRun: (id: number) => request<any>(`/api/v1/benchmarks/runs/${id}/cancel`, { method: 'POST' }),
  publishBenchmarkSummary: (id: number) => request<{ contribution_id: number; status: string; note: string }>(`/api/v1/benchmarks/runs/${id}/publish-community`, { method: 'POST' }),
}

export type Page<T> = { items: T[]; total: number; page: number; page_size: number; pages: number }
export type Category = { id: number; slug: string; name: string; description?: string | null }
export type Provider = {
  id: number; name: string; slug: string; description?: string | null;
  website_url?: string | null; documentation_url?: string | null; signup_url?: string | null;
  authentication_type?: string | null; created_at: string; updated_at: string;
  snapshots?: Snapshot[];
}
export type Model = {
  id: number; name: string; slug: string; model_family?: string | null; description?: string | null;
  developer?: string | null; supported_modalities?: string[] | null; capabilities?: string[] | null;
  license?: string | null; is_open_weight?: boolean | null; categories: string[]; created_at: string; updated_at: string;
  snapshots?: Snapshot[];
}
export type Offering = {
  id: number; provider_id: number; model_id: number; provider_name: string; model_name: string; slug: string;
  model_version?: string | null; api_endpoint?: string | null; deployment_type?: string | null;
  context_window?: number | null; supported_languages?: string[] | null; input_price?: number | null; output_price?: number | null;
  pricing_unit?: string | null; currency?: string | null; free_tier_available?: boolean | null; free_tier_type?: string | null;
  free_tier_conditions?: string | null; requests_per_minute?: number | null; tokens_per_minute?: number | null;
  max_request_tokens?: number | null; max_output_tokens?: number | null; hardware_requirements?: string | null;
  region_restrictions?: string[] | null; tool_calling?: boolean | null; structured_output?: boolean | null;
  documentation_url?: string | null; availability_status?: string | null; last_verified_at?: string | null;
  created_at: string; updated_at: string; snapshots?: Snapshot[];
}
export type Snapshot = {
  id: number; entity_type: string; entity_id: number; source_id?: number | null; source_name?: string | null; source_url?: string | null;
  observed_at?: string | null; verification_status?: string | null; payload?: Record<string, unknown> | null; notes?: string | null;
}
export type User = { id: number; email: string; display_name?: string | null; role: 'user' | 'admin'; is_active: boolean; created_at: string }
export type AuthResponse = { access_token: string; token_type: string; user: User }
export type Collection = { id: number; name: string; description?: string | null; created_at: string; updated_at: string; item_count: number }
export type CollectionItem = { id: number; offering_id: number; created_at: string }
export type CollectionDetail = Collection & { items: CollectionItem[] }
export type Bookmark = { id: number; offering_id: number; created_at: string }
export type Note = { id: number; offering_id?: number | null; title: string; body: string; created_at: string; updated_at: string }
export type Tag = { id: number; name: string }
export type OfferingTag = { id: number; offering_id: number; tag_id: number; tag_name: string }
export type ApiConfig = { id: number; provider_name: string; model_name?: string | null; endpoint?: string | null; documentation_url?: string | null; env_var_name?: string | null; notes?: string | null; created_at: string; updated_at: string }
export type SavedOffering = { offering_id: number; model_name: string; provider_name: string; model_version?: string | null; deployment_type?: string | null; bookmarked: boolean }
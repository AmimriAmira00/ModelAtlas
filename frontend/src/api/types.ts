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
  freshness?: string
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

// V3 Intelligent Project Advisor
export type ProjectStatus = 'active' | 'archived'
export type RequirementOrigin = 'explicit' | 'inferred' | 'user' | 'ai_assisted'
export type RecommendationMode = 'zero_api_budget' | 'balanced' | 'quality_first' | 'speed_first' | 'privacy_first' | 'local_only' | 'hybrid' | 'production_reliability'
export type Project = {
  id: number; name: string; description?: string | null; status: ProjectStatus;
  created_at: string; updated_at: string; archived_at?: string | null;
  latest_profile_version: number; recommendation_count: number;
}
export type Requirements = {
  objectives?: string | null; tech_stack?: string[]; features?: string[];
  required_tasks?: string[]; input_modalities?: string[]; output_modalities?: string[];
  programming_languages?: string[]; existing_integrations?: string[];
  deployment_type?: string | null; monthly_budget_usd?: number | null;
  zero_api_budget?: boolean | null; data_may_leave_local?: boolean | null;
  hardware_limitations?: string | null; expected_request_volume?: number | null;
  latency_requirement?: string | null; priority?: string | null;
  supported_human_languages?: string[]; required_capabilities?: string[];
  license_requirements?: string[]; provider_preferences?: string[];
}
export type EvidenceItem = { field: string; value: unknown; origin: RequirementOrigin; line: number; section?: string | null; snippet: string; pattern?: string | null }
export type Clarification = { field: string; question: string; reason: string; suggested_options: string[]; severity: string }
export type ProjectProfile = {
  id: number; project_id: number; version: number; source: RequirementOrigin; confirmed: boolean;
  requirements: Requirements; missing: string[]; contradictions: string[];
  clarifications: Clarification[]; extraction_version?: string | null; created_at: string;
}
export type ImportResult = {
  evidence_id: number; filename?: string; extraction_version: string; profile: ProjectProfile;
  evidence: EvidenceItem[]; missing: string[]; contradictions: string[];
  clarifications: Clarification[]; warnings: string[];
}
export type CostEstimate = {
  currency: string; effective_requests_per_month: number; total_input_tokens: number;
  total_output_tokens: number; input_cost_usd?: number | null; output_cost_usd?: number | null;
  api_cost_usd?: number | null; infrastructure_cost_usd: number;
  estimated_monthly_cost_usd?: number | null; uncertainty: string; note: string; price_known: boolean;
}
export type RecommendationCandidate = {
  id: number; offering_id: number; rank?: number | null; included: boolean;
  score?: number | null; provider?: string | null; model?: string | null;
  deployment_type?: string | null; pricing?: Record<string, unknown> | null;
  criteria_scores?: Record<string, number | null> | null;
  evidence_coverage?: { ratio: number; covered_criteria: string[]; missing_criteria: string[]; uncertainty: string } | null;
  explanation?: string | null; advantages: string[]; limitations: string[];
  cost_estimate?: CostEstimate | null; alternatives?: { cheaper_replacements: number[]; local_alternatives: number[] } | null;
  exclusion_reasons: string[]; documentation_url?: string | null; pricing_url?: string | null;
}
export type Recommendation = {
  id: number; project_id: number; profile_id: number; config_id: number; mode: RecommendationMode;
  scoring_version: string; catalog_snapshot: { version: string; offering_count: number; content_sha256: string };
  summary: {
    evaluated: number; included: number; excluded: number;
    unknown_critical_constraints: string[]; uncertainty_note: string; validation_plan: string[];
  };
  candidates: RecommendationCandidate[]; excluded: RecommendationCandidate[]; created_at: string;
}
export type UsageAssumptions = {
  input_tokens_per_request: number; output_tokens_per_request: number;
  requests_per_month: number; retry_rate: number; infrastructure_cost_usd: number;
}
export type ContributionKind = 'api_discovery' | 'free_tier' | 'local_model' | 'integration_example' | 'project_experience' | 'catalog_correction'
export type CommunityVerification = 'unverified' | 'source_linked' | 'disputed' | 'stale'
export type CommunityContribution = {
  id: number; owner_id: number; kind: ContributionKind; status: string;
  verification_status: CommunityVerification; title: string; description: string;
  provider_id?: number | null; provider_name?: string | null;
  model_id?: number | null; model_name?: string | null; offering_id?: number | null;
  deployment_type?: string | null; official_source_url?: string | null;
  category_slugs: string[]; tags: string[]; integration_instructions?: string | null;
  observed_limitations?: string | null; observed_at?: string | null;
  correction_field?: string | null; proposed_correction?: string | null;
  created_at: string; updated_at: string; published_at?: string | null;
  upvotes: number; downvotes: number; score: number; comment_count: number;
  popularity_note: string; fact_status_note: string;
}
export type CommunityComment = { id: number; owner_id: number; body: string; created_at: string }
export type CommunityReview = {
  id: number; owner_id: number; target_type: 'provider' | 'model' | 'offering';
  target_id: number; rating: number; body: string; subjective: true;
  helpful_count: number; created_at: string; note: string;
}
export type PublicCollection = {
  id: number; owner_id: number; title: string; public_description?: string | null;
  published_at: string; offerings: Array<{
    offering_id: number; offering_slug: string; provider_id: number; provider_name: string;
    model_id: number; model_name: string; deployment_type?: string | null; model_version?: string | null;
  }>;
}
export type BenchmarkDefinition = {
  id: number; name: string; description?: string | null; task_category: string;
  dataset_name: string; dataset_version: string; evaluation_method: string;
  models: Array<{ provider: string; model: string; model_version?: string | null; offering_id?: number | null; parameters: Record<string, unknown> }>;
  repetitions: number; max_execution_budget_usd: number; max_total_tokens: number;
  max_requests: number; created_at: string; updated_at: string;
  prompt_template?: string;
  cases?: Array<{ case_number: number; input: unknown; expected_output: unknown; evaluation_config: Record<string, unknown> }>;
}
export type BenchmarkRun = {
  id: number; benchmark_id: number; status: string; total_cases: number;
  completed_cases: number; estimated_cost_usd?: number | null; cost_estimate_known: boolean;
  max_execution_budget_usd: number; started_at?: string | null; completed_at?: string | null;
  cancelled_at?: string | null; summary?: Record<string, any> | null;
  created_at: string; config_hash: string; cached?: boolean;
}

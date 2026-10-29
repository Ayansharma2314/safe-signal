export type ViewKey = "overview" | "incidents" | "map" | "system";
export type PriorityBand = "P1" | "P2" | "P3" | "P4";
export type Severity = "S1" | "S2" | "S3" | "S4";
export type IncidentStatus = "new" | "acknowledged" | "in_progress" | "resolved" | "merged";
export type SourceKey = "operator" | "cctv" | "sensor" | "anpr" | "crowd";
export type ToastKind = "success" | "error" | "warning" | "info";

export interface Health {
  status: string;
  version: string;
  database: string;
  environment: string;
  llm: {
    enabled: boolean;
    configured: boolean;
    model: string | null;
  };
  autonomous_dispatch_enabled: boolean;
  traffic_control_enabled: boolean;
  time: string;
}

export interface CityConfig {
  name: string;
  short_name: string;
  center: { lat: number; lon: number };
  bbox: {
    min_lat: number;
    min_lon: number;
    max_lat: number;
    max_lon: number;
  };
}

export interface ScoringWeight {
  key: string;
  label: string;
  weight: number;
  percent: number;
}

export interface ScoringBand {
  key: PriorityBand;
  label: string;
  min: number;
}

export interface CategoryMeta {
  key: string;
  label: string;
  short: string;
  impact: number;
  baseline_severity: Severity;
}

export interface SourceMeta {
  key: SourceKey;
  label: string;
  short: string;
  reliability: number;
}

export interface StatusMeta {
  key: IncidentStatus;
  label: string;
  color: string;
}

export interface SeverityMeta {
  key: Severity;
  label: string;
  rank: number;
  color: string;
}

export interface ResolutionCode {
  code: string;
  label: string;
}

export interface AppConfig {
  app: {
    name: string;
    version: string;
    environment: string;
    demo_enabled: boolean;
  };
  city: CityConfig;
  llm: {
    enabled: boolean;
    configured: boolean;
    model: string;
    base_host: string;
    purpose: string;
  };
  scoring: {
    model_version: string;
    critical_floor: number;
    weights: ScoringWeight[];
    bands: ScoringBand[];
  };
  dedupe: {
    radius_meters: number;
    window_minutes: number;
    review_threshold: number;
    auto_link_threshold: number;
    min_text_similarity_for_review: number;
  };
  taxonomy: {
    categories: CategoryMeta[];
    sources: SourceMeta[];
    statuses: StatusMeta[];
    severities: SeverityMeta[];
    resolution_codes: ResolutionCode[];
  };
  guarantees: {
    autonomous_dispatch_enabled: boolean;
    traffic_control_enabled: boolean;
    llm_can_set_priority: boolean;
    human_review_required: boolean;
  };
}

export interface DashboardSummary {
  active_count: number;
  unacknowledged: number;
  p1_count: number;
  p2_count: number;
  awaiting_review: number;
  resolved_today: number;
  briefs_ready: number;
  oldest_open_minutes: number | null;
  by_status: Record<string, number>;
  by_category: Array<{ category: string; label: string; count: number }>;
  bands: Record<PriorityBand, { label: string; count: number }>;
  generated_at: string;
}

export interface PriorityInfo {
  score: number;
  band: PriorityBand;
  band_label: string;
  effective_band: PriorityBand;
  effective_band_label: string;
  overridden: boolean;
  override_band: PriorityBand | null;
  override_reason: string | null;
  override_by: string | null;
  override_at: string | null;
  model_version: string | null;
}

export interface ConfidenceInfo {
  score: number;
  label: "high" | "moderate" | "low" | string;
  low_confidence_fields: string[];
}

export interface LocationInfo {
  text: string;
  label: string;
  lat: number | null;
  lon: number | null;
  precision: "exact" | "landmark" | "approximate" | string;
  sensitivity: number;
  confidence: number;
  notes: string[];
}

export interface PeopleInfo {
  bucket: string;
  label: string;
  count: number | null;
  trapped: boolean;
  injuries_reported: boolean;
}

export interface SourceInfo {
  key: SourceKey;
  label: string;
  short: string;
  reliability: number;
}

export interface FlagInfo {
  key: string;
  label: string;
  evidence?: string;
  source?: string;
}

export interface IncidentSummary {
  id: number;
  ref: string;
  title: string;
  summary: string;
  category: string;
  category_label: string;
  category_short: string;
  severity: Severity;
  severity_label: string;
  status: IncidentStatus;
  status_label: string;
  mode: string;
  priority: PriorityInfo;
  confidence: ConfidenceInfo;
  location: LocationInfo;
  people: PeopleInfo;
  source: SourceInfo;
  corroboration_count: number;
  report_count: number;
  flags: FlagInfo[];
  hazards: string[];
  is_ongoing: boolean;
  needs_emergency_services: boolean;
  has_brief: boolean;
  duplicate_suggestions: number;
  created_at: string;
  updated_at: string;
  reported_at: string;
  occurred_at: string | null;
  resolved_at: string | null;
  resolution: { code: string; label: string | null; note: string | null } | null;
  merged_into: { id: number; ref: string; title: string } | null;
  detail_loaded: boolean;
}

export interface PriorityFactor {
  key: string;
  label: string;
  weight: number;
  raw: number;
  points: number;
  evidence: string;
}

export interface ScoreBreakdown {
  model_version: string;
  score: number;
  band: PriorityBand;
  band_label: string;
  factors: PriorityFactor[];
  modifiers: Array<{
    key: string;
    label: string;
    points: number;
    detail: string;
  }>;
  explanation: string;
}

export interface ConfidenceFactor {
  key: string;
  label: string;
  weight: number;
  raw: number;
}

export interface ConfidenceDetail {
  score: number;
  label: string;
  factors: ConfidenceFactor[];
  low_confidence_fields: string[];
}

export interface ReportInfo {
  id: number;
  raw_text: string;
  source: SourceKey;
  source_label: string;
  source_short: string;
  reporter: string | null;
  received_at: string;
  extraction_method: string;
  confidence: number;
  client_ref: string | null;
  details: Record<string, unknown>;
}

export interface ChecklistItem {
  id: number;
  label: string;
  detail: string;
  status: "suggested" | "approved" | "done";
  source: string;
  position: number;
  completed_at: string | null;
}

export interface IncidentRef {
  id: number;
  ref: string;
  title: string;
  status: IncidentStatus;
  status_label: string;
  severity: Severity;
  band: PriorityBand;
  band_label: string;
  category: string;
  category_label: string;
  location_label: string;
  created_at: string;
}

export interface DuplicateLink {
  id: number;
  direction: "outgoing" | "incoming";
  score: number;
  score_percent: number;
  reasons: string[];
  status: "suggested" | "accepted" | "rejected";
  created_at: string;
  decided_by: string | null;
  decided_at: string | null;
  other: IncidentRef | null;
}

export interface AiBrief {
  summary: string;
  uncertainties: string[];
  source: string;
  model: string | null;
  error: string | null;
  prompt_version: string;
  generated_at: string;
  generated_by: string;
  review_state: string;
  disclaimer: string;
}

export interface SignalDetail {
  flag: string;
  label: string;
  evidence: string;
  source: string;
}

export interface ExtractionProvenance {
  method: string;
  model: string | null;
  latency_ms: number | null;
  fallback_reason: string | null;
  category_source: string;
  severity_notes: string[];
  uncertainties: string[];
  ignored_fields: string[];
  location_notes: string[];
  signal_details: SignalDetail[];
}

export interface AuditEvent {
  id: number;
  action: string;
  message: string;
  actor: string;
  actor_kind: string;
  detail: Record<string, unknown>;
  created_at: string;
}

export interface IncidentDetail extends IncidentSummary {
  score_breakdown: ScoreBreakdown;
  confidence_detail: ConfidenceDetail;
  reports: ReportInfo[];
  checklist: ChecklistItem[];
  duplicate_links: DuplicateLink[];
  incoming_duplicates: DuplicateLink[];
  ai_brief: AiBrief | null;
  extraction: ExtractionProvenance;
  audit: AuditEvent[];
}

export interface IncidentsResponse {
  items: IncidentSummary[];
  total: number;
  limit: number;
  offset: number;
  generated_at: string;
}

export interface MapPoint {
  id: number;
  ref: string;
  title: string;
  category: string;
  category_label: string;
  severity: Severity;
  status: IncidentStatus;
  band: PriorityBand;
  band_label: string;
  score: number;
  lat: number;
  lon: number;
  location_label: string;
  location_precision: string;
  people_bucket: string;
  duplicate_suggestions: number;
  is_ongoing: boolean;
  created_at: string;
}

export interface MapData {
  points: MapPoint[];
  bounds: {
    min_lat: number;
    max_lat: number;
    min_lon: number;
    max_lon: number;
  };
  center: { lat: number; lon: number };
  district: string;
  generated_at: string;
}

export interface SampleAlert {
  id: string;
  label: string;
  source: SourceKey;
  text: string;
  location_text: string;
}

export interface IngestPayload {
  text: string;
  source: SourceKey;
  reporter?: string | null;
  location_text?: string | null;
  lat?: number | null;
  lon?: number | null;
  people_hint?: number | null;
  severity_hint?: Severity | null;
}

export interface IngestResponse {
  incident: IncidentDetail;
  created: boolean;
  auto_linked: boolean;
  idempotent_replay: boolean;
  duplicate: {
    auto_linked: boolean;
    of_ref?: string;
    score: number;
    reasons: string[];
  } | null;
  warnings: string[];
  triage: {
    extraction_method: string;
    model: string | null;
    llm_fallback: boolean;
    fallback_reason: string | null;
    category: string;
    severity: Severity;
    priority: { score: number; band: PriorityBand; band_label: string | null };
    confidence: ConfidenceDetail;
    location_precision: string;
  };
}

export interface SimulateResponse {
  created: Array<{
    ref: string;
    id: number;
    title: string;
    band: PriorityBand;
    score: number;
    auto_linked: boolean;
    duplicate_score: number | null;
  }>;
  message: string;
}

export interface DuplicateDecisionResponse {
  decision: "accepted" | "rejected";
  merged_into?: string;
  incident: IncidentDetail;
}

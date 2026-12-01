export type Severity = 'Critical' | 'High' | 'Medium' | 'Low';
export type PriorityLevel = 'Critical' | 'High' | 'Medium' | 'Low';
export type InterventionStatus = 'Planned' | 'In progress' | 'Completed' | 'Monitoring';

export interface PriorityFactor {
  name: string;
  weight: number;
  raw_value: string;
  score_contribution: number;
  explanation: string;
}

export interface Complaint {
  id: string;
  title: string;
  description: string;
  category: string;
  severity: Severity;
  status: string;
  ward: string;
  latitude: number;
  longitude: number;
  submitted_at: string;
  cluster_id: string | null;
  is_recurring: boolean;
  ai_metadata: Record<string, unknown>;
  is_demo: boolean;
}

export interface SimilarComplaintMatch {
  complaint_id: string;
  title: string;
  ward: string;
  category: string;
  cluster_id: string | null;
  similarity_score: number;
  semantic_score: number;
  geo_score: number;
  category_compatible: boolean;
  distance_km: number;
  reason: string;
}

export interface ComplaintCreatePayload {
  title: string;
  description: string;
  category: string;
  ward: string;
  latitude: number;
  longitude: number;
  severity: Severity;
  submitted_at?: string;
}

export interface ComplaintCreateResponse {
  complaint: Complaint;
  ai_extraction: {
    category: string;
    issue_type: string;
    severity: string;
    short_summary: string;
    relevant_infrastructure: string;
    relevant_keywords: string[];
    location_context: string;
    possible_urgency: string;
    analysis_mode: string;
    model_name: string;
  };
  similar_matches: SimilarComplaintMatch[];
  assigned_cluster_id: string | null;
  cluster_assignment_note: string;
  duplicate_suspected: boolean;
  duplicate_of: string | null;
  duplicate_note: string;
}

export interface ProbableCauseHypothesis {
  hypothesis: string;
  likelihood: string;
  explanation: string;
  requires_field_verification: boolean;
}

export interface EvidenceItem {
  complaint_id: string;
  excerpt: string;
  supports_hypothesis: string;
  verified: boolean;
  excerpt_verified: boolean;
  complaint_status: string | null;
  reported_at: string | null;
}

export interface PreventiveActionSuggestion {
  action_title: string;
  action_description: string;
  suggested_department: string;
  priority: PriorityLevel;
  estimated_effort: string;
  expected_observable_outcome: string;
  monitoring_metric: string;
}

export interface RootCauseAnalysis {
  id: number;
  cluster_id: string;
  summary: string;
  probable_causes: ProbableCauseHypothesis[];
  evidence: EvidenceItem[];
  confidence: string;
  contributing_factors: string[];
  recommended_investigations: string[];
  recommendations: PreventiveActionSuggestion[];
  urgency: string;
  analysis_limitations: string;
  analysis_mode: string;
  model_name: string;
  created_at: string;
  evidence_total: number;
  evidence_verified_count: number;
  evidence_validation_note: string;
}

export interface Intervention {
  id: string;
  cluster_id: string;
  cluster_title?: string | null;
  title: string;
  description: string;
  department: string;
  responsible_officer: string;
  priority: PriorityLevel;
  due_date: string;
  status: InterventionStatus;
  expected_outcome: string;
  monitoring_metric: string;
  created_at: string;
  completed_at: string | null;
  is_demo: boolean;
}

export interface ClusterSummary {
  id: string;
  title: string;
  category: string;
  ward: string;
  latitude: number;
  longitude: number;
  created_at: string;
  updated_at: string;
  priority_score: number;
  priority_level: PriorityLevel;
  priority_factors: PriorityFactor[];
  status: string;
  total_complaints: number;
  recurrence_count: number;
  first_reported_date: string | null;
  latest_reported_date: string | null;
  has_analysis: boolean;
  is_demo: boolean;
}

export interface ClusterDetail extends ClusterSummary {
  complaints: Complaint[];
  latest_analysis: RootCauseAnalysis | null;
  interventions: Intervention[];
  historical_pattern: { week: string; count: number }[];
}

export interface MonitoringTimelinePoint {
  date: string;
  complaint_count: number;
  period_type: string;
  notes: string;
  is_simulated: boolean;
}

export interface MonitoringClusterSummary {
  cluster_id: string;
  cluster_title: string;
  category: string;
  ward: string;
  intervention_id: string | null;
  intervention_title: string | null;
  intervention_status: string | null;
  intervention_date: string | null;
  complaints_before: number;
  complaints_after: number;
  estimated_change_pct: number;
  recurrence_trend: string;
  monitoring_period: string;
  contains_simulated_data: boolean;
  evidence_note: string;
  timeline: MonitoringTimelinePoint[];
}

export interface EarlyWarningReason {
  label: string;
  detail: string;
  points: number;
}

export interface EarlyWarning {
  cluster_id: string;
  cluster_title: string;
  category: string;
  ward: string;
  priority_level: PriorityLevel;
  risk_score: number;
  risk_level: PriorityLevel;
  risk_status: string;
  headline: string;
  reasons: EarlyWarningReason[];
  recommended_action: string;
  recommended_department: string;
  evidence_complaint_ids: string[];
  metrics: Record<string, number>;
  post_intervention_recurrence: boolean;
  intervention_id: string | null;
  intervention_title: string | null;
  intervention_status: string | null;
  is_demo: boolean;
}

export interface EarlyWarningSummary {
  total: number;
  critical: number;
  high: number;
  medium: number;
  low: number;
}

export interface EarlyWarningList {
  generated_at: string;
  summary: EarlyWarningSummary;
  warnings: EarlyWarning[];
}

export interface PendingActionItem {
  id: string;
  cluster_id: string;
  cluster_title: string | null;
  title: string;
  department: string;
  responsible_officer: string;
  due_date: string;
  status: string;
  days_until_due: number;
  overdue: boolean;
}

export interface InterventionEvent {
  id: number;
  intervention_id: string;
  event_type: string;
  from_status: string | null;
  to_status: string | null;
  note: string;
  actor: string;
  created_at: string;
}

export interface DashboardStats {
  total_grievances: number;
  recurring_complaints: number;
  recurring_percentage: number;
  active_clusters: number;
  high_priority_issues: number;
  resolved_complaints: number;
  resolution_rate: number;
  reopened_complaints: number;
  recurrence_rate: number;
  complaints_over_time: { date: string; total: number; recurring: number }[];
  complaints_by_category: { category: string; count: number }[];
  recurring_vs_non_recurring: { name: string; value: number }[];
  priority_distribution: { level: string; count: number }[];
  intervention_effectiveness: { status: string; count: number }[];
  recent_complaints: Complaint[];
  top_priority_clusters: ClusterSummary[];
  early_warning_summary: EarlyWarningSummary;
  early_warnings: EarlyWarning[];
  pending_actions: PendingActionItem[];
  pending_action_summary: {
    total_pending: number;
    overdue: number;
    due_this_week: number;
    in_progress: number;
    planned: number;
  };
  ai_status: {
    ai_enabled: boolean;
    model: string;
    similarity_engine: string;
    message: string;
  };
}

import type {
  ClusterDetail,
  ClusterSummary,
  Complaint,
  ComplaintCreatePayload,
  ComplaintCreateResponse,
  DashboardStats,
  EarlyWarningList,
  Intervention,
  InterventionEvent,
  InterventionStatus,
  MonitoringClusterSummary,
  PriorityLevel,
  RootCauseAnalysis,
} from '../types';

const API_BASE = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/$/, '');

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const url = `${API_BASE}${path}`;
  const res = await fetch(url, {
    headers: {
      'Content-Type': 'application/json',
      ...(options?.headers || {}),
    },
    ...options,
  });

  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      detail = body.detail || body.message || detail;
    } catch {
      // ignore json parse error
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export const api = {
  getDashboardStats: () => request<DashboardStats>('/api/dashboard/stats'),

  getComplaints: (params?: {
    search?: string;
    category?: string;
    status?: string;
    severity?: string;
    cluster_id?: string;
  }) => {
    const qs = new URLSearchParams();
    if (params?.search) qs.set('search', params.search);
    if (params?.category && params.category !== 'All') qs.set('category', params.category);
    if (params?.status && params.status !== 'All') qs.set('status', params.status);
    if (params?.severity && params.severity !== 'All') qs.set('severity', params.severity);
    if (params?.cluster_id) qs.set('cluster_id', params.cluster_id);
    const query = qs.toString();
    return request<Complaint[]>(`/api/complaints${query ? `?${query}` : ''}`);
  },

  createComplaint: (payload: ComplaintCreatePayload) =>
    request<ComplaintCreateResponse>('/api/complaints', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  updateComplaint: (id: string, payload: Partial<Complaint>) =>
    request<Complaint>(`/api/complaints/${id}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),

  updateComplaintStatus: (id: string, status: string) =>
    request<Complaint>(`/api/complaints/${id}/status`, {
      method: 'PATCH',
      body: JSON.stringify({ status }),
    }),

  getClusters: (params?: { category?: string; priority_level?: string; status?: string }) => {
    const qs = new URLSearchParams();
    if (params?.category && params.category !== 'All') qs.set('category', params.category);
    if (params?.priority_level && params.priority_level !== 'All') qs.set('priority_level', params.priority_level);
    if (params?.status && params.status !== 'All') qs.set('status', params.status);
    const query = qs.toString();
    return request<ClusterSummary[]>(`/api/clusters${query ? `?${query}` : ''}`);
  },

  getClusterDetail: (id: string) => request<ClusterDetail>(`/api/clusters/${id}`),

  analyzeCluster: (id: string) =>
    request<RootCauseAnalysis>(`/api/clusters/${id}/analyze`, {
      method: 'POST',
    }),

  getInterventions: (params?: { status?: string; cluster_id?: string }) => {
    const qs = new URLSearchParams();
    if (params?.status && params.status !== 'All') qs.set('status', params.status);
    if (params?.cluster_id) qs.set('cluster_id', params.cluster_id);
    const query = qs.toString();
    return request<Intervention[]>(`/api/interventions${query ? `?${query}` : ''}`);
  },

  createIntervention: (
    clusterId: string,
    payload: {
      title: string;
      description: string;
      department: string;
      responsible_officer: string;
      priority: PriorityLevel;
      due_date: string;
      status: InterventionStatus;
      expected_outcome?: string;
      monitoring_metric?: string;
    }
  ) =>
    request<Intervention>(`/api/clusters/${clusterId}/interventions`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  updateIntervention: (
    id: string,
    payload: Partial<{
      title: string;
      description: string;
      department: string;
      responsible_officer: string;
      priority: PriorityLevel;
      due_date: string;
      status: InterventionStatus;
    }>
  ) =>
    request<Intervention>(`/api/interventions/${id}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),

  getMonitoring: () => request<MonitoringClusterSummary[]>('/api/monitoring'),

  getEarlyWarnings: (params?: { limit?: number; risk_level?: string }) => {
    const qs = new URLSearchParams();
    if (params?.limit) qs.set('limit', String(params.limit));
    if (params?.risk_level && params.risk_level !== 'All') qs.set('risk_level', params.risk_level);
    const query = qs.toString();
    return request<EarlyWarningList>(`/api/early-warnings${query ? `?${query}` : ''}`);
  },

  getInterventionHistory: (id: string) =>
    request<InterventionEvent[]>(`/api/interventions/${id}/history`),

  verifyIntervention: (
    id: string,
    payload: { verified_by: string; outcome: string; note?: string }
  ) =>
    request<InterventionEvent[]>(`/api/interventions/${id}/verify`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
};

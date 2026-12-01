import React, { useEffect, useState } from 'react';
import { Plus, X, Calendar, Building2, UserCheck, History, ShieldCheck, CheckCircle2 } from 'lucide-react';
import { api } from '../services/api';
import type {
  ClusterSummary,
  Intervention,
  InterventionEvent,
  InterventionStatus,
  PriorityLevel,
} from '../types';
import { DemoBadge, LevelBadge, StatusBadge } from '../components/Badges';

interface PreventiveActionPlannerProps {
  onToast: (type: 'success' | 'error' | 'info', text: string) => void;
  onDataChanged: () => void;
  onOpenCluster: (clusterId: string) => void;
  presetClusterId?: string | null;
}

const STATUSES: ('All' | InterventionStatus)[] = ['All', 'Planned', 'In progress', 'Completed', 'Monitoring'];

export const PreventiveActionPlanner: React.FC<PreventiveActionPlannerProps> = ({
  onToast,
  onDataChanged,
  onOpenCluster,
  presetClusterId,
}) => {
  const [interventions, setInterventions] = useState<Intervention[]>([]);
  const [clusters, setClusters] = useState<ClusterSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [statusFilter, setStatusFilter] = useState<'All' | InterventionStatus>('All');
  const [showModal, setShowModal] = useState(false);
  const [expandedHistory, setExpandedHistory] = useState<string | null>(null);
  const [history, setHistory] = useState<Record<string, InterventionEvent[]>>({});
  const [verifying, setVerifying] = useState<Intervention | null>(null);
  const [verifyForm, setVerifyForm] = useState({
    verified_by: '',
    outcome: 'Partially effective',
    note: '',
  });

  const [form, setForm] = useState({
    cluster_id: '',
    title: '',
    description: '',
    department: 'Public Works Department (PWD)',
    responsible_officer: '',
    priority: 'High' as PriorityLevel,
    due_date: new Date(Date.now() + 14 * 86400000).toISOString().slice(0, 10),
    status: 'Planned' as InterventionStatus,
    expected_outcome: '',
    monitoring_metric: '',
  });

  const load = async () => {
    setLoading(true);
    try {
      const [ints, cls] = await Promise.all([
        api.getInterventions({ status: statusFilter }),
        api.getClusters(),
      ]);
      setInterventions(ints);
      setClusters(cls);
      if (!form.cluster_id && cls.length > 0) {
        setForm((p) => ({ ...p, cluster_id: cls[0].id }));
      }
    } catch (err) {
      onToast('error', err instanceof Error ? err.message : 'Failed to load interventions');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (!presetClusterId || clusters.length === 0) return;
    if (!clusters.some((c) => c.id === presetClusterId)) return;
    setForm((p) => ({ ...p, cluster_id: presetClusterId }));
    setShowModal(true);
  }, [presetClusterId, clusters]);

  useEffect(() => {
    load();
  }, [statusFilter]);

  const handleStatusUpdate = async (id: string, newStatus: InterventionStatus) => {
    try {
      const updated = await api.updateIntervention(id, { status: newStatus });
      setInterventions((prev) => prev.map((i) => (i.id === id ? updated : i)));
      onToast('success', `Intervention ${id} moved to ${newStatus}`);
      if (expandedHistory === id) {
        const events = await api.getInterventionHistory(id);
        setHistory((prev) => ({ ...prev, [id]: events }));
      }
      onDataChanged();
    } catch (err) {
      onToast('error', err instanceof Error ? err.message : 'Failed to update intervention');
    }
  };

  const toggleHistory = async (id: string) => {
    if (expandedHistory === id) {
      setExpandedHistory(null);
      return;
    }
    setExpandedHistory(id);
    if (!history[id]) {
      try {
        const events = await api.getInterventionHistory(id);
        setHistory((prev) => ({ ...prev, [id]: events }));
      } catch (err) {
        onToast('error', err instanceof Error ? err.message : 'Failed to load action history');
      }
    }
  };

  const handleVerify = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!verifying) return;
    try {
      const events = await api.verifyIntervention(verifying.id, verifyForm);
      setHistory((prev) => ({ ...prev, [verifying.id]: events }));
      onToast('success', `Verification recorded for ${verifying.id}`);
      setVerifying(null);
      setVerifyForm({ verified_by: '', outcome: 'Partially effective', note: '' });
      onDataChanged();
    } catch (err) {
      onToast('error', err instanceof Error ? err.message : 'Failed to record verification');
    }
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.createIntervention(form.cluster_id, {
        title: form.title,
        description: form.description,
        department: form.department,
        responsible_officer: form.responsible_officer,
        priority: form.priority,
        due_date: new Date(form.due_date).toISOString(),
        status: form.status,
        expected_outcome: form.expected_outcome,
        monitoring_metric: form.monitoring_metric,
      });
      setShowModal(false);
      setForm((p) => ({ ...p, title: '', description: '', responsible_officer: '' }));
      onToast('success', 'Preventive intervention created');
      load();
      onDataChanged();
    } catch (err) {
      onToast('error', err instanceof Error ? err.message : 'Failed to create intervention');
    }
  };

  return (
    <div className="space-y-5">
      {/* Header Bar */}
      <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          {STATUSES.map((st) => (
            <button
              key={st}
              onClick={() => setStatusFilter(st)}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium border transition-colors ${
                statusFilter === st
                  ? 'bg-teal-600 text-white border-teal-600'
                  : 'bg-white text-slate-600 border-slate-200 hover:bg-slate-50'
              }`}
            >
              {st}
            </button>
          ))}
        </div>

        <button
          onClick={() => setShowModal(true)}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-sm font-medium"
        >
          <Plus className="w-4 h-4" />
          New Preventive Intervention
        </button>
      </div>

      {/* Interventions Grid */}
      {loading ? (
        <div className="bg-white rounded-xl border border-slate-200 p-8 text-center text-sm text-slate-500">
          Loading preventive interventions...
        </div>
      ) : interventions.length === 0 ? (
        <div className="bg-white rounded-xl border border-slate-200 p-10 text-center text-sm text-slate-500">
          No interventions found for this status.
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
          {interventions.map((item) => (
            <div
              key={item.id}
              className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm flex flex-col justify-between space-y-4"
            >
              <div className="space-y-2.5">
                <div className="flex items-center justify-between gap-2 flex-wrap">
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-xs font-bold text-slate-600">{item.id}</span>
                    <LevelBadge level={item.priority} />
                    <StatusBadge status={item.status} />
                    {item.is_demo && <DemoBadge />}
                  </div>
                  <button
                    onClick={() => onOpenCluster(item.cluster_id)}
                    className="font-mono text-xs px-2 py-0.5 rounded bg-teal-50 text-teal-700 border border-teal-200 hover:bg-teal-100"
                  >
                    {item.cluster_id}
                  </button>
                </div>

                <h3 className="text-base font-semibold text-slate-900">{item.title}</h3>
                {item.cluster_title && (
                  <div className="text-xs text-slate-500">Cluster: {item.cluster_title}</div>
                )}
                <p className="text-xs text-slate-700 leading-relaxed">{item.description}</p>
              </div>

              <div className="space-y-3 pt-3 border-t border-slate-100 text-xs">
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-slate-600">
                  <div className="flex items-center gap-1.5">
                    <Building2 className="w-3.5 h-3.5 text-slate-400" />
                    <span className="truncate">{item.department}</span>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <UserCheck className="w-3.5 h-3.5 text-slate-400" />
                    <span className="truncate">{item.responsible_officer}</span>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <Calendar className="w-3.5 h-3.5 text-slate-400" />
                    <span>Due: {new Date(item.due_date).toLocaleDateString()}</span>
                  </div>
                </div>

                <div className="flex items-center justify-between gap-2 pt-1">
                  <span className="text-slate-500">Update Stage:</span>
                  <select
                    value={item.status}
                    onChange={(e) => handleStatusUpdate(item.id, e.target.value as InterventionStatus)}
                    className="px-2.5 py-1 text-xs border border-slate-200 rounded-md bg-white text-slate-800"
                  >
                    {STATUSES.filter((s) => s !== 'All').map((st) => (
                      <option key={st} value={st}>
                        {st}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="flex items-center gap-2 pt-1">
                  <button
                    onClick={() => {
                      setVerifying(item);
                      setVerifyForm({ verified_by: '', outcome: 'Partially effective', note: '' });
                    }}
                    className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-md border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 text-[11px] font-medium"
                  >
                    <ShieldCheck className="w-3.5 h-3.5 text-teal-600" /> Verify outcome
                  </button>
                  <button
                    onClick={() => toggleHistory(item.id)}
                    className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-md border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 text-[11px] font-medium"
                  >
                    <History className="w-3.5 h-3.5 text-slate-500" />
                    {expandedHistory === item.id ? 'Hide history' : 'Action history'}
                  </button>
                </div>

                {expandedHistory === item.id && (
                  <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 space-y-2.5">
                    <div className="text-[10px] font-semibold uppercase tracking-wide text-slate-500">
                      Audit trail (append-only)
                    </div>
                    {(history[item.id] || []).length === 0 ? (
                      <div className="text-[11px] text-slate-500">Loading history...</div>
                    ) : (
                      <ol className="space-y-2">
                        {(history[item.id] || []).map((ev) => (
                          <li key={ev.id} className="flex gap-2">
                            <span
                              className={`mt-1 w-1.5 h-1.5 rounded-full shrink-0 ${
                                ev.event_type === 'verification'
                                  ? 'bg-emerald-500'
                                  : ev.event_type === 'status_changed'
                                  ? 'bg-teal-500'
                                  : 'bg-slate-400'
                              }`}
                            />
                            <div className="min-w-0">
                              <div className="text-[11px] font-medium text-slate-800">
                                {ev.event_type.replace(/_/g, ' ')}
                                {ev.from_status && ev.to_status
                                  ? `: ${ev.from_status} → ${ev.to_status}`
                                  : ev.to_status
                                  ? ` (${ev.to_status})`
                                  : ''}
                              </div>
                              <div className="text-[11px] text-slate-600">{ev.note}</div>
                              <div className="text-[10px] text-slate-400">
                                {ev.actor} · {new Date(ev.created_at).toLocaleString()}
                              </div>
                            </div>
                          </li>
                        ))}
                      </ol>
                    )}
                  </div>
                )}
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Verification Modal */}
      {verifying && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label={`Record field verification for ${verifying.id}`}
          className="fixed inset-0 z-50 bg-slate-900/50 flex items-center justify-center p-4"
        >
          <div className="bg-white rounded-xl border border-slate-200 max-w-md w-full shadow-xl p-6">
            <div className="flex items-start justify-between pb-3 border-b border-slate-200">
              <div>
                <h3 className="text-base font-semibold text-slate-900 flex items-center gap-2">
                  <CheckCircle2 className="w-4 h-4 text-emerald-600" /> Record Field Verification
                </h3>
                <p className="text-[11px] text-slate-500 mt-1">
                  {verifying.id} · {verifying.title}
                </p>
              </div>
              <button
                type="button"
                onClick={() => setVerifying(null)}
                aria-label="Close field verification form"
                className="text-slate-400 hover:text-slate-600 rounded focus:outline-none focus-visible:ring-2 focus-visible:ring-teal-500"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <form onSubmit={handleVerify} className="mt-4 space-y-3.5">
              <div>
                <label htmlFor="verify-verified-by" className="block text-xs font-medium text-slate-700 mb-1">
                  Verified By *
                </label>
                <input
                  id="verify-verified-by"
                  required
                  minLength={2}
                  value={verifyForm.verified_by}
                  onChange={(e) => setVerifyForm({ ...verifyForm, verified_by: e.target.value })}
                  placeholder="e.g., Ward Inspector Raghav"
                  className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg"
                />
              </div>
              <div>
                <label htmlFor="verify-outcome" className="block text-xs font-medium text-slate-700 mb-1">
                  Observed Outcome
                </label>
                <select
                  id="verify-outcome"
                  value={verifyForm.outcome}
                  onChange={(e) => setVerifyForm({ ...verifyForm, outcome: e.target.value })}
                  className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg bg-white"
                >
                  {['Effective', 'Partially effective', 'Not effective', 'Inconclusive'].map((o) => (
                    <option key={o} value={o}>
                      {o}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label htmlFor="verify-note" className="block text-xs font-medium text-slate-700 mb-1">
                  Field Notes
                </label>
                <textarea
                  id="verify-note"
                  rows={3}
                  maxLength={1000}
                  value={verifyForm.note}
                  onChange={(e) => setVerifyForm({ ...verifyForm, note: e.target.value })}
                  placeholder="What did the site visit show? Any repeat complaints since completion?"
                  className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg"
                />
              </div>
              <p className="text-[11px] text-slate-500">
                Verification is logged as a dated event. It does not automatically mark the cluster resolved.
              </p>
              <div className="flex justify-end gap-2 pt-3 border-t border-slate-200">
                <button
                  type="button"
                  onClick={() => setVerifying(null)}
                  className="px-4 py-2 text-sm text-slate-600 hover:bg-slate-100 rounded-lg"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="px-4 py-2 text-sm font-medium bg-teal-600 hover:bg-teal-700 text-white rounded-lg"
                >
                  Save Verification
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Create Intervention Modal */}
      {showModal && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Create preventive intervention"
          className="fixed inset-0 z-50 bg-slate-900/50 flex items-center justify-center p-4"
        >
          <div className="bg-white rounded-xl border border-slate-200 max-w-xl w-full max-h-[90vh] overflow-y-auto shadow-xl p-6">
            <div className="flex items-center justify-between pb-3 border-b border-slate-200">
              <h3 className="text-base font-semibold text-slate-900">Create Preventive Intervention</h3>
              <button
                type="button"
                onClick={() => setShowModal(false)}
                aria-label="Close new intervention form"
                className="text-slate-400 hover:text-slate-600 rounded focus:outline-none focus-visible:ring-2 focus-visible:ring-teal-500"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <form onSubmit={handleCreate} className="mt-4 space-y-3.5">
              <div>
                <label htmlFor="intervention-cluster" className="block text-xs font-medium text-slate-700 mb-1">
                  Associated Issue Cluster *
                </label>
                <select
                  id="intervention-cluster"
                  required
                  value={form.cluster_id}
                  onChange={(e) => setForm({ ...form, cluster_id: e.target.value })}
                  className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg"
                >
                  {clusters.map((cl) => (
                    <option key={cl.id} value={cl.id}>
                      {cl.id} — {cl.title} ({cl.ward})
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label htmlFor="intervention-title" className="block text-xs font-medium text-slate-700 mb-1">
                  Intervention Title *
                </label>
                <input
                  id="intervention-title"
                  required
                  minLength={3}
                  value={form.title}
                  onChange={(e) => setForm({ ...form, title: e.target.value })}
                  placeholder="e.g., Culvert Desilting & Grate Replacement"
                  className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg"
                />
              </div>

              <div>
                <label htmlFor="intervention-description" className="block text-xs font-medium text-slate-700 mb-1">
                  Action Description *
                </label>
                <textarea
                  id="intervention-description"
                  required
                  minLength={5}
                  rows={3}
                  value={form.description}
                  onChange={(e) => setForm({ ...form, description: e.target.value })}
                  className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg"
                />
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label htmlFor="intervention-department" className="block text-xs font-medium text-slate-700 mb-1">
                    Assigned Department *
                  </label>
                  <input
                    id="intervention-department"
                    required
                    value={form.department}
                    onChange={(e) => setForm({ ...form, department: e.target.value })}
                    className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg"
                  />
                </div>
                <div>
                  <label htmlFor="intervention-officer" className="block text-xs font-medium text-slate-700 mb-1">
                    Responsible Officer *
                  </label>
                  <input
                    id="intervention-officer"
                    required
                    value={form.responsible_officer}
                    onChange={(e) => setForm({ ...form, responsible_officer: e.target.value })}
                    placeholder="e.g., A. Sharma (Exec. Engineer)"
                    className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg"
                  />
                </div>
              </div>

              <div className="grid grid-cols-3 gap-3">
                <div>
                  <label htmlFor="intervention-priority" className="block text-xs font-medium text-slate-700 mb-1">
                    Priority
                  </label>
                  <select
                    id="intervention-priority"
                    value={form.priority}
                    onChange={(e) => setForm({ ...form, priority: e.target.value as PriorityLevel })}
                    className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg"
                  >
                    {['Critical', 'High', 'Medium', 'Low'].map((p) => (
                      <option key={p} value={p}>
                        {p}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label htmlFor="intervention-status" className="block text-xs font-medium text-slate-700 mb-1">
                    Status
                  </label>
                  <select
                    id="intervention-status"
                    value={form.status}
                    onChange={(e) => setForm({ ...form, status: e.target.value as InterventionStatus })}
                    className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg"
                  >
                    {STATUSES.filter((s) => s !== 'All').map((s) => (
                      <option key={s} value={s}>
                        {s}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label htmlFor="intervention-due-date" className="block text-xs font-medium text-slate-700 mb-1">
                    Due Date
                  </label>
                  <input
                    id="intervention-due-date"
                    type="date"
                    required
                    value={form.due_date}
                    onChange={(e) => setForm({ ...form, due_date: e.target.value })}
                    className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg"
                  />
                </div>
              </div>

              <div className="flex justify-end gap-2 pt-3 border-t border-slate-200">
                <button
                  type="button"
                  onClick={() => setShowModal(false)}
                  className="px-4 py-2 text-sm text-slate-600 hover:bg-slate-100 rounded-lg"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="px-4 py-2 text-sm font-medium bg-teal-600 hover:bg-teal-700 text-white rounded-lg"
                >
                  Save Intervention
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};

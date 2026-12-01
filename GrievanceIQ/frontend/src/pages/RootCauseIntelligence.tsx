import React, { useEffect, useState } from 'react';
import {
  BrainCircuit,
  Sparkles,
  AlertTriangle,
  CheckCircle2,
  ClipboardPlus,
  Search,
  ShieldAlert,
  FileText,
  RefreshCw,
} from 'lucide-react';
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid } from 'recharts';
import { api } from '../services/api';
import type { ClusterDetail, ClusterSummary, PreventiveActionSuggestion } from '../types';
import { DemoBadge, LevelBadge, StatusBadge } from '../components/Badges';

interface RootCauseIntelligenceProps {
  selectedClusterId: string | null;
  onSelectCluster: (id: string) => void;
  onToast: (type: 'success' | 'error' | 'info', text: string) => void;
  onDataChanged: () => void;
  onOpenReport: (clusterId: string) => void;
}

export const RootCauseIntelligence: React.FC<RootCauseIntelligenceProps> = ({
  selectedClusterId,
  onSelectCluster,
  onToast,
  onDataChanged,
  onOpenReport,
}) => {
  const [clusters, setClusters] = useState<ClusterSummary[]>([]);
  const [detail, setDetail] = useState<ClusterDetail | null>(null);
  const [loadingList, setLoadingList] = useState(true);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [analyzing, setAnalyzing] = useState(false);
  const [savingActionIdx, setSavingActionIdx] = useState<number | null>(null);
  const [search, setSearch] = useState('');

  useEffect(() => {
    const loadClusters = async () => {
      setLoadingList(true);
      try {
        const list = await api.getClusters();
        setClusters(list);
        if (!selectedClusterId && list.length > 0) {
          onSelectCluster(list[0].id);
        }
      } catch (err) {
        onToast('error', err instanceof Error ? err.message : 'Failed to load clusters');
      } finally {
        setLoadingList(false);
      }
    };
    loadClusters();
  }, []);

  useEffect(() => {
    if (!selectedClusterId) return;
    const loadDetail = async () => {
      setLoadingDetail(true);
      try {
        const d = await api.getClusterDetail(selectedClusterId);
        setDetail(d);
      } catch (err) {
        onToast('error', err instanceof Error ? err.message : 'Failed to load cluster details');
      } finally {
        setLoadingDetail(false);
      }
    };
    loadDetail();
  }, [selectedClusterId]);

  const handleRunAnalysis = async () => {
    if (!detail) return;
    setAnalyzing(true);
    try {
      await api.analyzeCluster(detail.id);
      const updated = await api.getClusterDetail(detail.id);
      setDetail(updated);
      onToast('success', `Root-cause analysis updated for ${detail.id}`);
    } catch (err) {
      onToast('error', err instanceof Error ? err.message : 'Analysis failed');
    } finally {
      setAnalyzing(false);
    }
  };

  const handleSaveSuggestionAsIntervention = async (
    action: PreventiveActionSuggestion,
    idx: number
  ) => {
    if (!detail) return;
    setSavingActionIdx(idx);
    try {
      const due = new Date();
      due.setDate(due.getDate() + 14);
      await api.createIntervention(detail.id, {
        title: action.action_title,
        description: action.action_description,
        department: action.suggested_department,
        responsible_officer: 'Assigned Ward Engineer',
        priority: action.priority,
        due_date: due.toISOString(),
        status: 'Planned',
        expected_outcome: action.expected_observable_outcome,
        monitoring_metric: action.monitoring_metric,
      });
      const updated = await api.getClusterDetail(detail.id);
      setDetail(updated);
      onToast('success', `Saved "${action.action_title}" to Preventive Action Planner`);
      onDataChanged();
    } catch (err) {
      onToast('error', err instanceof Error ? err.message : 'Failed to save intervention');
    } finally {
      setSavingActionIdx(null);
    }
  };

  const filteredClusters = clusters.filter((c) => {
    if (!search.trim()) return true;
    const q = search.toLowerCase();
    return (
      c.id.toLowerCase().includes(q) ||
      c.title.toLowerCase().includes(q) ||
      c.ward.toLowerCase().includes(q) ||
      c.category.toLowerCase().includes(q)
    );
  });

  const analysis = detail?.latest_analysis;

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
      {/* Left Column: Cluster List */}
      <div className="lg:col-span-4 space-y-3">
        <div className="bg-white rounded-xl border border-slate-200 p-3 shadow-sm">
          <div className="relative">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Filter clusters by ward, ID, category..."
              className="w-full pl-9 pr-3 py-2 text-sm border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500"
            />
          </div>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 shadow-sm divide-y divide-slate-100 max-h-[calc(100vh-220px)] overflow-y-auto">
          {loadingList ? (
            <div className="p-6 text-center text-sm text-slate-500">Loading issue clusters...</div>
          ) : filteredClusters.length === 0 ? (
            <div className="p-6 text-center text-sm text-slate-500">No clusters match filter.</div>
          ) : (
            filteredClusters.map((cl) => {
              const active = cl.id === selectedClusterId;
              return (
                <button
                  key={cl.id}
                  onClick={() => onSelectCluster(cl.id)}
                  className={`w-full text-left p-4 transition-colors ${
                    active ? 'bg-teal-50/70 border-l-4 border-l-teal-600' : 'hover:bg-slate-50'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono text-xs font-bold text-teal-700">{cl.id}</span>
                    <div className="flex items-center gap-1.5">
                      <LevelBadge level={cl.priority_level} />
                      <span className="text-xs font-bold text-slate-800">{cl.priority_score}</span>
                    </div>
                  </div>
                  <div className="text-sm font-semibold text-slate-900 mt-1.5 line-clamp-2">{cl.title}</div>
                  <div className="text-xs text-slate-500 mt-1 flex items-center justify-between">
                    <span>{cl.ward}</span>
                    <span>{cl.total_complaints} reports</span>
                  </div>
                </button>
              );
            })
          )}
        </div>
      </div>

      {/* Right Column: Detailed Root-Cause Intelligence */}
      <div className="lg:col-span-8 space-y-5">
        {loadingDetail || !detail ? (
          <div className="bg-white rounded-xl border border-slate-200 p-10 text-center text-sm text-slate-500">
            {loadingDetail ? 'Loading root-cause intelligence...' : 'Select an issue cluster to inspect.'}
          </div>
        ) : (
          <>
            {/* Cluster Header Card */}
            <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-4">
              <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-4">
                <div>
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="font-mono text-sm font-bold text-teal-700">{detail.id}</span>
                    <LevelBadge level={detail.priority_level} />
                    <StatusBadge status={detail.status} />
                    {detail.is_demo && <DemoBadge />}
                  </div>
                  <h2 className="text-lg font-bold text-slate-900 mt-1.5">{detail.title}</h2>
                  <p className="text-xs text-slate-500 mt-1">
                    {detail.ward} • {detail.category} • First reported:{' '}
                    {detail.first_reported_date
                      ? new Date(detail.first_reported_date).toLocaleDateString()
                      : 'N/A'}{' '}
                    • Latest:{' '}
                    {detail.latest_reported_date
                      ? new Date(detail.latest_reported_date).toLocaleDateString()
                      : 'N/A'}
                  </p>
                </div>

                <div className="flex items-center gap-2 shrink-0">
                  <button
                    onClick={() => onOpenReport(detail.id)}
                    className="inline-flex items-center gap-1.5 px-3 py-2 text-xs font-medium bg-slate-100 hover:bg-slate-200 text-slate-800 rounded-lg"
                  >
                    <FileText className="w-3.5 h-3.5" /> Report
                  </button>
                  <button
                    onClick={handleRunAnalysis}
                    disabled={analyzing}
                    className="inline-flex items-center gap-1.5 px-3.5 py-2 text-xs font-medium bg-teal-600 hover:bg-teal-700 text-white rounded-lg disabled:opacity-60"
                  >
                    <RefreshCw className={`w-3.5 h-3.5 ${analyzing ? 'animate-spin' : ''}`} />
                    {analyzing ? 'Analyzing...' : 'Run AI Analysis'}
                  </button>
                </div>
              </div>

              {/* Metrics Strip */}
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 pt-2 border-t border-slate-100">
                <div className="p-2.5 rounded-lg bg-slate-50">
                  <div className="text-[11px] text-slate-500">Total Complaints</div>
                  <div className="text-lg font-bold text-slate-900">{detail.total_complaints}</div>
                </div>
                <div className="p-2.5 rounded-lg bg-slate-50">
                  <div className="text-[11px] text-slate-500">Recurrence Count</div>
                  <div className="text-lg font-bold text-teal-700">{detail.recurrence_count}</div>
                </div>
                <div className="p-2.5 rounded-lg bg-slate-50">
                  <div className="text-[11px] text-slate-500">Priority Score</div>
                  <div className="text-lg font-bold text-slate-900">{detail.priority_score} / 100</div>
                </div>
                <div className="p-2.5 rounded-lg bg-slate-50">
                  <div className="text-[11px] text-slate-500">AI Confidence</div>
                  <div className="text-lg font-bold text-slate-900">{analysis?.confidence || 'Pending'}</div>
                </div>
              </div>

              {/* Transparent Priority Breakdown */}
              {detail.priority_factors.length > 0 && (
                <div className="bg-slate-50 rounded-lg border border-slate-200 p-3.5">
                  <div className="text-xs font-semibold text-slate-700 mb-2">
                    Transparent Priority Score Breakdown (Weighted Heuristic)
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                    {detail.priority_factors.map((f) => (
                      <div key={f.name} className="bg-white rounded-md border border-slate-200 p-2.5 text-xs">
                        <div className="flex items-center justify-between font-medium text-slate-800">
                          <span>
                            {f.name} ({Math.round(f.weight * 100)}%)
                          </span>
                          <span className="font-mono text-teal-700">+{f.score_contribution}</span>
                        </div>
                        <div className="text-slate-500 mt-0.5">{f.raw_value}</div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>

            {/* AI Root-Cause Analysis Sections */}
            {analysis && (
              <div className="space-y-5">
                {/* Verification Disclaimer Banner */}
                <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 flex items-start gap-3 text-xs text-amber-900">
                  <ShieldAlert className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
                  <div>
                    <span className="font-semibold">Hypotheses Requiring Field Verification:</span>{' '}
                    AI-generated root causes are analytical hypotheses derived from citizen complaint patterns,
                    not verified engineering facts. Physical inspection is required before execution.{' '}
                    <span className="font-medium">
                      (Engine: {analysis.analysis_mode} / {analysis.model_name})
                    </span>
                  </div>
                </div>

                {/* 1. Executive Summary */}
                <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
                  <h3 className="text-sm font-semibold text-slate-900 flex items-center gap-2 mb-2">
                    <BrainCircuit className="w-4 h-4 text-teal-600" /> 1. Executive Summary
                  </h3>
                  <p className="text-sm text-slate-700 leading-relaxed">{analysis.summary}</p>
                </div>

                {/* 2. Probable Root Causes (Hypotheses) */}
                <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-3">
                  <h3 className="text-sm font-semibold text-slate-900">
                    2. Probable Root-Cause Hypotheses
                  </h3>
                  <div className="space-y-3">
                    {analysis.probable_causes.map((cause, idx) => (
                      <div key={idx} className="p-3.5 rounded-lg border border-slate-200 bg-slate-50/70">
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-sm font-semibold text-slate-900">
                            Hypothesis {idx + 1}: {cause.hypothesis}
                          </span>
                          <LevelBadge level={cause.likelihood} />
                        </div>
                        <p className="text-xs text-slate-600 mt-1.5 leading-relaxed">{cause.explanation}</p>
                        <div className="text-[11px] text-amber-700 mt-1.5 font-medium">
                          Status: Unverified Hypothesis — Requires Physical Site Verification
                        </div>
                      </div>
                    ))}
                  </div>
                </div>

                {/* 3. Supporting Evidence from Actual Complaints */}
                <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-3">
                  <div className="flex items-start justify-between gap-3 flex-wrap">
                    <h3 className="text-sm font-semibold text-slate-900">
                      3. Evidence Checked Against Cluster Records
                    </h3>
                    <span
                      className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-[11px] font-medium border ${
                        analysis.evidence_total > 0 &&
                        analysis.evidence_verified_count === analysis.evidence_total
                          ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                          : 'bg-amber-50 text-amber-800 border-amber-200'
                      }`}
                    >
                      <CheckCircle2 className="w-3 h-3" />
                      {analysis.evidence_verified_count}/{analysis.evidence_total} citations verified
                    </span>
                  </div>
                  <p className="text-[11px] text-slate-500">{analysis.evidence_validation_note}</p>
                  {analysis.evidence.length === 0 ? (
                    <p className="text-xs text-slate-500">No specific complaint excerpts cited.</p>
                  ) : (
                    <div className="space-y-2.5">
                      {analysis.evidence.map((ev, idx) => (
                        <div
                          key={idx}
                          className={`p-3 rounded-lg border text-xs ${
                            ev.verified ? 'border-slate-200' : 'border-amber-200 bg-amber-50/60'
                          }`}
                        >
                          <div className="flex items-center justify-between gap-2 flex-wrap">
                            <div className="flex items-center gap-2 flex-wrap">
                              <span className="font-mono font-semibold text-teal-700">{ev.complaint_id}</span>
                              {ev.verified ? (
                                <span className="inline-flex items-center gap-1 text-[10px] font-medium text-emerald-700 bg-emerald-50 border border-emerald-200 rounded px-1.5 py-0.5">
                                  <CheckCircle2 className="w-3 h-3" /> ID verified
                                </span>
                              ) : (
                                <span className="inline-flex items-center gap-1 text-[10px] font-medium text-amber-800 bg-amber-50 border border-amber-200 rounded px-1.5 py-0.5">
                                  <AlertTriangle className="w-3 h-3" /> Unverified citation
                                </span>
                              )}
                              {ev.verified && (
                                ev.excerpt_verified ? (
                                  <span className="inline-flex items-center gap-1 text-[10px] font-medium text-emerald-700 bg-emerald-50 border border-emerald-200 rounded px-1.5 py-0.5">
                                    <CheckCircle2 className="w-3 h-3" /> Excerpt matched
                                  </span>
                                ) : (
                                  <span className="inline-flex items-center gap-1 text-[10px] font-medium text-amber-800 bg-amber-50 border border-amber-200 rounded px-1.5 py-0.5">
                                    <AlertTriangle className="w-3 h-3" /> Excerpt unconfirmed
                                  </span>
                                )
                              )}
                              {ev.complaint_status && <StatusBadge status={ev.complaint_status} />}
                            </div>
                            <span className="text-slate-500 text-[11px]">
                              AI interpretation (unverified): {ev.supports_hypothesis}
                            </span>
                          </div>
                          <p className="text-slate-700 mt-1 italic">"{ev.excerpt}"</p>
                          {ev.reported_at && (
                            <div className="text-[10px] text-slate-400 mt-1">
                              Reported {new Date(ev.reported_at).toLocaleDateString()}
                            </div>
                          )}
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                {/* 4. Contributing Factors & 5. Recommended Investigations */}
                <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
                  <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
                    <h3 className="text-sm font-semibold text-slate-900 mb-3">4. Contributing Factors</h3>
                    <ul className="space-y-2 text-xs text-slate-700 list-disc pl-4">
                      {analysis.contributing_factors.map((f, i) => (
                        <li key={i}>{f}</li>
                      ))}
                    </ul>
                  </div>

                  <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
                    <h3 className="text-sm font-semibold text-slate-900 mb-3">5. Recommended Field Investigations</h3>
                    <ul className="space-y-2 text-xs text-slate-700 list-disc pl-4">
                      {analysis.recommended_investigations.map((inv, i) => (
                        <li key={i}>{inv}</li>
                      ))}
                    </ul>
                  </div>
                </div>

                {/* 6. Recommended Preventive Actions (Saveable) */}
                <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-3">
                  <div className="flex items-center justify-between">
                    <h3 className="text-sm font-semibold text-slate-900 flex items-center gap-2">
                      <Sparkles className="w-4 h-4 text-teal-600" /> 6. AI-Recommended Preventive Actions
                    </h3>
                  </div>
                  <div className="space-y-3">
                    {analysis.recommendations.map((rec, idx) => (
                      <div key={idx} className="p-4 rounded-lg border border-slate-200 bg-slate-50/50 space-y-2">
                        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                          <div className="flex items-center gap-2">
                            <span className="text-sm font-semibold text-slate-900">{rec.action_title}</span>
                            <LevelBadge level={rec.priority} />
                          </div>
                          <button
                            onClick={() => handleSaveSuggestionAsIntervention(rec, idx)}
                            disabled={savingActionIdx === idx}
                            className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium bg-teal-600 hover:bg-teal-700 text-white rounded-lg shrink-0 disabled:opacity-60"
                          >
                            <ClipboardPlus className="w-3.5 h-3.5" />
                            {savingActionIdx === idx ? 'Saving...' : 'Save as Intervention'}
                          </button>
                        </div>
                        <p className="text-xs text-slate-600">{rec.action_description}</p>
                        <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 text-[11px] text-slate-600 pt-1">
                          <div>
                            <span className="font-semibold">Department:</span> {rec.suggested_department}
                          </div>
                          <div>
                            <span className="font-semibold">Effort:</span> {rec.estimated_effort}
                          </div>
                          <div>
                            <span className="font-semibold">Metric:</span> {rec.monitoring_metric}
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>

                {/* 7. Historical Recurrence Pattern */}
                {detail.historical_pattern.length > 0 && (
                  <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
                    <h3 className="text-sm font-semibold text-slate-900 mb-3">
                      7. Historical Weekly Recurrence Pattern
                    </h3>
                    <div className="h-48">
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart data={detail.historical_pattern}>
                          <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                          <XAxis dataKey="week" tick={{ fontSize: 11, fill: '#64748b' }} />
                          <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#64748b' }} />
                          <Tooltip />
                          <Bar dataKey="count" name="Complaints" fill="#0d9488" radius={[4, 4, 0, 0]} />
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                  </div>
                )}

                {/* 8. Related Complaints */}
                <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
                  <h3 className="text-sm font-semibold text-slate-900 mb-3">
                    8. Related Complaints in Cluster ({detail.complaints.length})
                  </h3>
                  <div className="divide-y divide-slate-100 max-h-64 overflow-y-auto">
                    {detail.complaints.map((c) => (
                      <div key={c.id} className="py-2.5 flex items-start justify-between gap-3 text-xs">
                        <div>
                          <div className="flex items-center gap-2">
                            <span className="font-mono font-semibold text-slate-700">{c.id}</span>
                            <LevelBadge level={c.severity} />
                            <StatusBadge status={c.status} />
                          </div>
                          <div className="font-medium text-slate-900 mt-1">{c.title}</div>
                          <div className="text-slate-500 mt-0.5">{c.description}</div>
                        </div>
                        <span className="text-slate-400 shrink-0">
                          {new Date(c.submitted_at).toLocaleDateString()}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>

                {/* 9. Limitations & Uncertainty */}
                <div className="bg-slate-100 rounded-xl border border-slate-200 p-4 text-xs text-slate-600 flex items-start gap-2.5">
                  <AlertTriangle className="w-4 h-4 text-slate-500 shrink-0 mt-0.5" />
                  <div>
                    <span className="font-semibold text-slate-800">Limitations & Uncertainty:</span>{' '}
                    {analysis.analysis_limitations}
                  </div>
                </div>
              </div>
            )}
          </>
        )}
      </div>
    </div>
  );
};

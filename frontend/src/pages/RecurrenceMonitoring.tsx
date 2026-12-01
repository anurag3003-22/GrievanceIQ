import React, { useEffect, useState } from 'react';
import { TrendingDown, TrendingUp, Minus, Info, HelpCircle } from 'lucide-react';
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid, Cell } from 'recharts';
import { api } from '../services/api';
import type { MonitoringClusterSummary } from '../types';
import { DemoBadge, StatusBadge } from '../components/Badges';

interface RecurrenceMonitoringProps {
  onToast: (type: 'success' | 'error' | 'info', text: string) => void;
  onOpenCluster: (clusterId: string) => void;
}

export const RecurrenceMonitoring: React.FC<RecurrenceMonitoringProps> = ({
  onToast,
  onOpenCluster,
}) => {
  const [items, setItems] = useState<MonitoringClusterSummary[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const load = async () => {
      setLoading(true);
      try {
        const data = await api.getMonitoring();
        setItems(data);
      } catch (err) {
        onToast('error', err instanceof Error ? err.message : 'Failed to load monitoring data');
      } finally {
        setLoading(false);
      }
    };
    load();
  }, []);

  if (loading) {
    return (
      <div className="bg-white rounded-xl border border-slate-200 p-8 text-center text-sm text-slate-500">
        Loading post-intervention recurrence monitoring...
      </div>
    );
  }

  return (
    <div className="space-y-5">
      {/* Transparency Banner */}
      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm flex items-start gap-3 text-xs text-slate-700">
        <Info className="w-4 h-4 text-teal-600 shrink-0 mt-0.5" />
        <div>
          <span className="font-semibold text-slate-900">Data Integrity & Attribution Notice:</span>{' '}
          Records marked <span className="font-semibold">Simulated Demo Data</span> represent synthetic pre/post
          time-series baselines for demonstration. Newly created interventions record{' '}
          <span className="font-semibold">Actual Measured</span> baselines. Observed volume changes do not prove
          causality without sustained field verification.
        </div>
      </div>

      {items.length === 0 ? (
        <div className="bg-white rounded-xl border border-slate-200 p-10 text-center text-sm text-slate-500">
          No interventions are currently under monitoring. Create an intervention first.
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          {items.map((m) => {
            const TrendIcon =
              m.recurrence_trend === 'Decreasing'
                ? TrendingDown
                : m.recurrence_trend === 'Increasing'
                ? TrendingUp
                : m.recurrence_trend === 'Stable'
                ? Minus
                : HelpCircle;

            const trendColor =
              m.recurrence_trend === 'Decreasing'
                ? 'text-emerald-700 bg-emerald-50 border-emerald-200'
                : m.recurrence_trend === 'Increasing'
                ? 'text-rose-700 bg-rose-50 border-rose-200'
                : 'text-slate-700 bg-slate-100 border-slate-200';

            return (
              <div
                key={`${m.cluster_id}-${m.intervention_id}`}
                className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-4"
              >
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <div className="flex items-center gap-2 flex-wrap">
                      <button
                        onClick={() => onOpenCluster(m.cluster_id)}
                        className="font-mono text-xs font-bold text-teal-700 hover:underline"
                      >
                        {m.cluster_id}
                      </button>
                      {m.intervention_status && <StatusBadge status={m.intervention_status} />}
                      {m.contains_simulated_data ? (
                        <DemoBadge label="Simulated Demo Data" />
                      ) : (
                        <span className="inline-flex items-center px-2 py-0.5 rounded text-[11px] font-medium bg-emerald-50 text-emerald-700 border border-emerald-200">
                          Actual Measured Data
                        </span>
                      )}
                    </div>
                    <h3 className="text-sm font-bold text-slate-900 mt-1.5">{m.cluster_title}</h3>
                    <p className="text-xs text-slate-500 mt-0.5">
                      Intervention: {m.intervention_title} ({m.monitoring_period})
                    </p>
                  </div>

                  <span
                    className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-md text-xs font-semibold border shrink-0 ${trendColor}`}
                  >
                    <TrendIcon className="w-3.5 h-3.5" />
                    {m.recurrence_trend}
                  </span>
                </div>

                {/* Before / After Metrics */}
                <div className="grid grid-cols-3 gap-3 text-xs">
                  <div className="p-2.5 rounded-lg bg-slate-50 border border-slate-100">
                    <div className="text-slate-500">Before Action</div>
                    <div className="text-lg font-bold text-slate-900">{m.complaints_before}</div>
                  </div>
                  <div className="p-2.5 rounded-lg bg-slate-50 border border-slate-100">
                    <div className="text-slate-500">After Action</div>
                    <div className="text-lg font-bold text-teal-700">{m.complaints_after}</div>
                  </div>
                  <div className="p-2.5 rounded-lg bg-slate-50 border border-slate-100">
                    <div className="text-slate-500">Est. Weekly Change</div>
                    <div className="text-lg font-bold text-slate-900">
                      {m.recurrence_trend === 'Insufficient Data'
                        ? 'N/A'
                        : `${m.estimated_change_pct > 0 ? '+' : ''}${m.estimated_change_pct}%`}
                    </div>
                  </div>
                </div>

                {/* Timeline Chart */}
                {m.timeline.length > 0 && (
                  <div className="h-44">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={m.timeline}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                        <XAxis dataKey="date" tick={{ fontSize: 10, fill: '#64748b' }} />
                        <YAxis allowDecimals={false} tick={{ fontSize: 10, fill: '#64748b' }} />
                        <Tooltip />
                        <Bar dataKey="complaint_count" name="Weekly Complaints" radius={[3, 3, 0, 0]}>
                          {m.timeline.map((pt, idx) => (
                            <Cell
                              key={idx}
                              fill={pt.period_type === 'before_intervention' ? '#94a3b8' : '#0d9488'}
                            />
                          ))}
                        </Bar>
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                )}

                <p className="text-[11px] text-slate-500 border-t border-slate-100 pt-2.5">
                  {m.evidence_note}
                </p>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
};

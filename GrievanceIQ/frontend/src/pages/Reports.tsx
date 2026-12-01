import React, { useEffect, useState } from 'react';
import { Printer, FileBarChart2 } from 'lucide-react';
import { api } from '../services/api';
import type { ClusterDetail, ClusterSummary } from '../types';
import { DemoBadge, LevelBadge, StatusBadge } from '../components/Badges';

interface ReportsProps {
  selectedClusterId: string | null;
  onSelectCluster: (id: string) => void;
  onToast: (type: 'success' | 'error' | 'info', text: string) => void;
}

export const Reports: React.FC<ReportsProps> = ({
  selectedClusterId,
  onSelectCluster,
  onToast,
}) => {
  const [clusters, setClusters] = useState<ClusterSummary[]>([]);
  const [detail, setDetail] = useState<ClusterDetail | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const loadList = async () => {
      try {
        const list = await api.getClusters();
        setClusters(list);
        if (!selectedClusterId && list.length > 0) {
          onSelectCluster(list[0].id);
        }
      } catch (err) {
        onToast('error', err instanceof Error ? err.message : 'Failed to load clusters');
      } finally {
        setLoading(false);
      }
    };
    loadList();
  }, []);

  useEffect(() => {
    if (!selectedClusterId) return;
    const loadDetail = async () => {
      setLoading(true);
      try {
        const d = await api.getClusterDetail(selectedClusterId);
        setDetail(d);
      } catch (err) {
        onToast('error', err instanceof Error ? err.message : 'Failed to load cluster report');
      } finally {
        setLoading(false);
      }
    };
    loadDetail();
  }, [selectedClusterId]);

  return (
    <div className="space-y-5">
      {/* Controls (hidden on print) */}
      <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm flex flex-wrap items-center justify-between gap-3 no-print">
        <div className="flex items-center gap-3 flex-1 min-w-[260px]">
          <FileBarChart2 className="w-5 h-5 text-teal-600 shrink-0" />
          <select
            value={selectedClusterId || ''}
            onChange={(e) => onSelectCluster(e.target.value)}
            className="flex-1 max-w-lg px-3 py-2 text-sm border border-slate-200 rounded-lg bg-white"
          >
            {clusters.map((cl) => (
              <option key={cl.id} value={cl.id}>
                {cl.id} — {cl.title} ({cl.ward})
              </option>
            ))}
          </select>
        </div>

        <button
          onClick={() => window.print()}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-slate-900 hover:bg-slate-800 text-white text-sm font-medium"
        >
          <Printer className="w-4 h-4" />
          Print / Export PDF
        </button>
      </div>

      {/* Report Sheet */}
      {loading || !detail ? (
        <div className="bg-white rounded-xl border border-slate-200 p-10 text-center text-sm text-slate-500">
          Generating cluster intelligence report...
        </div>
      ) : (
        <article className="bg-white rounded-xl border border-slate-200 shadow-sm p-8 space-y-6 max-w-4xl mx-auto">
          {/* Header */}
          <div className="border-b border-slate-200 pb-5 flex flex-col sm:flex-row sm:items-start justify-between gap-4">
            <div>
              <div className="text-xs font-semibold uppercase tracking-wider text-teal-700">
                GrievanceIQ Root-Cause Intelligence Report
              </div>
              <h2 className="text-2xl font-bold text-slate-900 mt-1">{detail.title}</h2>
              <div className="flex items-center gap-2 mt-2 flex-wrap">
                <span className="font-mono text-xs font-bold text-slate-700">{detail.id}</span>
                <LevelBadge level={detail.priority_level} />
                <StatusBadge status={detail.status} />
                {detail.is_demo && <DemoBadge />}
              </div>
            </div>
            <div className="text-right text-xs text-slate-500 shrink-0">
              <div>Generated: {new Date().toLocaleDateString()}</div>
              <div className="mt-1 font-semibold text-slate-800 text-base">
                Priority Score: {detail.priority_score} / 100
              </div>
            </div>
          </div>

          {/* Geographic & Overview Grid */}
          <section className="grid grid-cols-2 sm:grid-cols-4 gap-4 text-xs">
            <div className="p-3 rounded-lg bg-slate-50 border border-slate-200">
              <div className="text-slate-500">Ward / Jurisdiction</div>
              <div className="font-semibold text-slate-900 mt-0.5">{detail.ward}</div>
            </div>
            <div className="p-3 rounded-lg bg-slate-50 border border-slate-200">
              <div className="text-slate-500">Category</div>
              <div className="font-semibold text-slate-900 mt-0.5">{detail.category}</div>
            </div>
            <div className="p-3 rounded-lg bg-slate-50 border border-slate-200">
              <div className="text-slate-500">Coordinates</div>
              <div className="font-mono font-semibold text-slate-900 mt-0.5">
                {detail.latitude.toFixed(4)}, {detail.longitude.toFixed(4)}
              </div>
            </div>
            <div className="p-3 rounded-lg bg-slate-50 border border-slate-200">
              <div className="text-slate-500">Linked Complaints</div>
              <div className="font-semibold text-slate-900 mt-0.5">
                {detail.total_complaints} ({detail.recurrence_count} recurrences)
              </div>
            </div>
          </section>

          {/* Root Cause Hypotheses */}
          {detail.latest_analysis && (
            <>
              <section className="space-y-2">
                <h3 className="text-sm font-bold text-slate-900 uppercase tracking-wide">
                  Executive Summary
                </h3>
                <p className="text-sm text-slate-700 leading-relaxed">{detail.latest_analysis.summary}</p>
              </section>

              <section className="space-y-3">
                <h3 className="text-sm font-bold text-slate-900 uppercase tracking-wide">
                  Probable Root-Cause Hypotheses (Requires Field Verification)
                </h3>
                <div className="space-y-2.5">
                  {detail.latest_analysis.probable_causes.map((c, idx) => (
                    <div key={idx} className="p-3.5 rounded-lg border border-slate-200 text-xs">
                      <div className="font-semibold text-slate-900">
                        {idx + 1}. {c.hypothesis} ({c.likelihood} Likelihood)
                      </div>
                      <p className="text-slate-600 mt-1">{c.explanation}</p>
                    </div>
                  ))}
                </div>
              </section>

              <section className="space-y-2">
                <h3 className="text-sm font-bold text-slate-900 uppercase tracking-wide">
                  Supporting Evidence
                </h3>
                <ul className="space-y-1.5 text-xs text-slate-700">
                  {detail.latest_analysis.evidence.map((ev, i) => (
                    <li key={i} className="p-2.5 rounded bg-slate-50 border border-slate-200">
                      <span className="font-mono font-semibold text-teal-700">{ev.complaint_id}:</span> "
                      {ev.excerpt}"
                    </li>
                  ))}
                </ul>
              </section>

              <section className="space-y-2">
                <h3 className="text-sm font-bold text-slate-900 uppercase tracking-wide">
                  Recommended Preventive Actions
                </h3>
                <div className="space-y-2">
                  {detail.latest_analysis.recommendations.map((rec, i) => (
                    <div key={i} className="p-3 rounded border border-slate-200 text-xs">
                      <div className="font-semibold text-slate-900">
                        {rec.action_title} — {rec.suggested_department} ({rec.priority})
                      </div>
                      <p className="text-slate-600 mt-0.5">{rec.action_description}</p>
                      <div className="text-slate-500 mt-1">
                        Monitoring Indicator: {rec.monitoring_metric}
                      </div>
                    </div>
                  ))}
                </div>
              </section>
            </>
          )}

          {/* Complaint History Table */}
          <section className="space-y-2">
            <h3 className="text-sm font-bold text-slate-900 uppercase tracking-wide">
              Complaint History ({detail.complaints.length})
            </h3>
            {detail.complaints.length > 12 && (
              <p className="text-[11px] text-slate-500">
                Showing the 12 most recent of {detail.complaints.length} linked complaints.
              </p>
            )}
            <div className="border border-slate-200 rounded-lg overflow-hidden">
              <table className="w-full text-left text-xs border-collapse">
                <thead className="bg-slate-50 border-b border-slate-200 text-slate-500">
                  <tr>
                    <th className="py-2 px-3">ID</th>
                    <th className="py-2 px-3">Title</th>
                    <th className="py-2 px-3">Severity</th>
                    <th className="py-2 px-3">Status</th>
                    <th className="py-2 px-3">Date</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {detail.complaints.slice(0, 12).map((c) => (
                    <tr key={c.id}>
                      <td className="py-2 px-3 font-mono">{c.id}</td>
                      <td className="py-2 px-3">{c.title}</td>
                      <td className="py-2 px-3">{c.severity}</td>
                      <td className="py-2 px-3">{c.status}</td>
                      <td className="py-2 px-3">{new Date(c.submitted_at).toLocaleDateString()}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          <footer className="border-t border-slate-200 pt-4 text-[11px] text-slate-500">
            Disclaimer: Priority scores and AI root-cause hypotheses are decision-support estimates and do not
            constitute an official municipal engineering audit.
          </footer>
        </article>
      )}
    </div>
  );
};

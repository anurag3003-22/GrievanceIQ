import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Radar,
  RefreshCw,
  ArrowRight,
  ShieldAlert,
  Siren,
  ClipboardPlus,
  Activity,
  ChevronDown,
  ChevronUp,
  Info,
} from 'lucide-react';
import { api } from '../services/api';
import type { EarlyWarning, EarlyWarningList, PriorityLevel } from '../types';
import { DemoBadge, LevelBadge } from '../components/Badges';

interface EarlyWarningsProps {
  onOpenCluster: (clusterId: string) => void;
  onOpenPlanner: (clusterId?: string) => void;
  onOpenMonitoring: () => void;
  onToast: (type: 'success' | 'error' | 'info', text: string) => void;
}

const RISK_STYLES: Record<string, { ring: string; text: string; bg: string; border: string; bar: string }> = {
  Critical: {
    ring: '#e11d48',
    text: 'text-rose-700',
    bg: 'bg-rose-50',
    border: 'border-rose-200',
    bar: 'bg-rose-500',
  },
  High: {
    ring: '#d97706',
    text: 'text-amber-700',
    bg: 'bg-amber-50',
    border: 'border-amber-200',
    bar: 'bg-amber-500',
  },
  Medium: {
    ring: '#0d9488',
    text: 'text-teal-700',
    bg: 'bg-teal-50',
    border: 'border-teal-200',
    bar: 'bg-teal-500',
  },
  Low: {
    ring: '#64748b',
    text: 'text-slate-600',
    bg: 'bg-slate-100',
    border: 'border-slate-200',
    bar: 'bg-slate-400',
  },
};

const LEVELS: ('All' | PriorityLevel)[] = ['All', 'Critical', 'High', 'Medium', 'Low'];

const RiskRing: React.FC<{ score: number; level: string }> = ({ score, level }) => {
  const style = RISK_STYLES[level] || RISK_STYLES.Medium;
  const radius = 34;
  const circumference = 2 * Math.PI * radius;
  const dash = (Math.min(100, Math.max(0, score)) / 100) * circumference;
  return (
    <div className="relative w-24 h-24 shrink-0" role="img" aria-label={`Risk score ${score} out of 100`}>
      <svg viewBox="0 0 80 80" className="w-24 h-24 -rotate-90">
        <circle cx="40" cy="40" r={radius} fill="none" stroke="#e2e8f0" strokeWidth="7" />
        <circle
          cx="40"
          cy="40"
          r={radius}
          fill="none"
          stroke={style.ring}
          strokeWidth="7"
          strokeLinecap="round"
          strokeDasharray={`${dash} ${circumference - dash}`}
        />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center">
        <span className={`text-xl font-bold tracking-tight ${style.text}`}>{Math.round(score)}</span>
        <span className="text-[9px] font-medium uppercase tracking-wide text-slate-400">Risk</span>
      </div>
    </div>
  );
};

const WarningCard: React.FC<{
  warning: EarlyWarning;
  onOpenCluster: (id: string) => void;
  onOpenPlanner: (clusterId?: string) => void;
  onOpenMonitoring: () => void;
}> = ({ warning, onOpenCluster, onOpenPlanner, onOpenMonitoring }) => {
  const [showAllReasons, setShowAllReasons] = useState(false);
  const style = RISK_STYLES[warning.risk_level] || RISK_STYLES.Medium;
  const reasons = showAllReasons ? warning.reasons : warning.reasons.slice(0, 4);
  const maxPoints = Math.max(1, ...warning.reasons.map((r) => r.points));
  const m = warning.metrics || {};

  return (
    <article className={`bg-white rounded-xl border ${style.border} shadow-sm overflow-hidden`}>
      <div className="p-5 flex flex-col lg:flex-row gap-5">
        {/* Score + identity */}
        <div className="flex items-start gap-4 lg:w-72 shrink-0">
          <RiskRing score={warning.risk_score} level={warning.risk_level} />
          <div className="min-w-0">
            <div className="flex items-center gap-2 flex-wrap">
              <LevelBadge level={warning.risk_level} />
              <span className={`text-[11px] font-semibold px-2 py-0.5 rounded-md border ${style.bg} ${style.text} ${style.border}`}>
                {warning.risk_status}
              </span>
              {warning.is_demo && <DemoBadge />}
            </div>
            <div className="font-mono text-xs font-bold text-teal-700 mt-1.5">{warning.cluster_id}</div>
            <div className="text-sm font-semibold text-slate-900 leading-snug mt-0.5">
              {warning.cluster_title}
            </div>
            <div className="text-xs text-slate-500 mt-1">
              {warning.ward} • {warning.category}
            </div>
          </div>
        </div>

        {/* Explanation */}
        <div className="flex-1 min-w-0 space-y-3">
          <p className="text-sm text-slate-700">{warning.headline}</p>

          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-2">
            {[
              { label: 'Complaints', value: m.total_complaints ?? 0 },
              { label: 'Unresolved', value: m.unresolved_complaints ?? 0 },
              { label: 'Reopened', value: m.reopened_complaints ?? 0 },
              { label: 'Days active', value: m.persistence_days ?? 0 },
              { label: 'Priority', value: Math.round(m.priority_score ?? 0) },
            ].map((metric) => (
              <div key={metric.label} className="rounded-lg border border-slate-100 bg-slate-50 px-2.5 py-2">
                <div className="text-[10px] uppercase tracking-wide text-slate-500">{metric.label}</div>
                <div className="text-base font-bold text-slate-900">{metric.value}</div>
              </div>
            ))}
          </div>

          <div>
            <div className="flex items-center justify-between">
              <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                Why this cluster is flagged
              </div>
              {warning.reasons.length > 4 && (
                <button
                  onClick={() => setShowAllReasons((v) => !v)}
                  className="inline-flex items-center gap-0.5 text-[11px] font-medium text-teal-700 hover:text-teal-800"
                >
                  {showAllReasons ? 'Less' : `+${warning.reasons.length - 4} more`}
                  {showAllReasons ? <ChevronUp className="w-3 h-3" /> : <ChevronDown className="w-3 h-3" />}
                </button>
              )}
            </div>
            <div className="mt-1.5 space-y-1.5">
              {reasons.map((reason, idx) => (
                <div key={`${reason.label}-${idx}`} className="flex items-start gap-2">
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="text-xs font-medium text-slate-800">{reason.label}</span>
                      <span className="text-[10px] font-mono text-slate-400">+{reason.points}</span>
                    </div>
                    <div className="text-[11px] text-slate-500">{reason.detail}</div>
                    <div className="mt-1 h-1 rounded-full bg-slate-100 overflow-hidden">
                      <div
                        className={`h-full ${style.bar}`}
                        style={{ width: `${Math.round((reason.points / maxPoints) * 100)}%` }}
                      />
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </div>

          {warning.evidence_complaint_ids.length > 0 && (
            <div className="flex items-center gap-1.5 flex-wrap">
              <span className="text-[11px] text-slate-500">Evidence:</span>
              {warning.evidence_complaint_ids.map((id) => (
                <span
                  key={id}
                  className="font-mono text-[10px] px-1.5 py-0.5 rounded bg-slate-100 text-slate-600 border border-slate-200"
                >
                  {id}
                </span>
              ))}
            </div>
          )}
        </div>

        {/* Recommended action */}
        <div className="lg:w-80 shrink-0 flex flex-col gap-3">
          <div className={`rounded-lg border ${style.border} ${style.bg} p-3`}>
            <div className={`flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wide ${style.text}`}>
              <Siren className="w-3.5 h-3.5" /> Recommended next step
            </div>
            <p className="text-xs text-slate-700 mt-1.5 leading-relaxed">{warning.recommended_action}</p>
            <div className="text-[11px] text-slate-500 mt-2">
              Owner: <span className="font-medium text-slate-700">{warning.recommended_department}</span>
            </div>
          </div>

          {warning.post_intervention_recurrence && warning.intervention_id && (
            <div className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-[11px] text-amber-900">
              <span className="font-semibold">Repeat failure signal:</span>{' '}
              {warning.intervention_title} ({warning.intervention_status}) is followed by{' '}
              {m.post_intervention_complaints ?? 0} new complaints.
            </div>
          )}

          <div className="flex flex-col gap-2 mt-auto">
            <button
              onClick={() => onOpenCluster(warning.cluster_id)}
              className="inline-flex items-center justify-center gap-1.5 px-3 py-2 rounded-lg bg-slate-900 hover:bg-slate-800 text-white text-xs font-medium"
            >
              Investigate root cause <ArrowRight className="w-3.5 h-3.5" />
            </button>
            <div className="grid grid-cols-2 gap-2">
              <button
                onClick={() => onOpenPlanner(warning.cluster_id)}
                className="inline-flex items-center justify-center gap-1.5 px-2.5 py-2 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 text-xs font-medium"
              >
                <ClipboardPlus className="w-3.5 h-3.5" /> Action
              </button>
              <button
                onClick={onOpenMonitoring}
                className="inline-flex items-center justify-center gap-1.5 px-2.5 py-2 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 text-xs font-medium"
              >
                <Activity className="w-3.5 h-3.5" /> Monitor
              </button>
            </div>
          </div>
        </div>
      </div>
    </article>
  );
};

export const EarlyWarnings: React.FC<EarlyWarningsProps> = ({
  onOpenCluster,
  onOpenPlanner,
  onOpenMonitoring,
  onToast,
}) => {
  const [data, setData] = useState<EarlyWarningList | null>(null);
  const [loading, setLoading] = useState(true);
  const [level, setLevel] = useState<'All' | PriorityLevel>('All');
  const [category, setCategory] = useState('All');
  const [search, setSearch] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.getEarlyWarnings({ limit: 50 });
      setData(res);
    } catch (err) {
      onToast('error', err instanceof Error ? err.message : 'Failed to load early warnings');
    } finally {
      setLoading(false);
    }
  }, [onToast]);

  useEffect(() => {
    load();
  }, [load]);

  const categories = useMemo(() => {
    const set = new Set((data?.warnings || []).map((w) => w.category));
    return ['All', ...Array.from(set).sort()];
  }, [data]);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return (data?.warnings || []).filter((w) => {
      if (level !== 'All' && w.risk_level !== level) return false;
      if (category !== 'All' && w.category !== category) return false;
      if (
        q &&
        !(
          w.cluster_id.toLowerCase().includes(q) ||
          w.cluster_title.toLowerCase().includes(q) ||
          w.ward.toLowerCase().includes(q) ||
          w.category.toLowerCase().includes(q)
        )
      ) {
        return false;
      }
      return true;
    });
  }, [data, level, category, search]);

  const summary = data?.summary;

  return (
    <div className="space-y-5">
      {/* Summary strip */}
      <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
          <div className="flex items-start gap-3">
            <div className="w-10 h-10 rounded-lg bg-rose-50 border border-rose-200 flex items-center justify-center shrink-0">
              <Radar className="w-5 h-5 text-rose-600" />
            </div>
            <div>
              <h2 className="text-sm font-semibold text-slate-900">
                Repeat-Failure Early Warnings
              </h2>
              <p className="text-xs text-slate-500 mt-0.5">
                Deterministic risk index built from recurrence, severity, persistence, reopenings and post-fix relapse.
              </p>
            </div>
          </div>
          <div className="grid grid-cols-4 gap-2 w-full lg:w-auto">
            {[
              { label: 'Critical', value: summary?.critical ?? 0, cls: 'text-rose-700 bg-rose-50 border-rose-200' },
              { label: 'High', value: summary?.high ?? 0, cls: 'text-amber-700 bg-amber-50 border-amber-200' },
              { label: 'Medium', value: summary?.medium ?? 0, cls: 'text-teal-700 bg-teal-50 border-teal-200' },
              { label: 'Total', value: summary?.total ?? 0, cls: 'text-slate-700 bg-slate-50 border-slate-200' },
            ].map((card) => (
              <div key={card.label} className={`rounded-lg border px-3 py-2 text-center ${card.cls}`}>
                <div className="text-lg font-bold leading-none">{card.value}</div>
                <div className="text-[10px] font-medium uppercase tracking-wide mt-1">{card.label}</div>
              </div>
            ))}
          </div>
        </div>

        <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-slate-100 pt-3">
          <div className="flex items-center gap-1">
            {LEVELS.map((lvl) => (
              <button
                key={lvl}
                onClick={() => setLevel(lvl)}
                className={`px-2.5 py-1.5 rounded-lg text-xs font-medium border transition-colors ${
                  level === lvl
                    ? 'bg-teal-600 text-white border-teal-600'
                    : 'bg-white text-slate-600 border-slate-200 hover:bg-slate-50'
                }`}
              >
                {lvl}
              </button>
            ))}
          </div>
          <select
            value={category}
            onChange={(e) => setCategory(e.target.value)}
            className="px-2.5 py-1.5 text-xs border border-slate-200 rounded-lg bg-white text-slate-700"
          >
            {categories.map((cat) => (
              <option key={cat} value={cat}>
                {cat === 'All' ? 'All categories' : cat}
              </option>
            ))}
          </select>
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Filter by ward, ID, title..."
            className="flex-1 min-w-[180px] px-3 py-1.5 text-xs border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500"
          />
          <button
            onClick={load}
            disabled={loading}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium border border-slate-200 rounded-lg bg-white hover:bg-slate-50 text-slate-700 disabled:opacity-60"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} /> Recompute
          </button>
        </div>
      </div>

      {/* Warnings */}
      {loading && !data ? (
        <div className="space-y-3">
          {Array.from({ length: 3 }).map((_, i) => (
            <div key={i} className="h-52 bg-white rounded-xl border border-slate-200 animate-pulse" />
          ))}
        </div>
      ) : filtered.length === 0 ? (
        <div className="bg-white rounded-xl border border-slate-200 p-10 text-center text-sm text-slate-500">
          No warnings match the current filters.
        </div>
      ) : (
        <div className="space-y-4">
          {filtered.map((warning) => (
            <WarningCard
              key={warning.cluster_id}
              warning={warning}
              onOpenCluster={onOpenCluster}
              onOpenPlanner={onOpenPlanner}
              onOpenMonitoring={onOpenMonitoring}
            />
          ))}
        </div>
      )}

      <div className="rounded-xl border border-slate-200 bg-slate-50 p-3.5 text-[11px] text-slate-600 flex items-start gap-2">
        <Info className="w-4 h-4 text-slate-400 shrink-0 mt-0.5" />
        <span>
          <span className="font-semibold text-slate-700">How to read this:</span> the risk index is a transparent
          weighted heuristic (volume, severity, persistence, reopenings, recent acceleration and relapse after an
          intervention) — not an official municipal grading. Alerts prioritise inspection; they do not confirm a
          root cause. {data?.generated_at ? `Computed ${new Date(data.generated_at).toLocaleString()}.` : ''}
        </span>
      </div>
      <div className="flex items-center gap-2 text-[11px] text-slate-500">
        <ShieldAlert className="w-3.5 h-3.5 text-amber-500" />
        AI root causes remain hypotheses until verified on site.
      </div>
    </div>
  );
};

import React from 'react';
import {
  FileText,
  Repeat,
  Layers,
  AlertOctagon,
  CheckCircle2,
  RotateCcw,
  ArrowRight,
  ClipboardCheck,
} from 'lucide-react';
import {
  AreaChart,
  Area,
  BarChart,
  Bar,
  PieChart,
  Pie,
  Cell,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Legend,
} from 'recharts';
import type { DashboardStats } from '../types';
import { DemoBadge, LevelBadge, StatusBadge } from '../components/Badges';

interface ExecutiveDashboardProps {
  stats: DashboardStats | null;
  loading: boolean;
  onOpenCluster: (clusterId: string) => void;
  onNavigateComplaints: () => void;
  onNavigateWarnings: () => void;
  onNavigatePlanner: () => void;
}

const PIE_COLORS = ['#0d9488', '#cbd5e1'];
const PRIORITY_COLORS: Record<string, string> = {
  Critical: '#e11d48',
  High: '#d97706',
  Medium: '#0d9488',
  Low: '#64748b',
};

export const ExecutiveDashboard: React.FC<ExecutiveDashboardProps> = ({
  stats,
  loading,
  onOpenCluster,
  onNavigateComplaints,
  onNavigateWarnings,
  onNavigatePlanner,
}) => {
  if (loading || !stats) {
    return (
      <div className="space-y-6 animate-pulse">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6 gap-4">
          {Array.from({ length: 6 }).map((_, idx) => (
            <div key={idx} className="h-28 bg-white rounded-xl border border-slate-200" />
          ))}
        </div>
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <div className="h-80 bg-white rounded-xl border border-slate-200" />
          <div className="h-80 bg-white rounded-xl border border-slate-200" />
        </div>
      </div>
    );
  }

  const kpis = [
    {
      label: 'Total Grievances',
      value: stats.total_grievances,
      sub: 'Persisted in SQLite',
      icon: FileText,
      accent: 'text-slate-700 bg-slate-100',
    },
    {
      label: 'Recurring Complaints',
      value: stats.recurring_complaints,
      sub: `${stats.recurring_percentage}% of total volume`,
      icon: Repeat,
      accent: 'text-teal-700 bg-teal-50',
    },
    {
      label: 'Active Issue Clusters',
      value: stats.active_clusters,
      sub: 'Grouped patterns',
      icon: Layers,
      accent: 'text-emerald-700 bg-emerald-50',
    },
    {
      label: 'High-Priority Issues',
      value: stats.high_priority_issues,
      sub: 'Critical & High clusters',
      icon: AlertOctagon,
      accent: 'text-rose-700 bg-rose-50',
    },
    {
      label: 'Resolution Rate',
      value: `${stats.resolution_rate}%`,
      sub: `${stats.resolved_complaints} resolved`,
      icon: CheckCircle2,
      accent: 'text-emerald-700 bg-emerald-50',
    },
    {
      label: 'Reopened / Repeat',
      value: stats.reopened_complaints,
      sub: `${stats.recurrence_rate}% recurrence rate`,
      icon: RotateCcw,
      accent: 'text-amber-700 bg-amber-50',
    },
  ];

  return (
    <div className="space-y-6">
      {/* KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6 gap-4">
        {kpis.map((kpi) => {
          const Icon = kpi.icon;
          return (
            <div
              key={kpi.label}
              className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm hover:border-slate-300 transition-colors"
            >
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-slate-500">{kpi.label}</span>
                <div className={`w-8 h-8 rounded-lg flex items-center justify-center ${kpi.accent}`}>
                  <Icon className="w-4 h-4" />
                </div>
              </div>
              <div className="mt-2 text-2xl font-bold text-slate-900 tracking-tight">{kpi.value}</div>
              <div className="mt-1 text-xs text-slate-500">{kpi.sub}</div>
            </div>
          );
        })}
      </div>

      {/* Actionable Intelligence Row */}
      <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
        {/* Early Warnings */}
        <div className="xl:col-span-2 bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
          <div className="px-5 py-4 border-b border-slate-100 flex items-center justify-between gap-3">
            <div className="flex items-center gap-2.5">
              <div className="w-8 h-8 rounded-lg bg-rose-50 border border-rose-200 flex items-center justify-center">
                <AlertOctagon className="w-4 h-4 text-rose-600" />
              </div>
              <div>
                <h2 className="text-sm font-semibold text-slate-900">Early Warning Alerts</h2>
                <p className="text-xs text-slate-500">
                  {stats.early_warning_summary.critical} critical · {stats.early_warning_summary.high} high risk
                  recurring failures
                </p>
              </div>
            </div>
            <button
              onClick={onNavigateWarnings}
              className="text-xs font-medium text-teal-700 hover:text-teal-800 inline-flex items-center gap-1 shrink-0"
            >
              Open warning center <ArrowRight className="w-3.5 h-3.5" />
            </button>
          </div>
          <div className="divide-y divide-slate-100">
            {stats.early_warnings.length === 0 && (
              <div className="px-5 py-6 text-sm text-slate-500">No active early warnings.</div>
            )}
            {stats.early_warnings.map((warning) => (
              <button
                key={warning.cluster_id}
                onClick={() => onOpenCluster(warning.cluster_id)}
                className="w-full text-left px-5 py-3.5 hover:bg-slate-50 transition-colors"
              >
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <div className="flex items-center gap-2 flex-wrap">
                      <LevelBadge level={warning.risk_level} />
                      <span className="text-[11px] font-medium text-slate-600">{warning.risk_status}</span>
                      <span className="font-mono text-[11px] font-semibold text-teal-700">
                        {warning.cluster_id}
                      </span>
                    </div>
                    <div className="text-sm font-medium text-slate-900 truncate mt-1">
                      {warning.cluster_title}
                    </div>
                    <div className="text-xs text-slate-500 mt-0.5 line-clamp-1">{warning.headline}</div>
                  </div>
                  <div className="text-right shrink-0">
                    <div className="text-lg font-bold text-slate-900 leading-none">{Math.round(warning.risk_score)}</div>
                    <div className="text-[10px] text-slate-400 mt-0.5">RISK / 100</div>
                  </div>
                </div>
              </button>
            ))}
          </div>
        </div>

        {/* Preventive actions needing attention */}
        <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
          <div className="px-5 py-4 border-b border-slate-100 flex items-center justify-between gap-3">
            <div className="flex items-center gap-2.5">
              <div className="w-8 h-8 rounded-lg bg-amber-50 border border-amber-200 flex items-center justify-center">
                <ClipboardCheck className="w-4 h-4 text-amber-600" />
              </div>
              <div>
                <h2 className="text-sm font-semibold text-slate-900">Actions To Track</h2>
                <p className="text-xs text-slate-500">
                  {stats.pending_action_summary.total_pending} pending · {stats.pending_action_summary.overdue} overdue
                </p>
              </div>
            </div>
            <button
              onClick={onNavigatePlanner}
              className="text-xs font-medium text-teal-700 hover:text-teal-800 inline-flex items-center gap-1 shrink-0"
            >
              Planner <ArrowRight className="w-3.5 h-3.5" />
            </button>
          </div>
          <div className="divide-y divide-slate-100">
            {stats.pending_actions.length === 0 && (
              <div className="px-5 py-6 text-sm text-slate-500">No pending preventive actions.</div>
            )}
            {stats.pending_actions.map((action) => (
              <button
                key={action.id}
                onClick={() => onOpenCluster(action.cluster_id)}
                className="w-full text-left px-5 py-3 hover:bg-slate-50 transition-colors"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono text-[11px] font-semibold text-slate-500">{action.id}</span>
                  <span
                    className={`text-[10px] font-semibold px-1.5 py-0.5 rounded border ${
                      action.overdue
                        ? 'bg-rose-50 text-rose-700 border-rose-200'
                        : action.days_until_due <= 3
                        ? 'bg-amber-50 text-amber-800 border-amber-200'
                        : 'bg-slate-100 text-slate-600 border-slate-200'
                    }`}
                  >
                    {action.overdue
                      ? `Overdue ${Math.abs(action.days_until_due)}d`
                      : action.days_until_due === 0
                      ? 'Due today'
                      : `Due in ${action.days_until_due}d`}
                  </span>
                </div>
                <div className="text-xs font-medium text-slate-900 truncate mt-1">{action.title}</div>
                <div className="text-[11px] text-slate-500 truncate mt-0.5">
                  {action.department} • {action.status}
                </div>
              </button>
            ))}
          </div>
        </div>
      </div>

      {/* Primary Charts Row */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h2 className="text-sm font-semibold text-slate-900">Complaints Over Time</h2>
              <p className="text-xs text-slate-500">Daily total submissions vs recurring cluster-linked tickets</p>
            </div>
          </div>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={stats.complaints_over_time}>
                <defs>
                  <linearGradient id="totalGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#0f172a" stopOpacity={0.18} />
                    <stop offset="95%" stopColor="#0f172a" stopOpacity={0} />
                  </linearGradient>
                  <linearGradient id="recGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#0d9488" stopOpacity={0.28} />
                    <stop offset="95%" stopColor="#0d9488" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="date" tick={{ fontSize: 11, fill: '#64748b' }} minTickGap={24} />
                <YAxis tick={{ fontSize: 11, fill: '#64748b' }} allowDecimals={false} />
                <Tooltip />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Area
                  type="monotone"
                  dataKey="total"
                  name="Total Complaints"
                  stroke="#334155"
                  fill="url(#totalGrad)"
                  strokeWidth={2}
                />
                <Area
                  type="monotone"
                  dataKey="recurring"
                  name="Recurring / Clustered"
                  stroke="#0d9488"
                  fill="url(#recGrad)"
                  strokeWidth={2}
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
          <div className="mb-4">
            <h2 className="text-sm font-semibold text-slate-900">Recurring vs Non-Recurring</h2>
            <p className="text-xs text-slate-500">Proportion of grievances linked to recurring patterns</p>
          </div>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={stats.recurring_vs_non_recurring}
                  dataKey="value"
                  nameKey="name"
                  cx="50%"
                  cy="45%"
                  innerRadius={55}
                  outerRadius={85}
                  paddingAngle={3}
                >
                  {stats.recurring_vs_non_recurring.map((_, index) => (
                    <Cell key={index} fill={PIE_COLORS[index % PIE_COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip />
                <Legend wrapperStyle={{ fontSize: 12 }} />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Secondary Charts Row */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
          <h2 className="text-sm font-semibold text-slate-900 mb-1">Complaints by Category</h2>
          <p className="text-xs text-slate-500 mb-4">Top civic infrastructure domains</p>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={stats.complaints_by_category} layout="vertical" margin={{ left: 16 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis type="number" tick={{ fontSize: 11, fill: '#64748b' }} />
                <YAxis dataKey="category" type="category" width={105} tick={{ fontSize: 11, fill: '#334155' }} />
                <Tooltip />
                <Bar dataKey="count" name="Complaints" fill="#0d9488" radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
          <h2 className="text-sm font-semibold text-slate-900 mb-1">Cluster Priority Distribution</h2>
          <p className="text-xs text-slate-500 mb-4">Active clusters by transparent priority level</p>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={stats.priority_distribution}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="level" tick={{ fontSize: 11, fill: '#334155' }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#64748b' }} />
                <Tooltip />
                <Bar dataKey="count" name="Clusters" radius={[4, 4, 0, 0]}>
                  {stats.priority_distribution.map((entry) => (
                    <Cell key={entry.level} fill={PRIORITY_COLORS[entry.level] || '#0d9488'} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
          <h2 className="text-sm font-semibold text-slate-900 mb-1">Intervention Pipeline</h2>
          <p className="text-xs text-slate-500 mb-4">Preventive actions by execution stage</p>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={stats.intervention_effectiveness}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="status" tick={{ fontSize: 11, fill: '#334155' }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#64748b' }} />
                <Tooltip />
                <Bar dataKey="count" name="Interventions" fill="#059669" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Priority Clusters & Recent Complaints */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h2 className="text-sm font-semibold text-slate-900">Top Priority Issue Clusters</h2>
              <p className="text-xs text-slate-500">Ranked by deterministic multi-factor priority score</p>
            </div>
          </div>
          <div className="divide-y divide-slate-100">
            {stats.top_priority_clusters.map((cl) => (
              <button
                key={cl.id}
                onClick={() => onOpenCluster(cl.id)}
                className="w-full text-left py-3 flex items-center justify-between gap-3 hover:bg-slate-50 px-2 rounded-lg transition-colors"
              >
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <span className="text-xs font-mono font-semibold text-teal-700">{cl.id}</span>
                    <LevelBadge level={cl.priority_level} />
                    {cl.is_demo && <DemoBadge />}
                  </div>
                  <div className="text-sm font-medium text-slate-900 truncate mt-1">{cl.title}</div>
                  <div className="text-xs text-slate-500 mt-0.5">
                    {cl.ward} • {cl.category} • {cl.total_complaints} complaints
                  </div>
                </div>
                <div className="flex items-center gap-2 shrink-0">
                  <div className="text-right">
                    <div className="text-sm font-bold text-slate-900">{cl.priority_score}</div>
                    <div className="text-[10px] text-slate-400">SCORE</div>
                  </div>
                  <ArrowRight className="w-4 h-4 text-slate-400" />
                </div>
              </button>
            ))}
          </div>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h2 className="text-sm font-semibold text-slate-900">Recent Grievances</h2>
              <p className="text-xs text-slate-500">Latest citizen reports ingested into the platform</p>
            </div>
            <button
              onClick={onNavigateComplaints}
              className="text-xs font-medium text-teal-700 hover:text-teal-800 inline-flex items-center gap-1"
            >
              View all <ArrowRight className="w-3.5 h-3.5" />
            </button>
          </div>
          <div className="divide-y divide-slate-100">
            {stats.recent_complaints.map((c) => (
              <div key={c.id} className="py-3 flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="text-xs font-mono font-semibold text-slate-600">{c.id}</span>
                    <LevelBadge level={c.severity} />
                    <StatusBadge status={c.status} />
                  </div>
                  <div className="text-sm font-medium text-slate-900 truncate mt-1">{c.title}</div>
                  <div className="text-xs text-slate-500 mt-0.5">
                    {c.ward} • {c.category} • {new Date(c.submitted_at).toLocaleDateString()}
                  </div>
                </div>
                {c.cluster_id && (
                  <button
                    onClick={() => onOpenCluster(c.cluster_id!)}
                    className="shrink-0 text-xs font-mono px-2 py-1 rounded bg-teal-50 text-teal-700 border border-teal-200 hover:bg-teal-100"
                  >
                    {c.cluster_id}
                  </button>
                )}
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
};

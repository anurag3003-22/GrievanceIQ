import React from 'react';

const LEVEL_STYLES: Record<string, string> = {
  Critical: 'bg-rose-50 text-rose-700 border-rose-200',
  High: 'bg-amber-50 text-amber-800 border-amber-200',
  Medium: 'bg-teal-50 text-teal-700 border-teal-200',
  Low: 'bg-slate-100 text-slate-600 border-slate-200',
};

const STATUS_STYLES: Record<string, string> = {
  Open: 'bg-slate-100 text-slate-700 border-slate-200',
  'In Review': 'bg-sky-50 text-sky-700 border-sky-200',
  Clustered: 'bg-teal-50 text-teal-700 border-teal-200',
  'Action Planned': 'bg-amber-50 text-amber-800 border-amber-200',
  'Intervention Planned': 'bg-amber-50 text-amber-800 border-amber-200',
  Planned: 'bg-slate-100 text-slate-700 border-slate-200',
  'In progress': 'bg-amber-50 text-amber-800 border-amber-200',
  Investigating: 'bg-sky-50 text-sky-700 border-sky-200',
  Active: 'bg-rose-50 text-rose-700 border-rose-200',
  Monitoring: 'bg-teal-50 text-teal-700 border-teal-200',
  Completed: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  Resolved: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  Reopened: 'bg-rose-50 text-rose-700 border-rose-200',
};

export const LevelBadge: React.FC<{ level: string }> = ({ level }) => (
  <span
    className={`inline-flex items-center px-2 py-0.5 rounded-md text-xs font-medium border ${
      LEVEL_STYLES[level] || LEVEL_STYLES.Medium
    }`}
  >
    {level}
  </span>
);

export const StatusBadge: React.FC<{ status: string }> = ({ status }) => (
  <span
    className={`inline-flex items-center px-2 py-0.5 rounded-md text-xs font-medium border ${
      STATUS_STYLES[status] || STATUS_STYLES.Open
    }`}
  >
    {status}
  </span>
);

export const DemoBadge: React.FC<{ label?: string }> = ({ label = 'Demo Data' }) => (
  <span className="inline-flex items-center px-2 py-0.5 rounded text-[11px] font-medium bg-slate-100 text-slate-600 border border-slate-200">
    {label}
  </span>
);

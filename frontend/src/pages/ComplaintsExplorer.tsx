import React, { useEffect, useState } from 'react';
import {
  Search,
  Plus,
  X,
  Eye,
  Edit3,
  UploadCloud,
  Sparkles,
  CheckCircle2,
  MapPin,
} from 'lucide-react';
import { api } from '../services/api';
import type { Complaint, ComplaintCreateResponse, Severity } from '../types';
import { DemoBadge, LevelBadge, StatusBadge } from '../components/Badges';

interface ComplaintsExplorerProps {
  onToast: (type: 'success' | 'error' | 'info', text: string) => void;
  onOpenCluster: (clusterId: string) => void;
  onDataChanged: () => void;
}

const CATEGORIES = [
  'All',
  'Roads',
  'Water Supply',
  'Drainage',
  'Sanitation',
  'Streetlights',
  'Public Infrastructure',
];
const STATUSES = ['All', 'Open', 'In Review', 'Clustered', 'Action Planned', 'Resolved', 'Reopened'];
const SEVERITIES = ['All', 'Critical', 'High', 'Medium', 'Low'];

const WARD_COORDS: Record<string, { lat: number; lon: number }> = {
  'Indiranagar Ward 80': { lat: 12.9784, lon: 77.6408 },
  'BTM Layout Ward 176': { lat: 12.9166, lon: 77.6101 },
  'Koramangala Ward 151': { lat: 12.9352, lon: 77.6245 },
  'Whitefield Ward 84': { lat: 12.985, lon: 77.7366 },
  'HSR Layout Ward 174': { lat: 12.9121, lon: 77.6446 },
  'Jayanagar Ward 168': { lat: 12.9299, lon: 77.5838 },
  'Malleswaram Ward 45': { lat: 13.0031, lon: 77.5643 },
  'Marathahalli Ward 85': { lat: 12.9592, lon: 77.6974 },
  'Yelahanka Ward 4': { lat: 13.1007, lon: 77.5963 },
  'Rajajinagar Ward 99': { lat: 12.9982, lon: 77.553 },
};

export const ComplaintsExplorer: React.FC<ComplaintsExplorerProps> = ({
  onToast,
  onOpenCluster,
  onDataChanged,
}) => {
  const [complaints, setComplaints] = useState<Complaint[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [category, setCategory] = useState('All');
  const [status, setStatus] = useState('All');
  const [severity, setSeverity] = useState('All');

  const [selected, setSelected] = useState<Complaint | null>(null);
  const [editing, setEditing] = useState(false);
  const [editTitle, setEditTitle] = useState('');
  const [editDesc, setEditDesc] = useState('');
  const [editSeverity, setEditSeverity] = useState<Severity>('Medium');
  const [editStatus, setEditStatus] = useState('Open');

  const [showAdd, setShowAdd] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [createResult, setCreateResult] = useState<ComplaintCreateResponse | null>(null);
  const [imagePreview, setImagePreview] = useState<string | null>(null);

  const [form, setForm] = useState({
    title: '',
    description: '',
    category: 'Roads',
    ward: 'Indiranagar Ward 80',
    latitude: 12.9784,
    longitude: 77.6408,
    severity: 'High' as Severity,
    submitted_at: new Date().toISOString().slice(0, 16),
  });

  const load = async () => {
    setLoading(true);
    try {
      const data = await api.getComplaints({ search, category, status, severity });
      setComplaints(data);
    } catch (err) {
      onToast('error', err instanceof Error ? err.message : 'Failed to load complaints');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [category, status, severity]);

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    load();
  };

  const handleWardChange = (ward: string) => {
    const coords = WARD_COORDS[ward];
    setForm((prev) => ({
      ...prev,
      ward,
      latitude: coords ? coords.lat : prev.latitude,
      longitude: coords ? coords.lon : prev.longitude,
    }));
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      const res = await api.createComplaint({
        ...form,
        submitted_at: new Date(form.submitted_at).toISOString(),
      });
      setCreateResult(res);
      setImagePreview(null);
      setForm((prev) => ({ ...prev, title: '', description: '' }));
      onToast(
        'success',
        res.assigned_cluster_id
          ? `Complaint ${res.complaint.id} submitted and linked to ${res.assigned_cluster_id}`
          : `Complaint ${res.complaint.id} submitted`
      );
      load();
      onDataChanged();
    } catch (err) {
      onToast('error', err instanceof Error ? err.message : 'Failed to submit complaint');
    } finally {
      setSubmitting(false);
    }
  };

  const handleStatusChange = async (id: string, newStatus: string) => {
    try {
      const updated = await api.updateComplaintStatus(id, newStatus);
      setComplaints((prev) => prev.map((c) => (c.id === id ? updated : c)));
      if (selected?.id === id) setSelected(updated);
      onToast('success', `${id} status updated to ${newStatus}`);
      onDataChanged();
    } catch (err) {
      onToast('error', err instanceof Error ? err.message : 'Failed to update status');
    }
  };

  const openDetail = (c: Complaint) => {
    setSelected(c);
    setEditing(false);
    setEditTitle(c.title);
    setEditDesc(c.description);
    setEditSeverity(c.severity);
    setEditStatus(c.status);
  };

  const handleSaveEdit = async () => {
    if (!selected) return;
    try {
      const updated = await api.updateComplaint(selected.id, {
        title: editTitle,
        description: editDesc,
        severity: editSeverity,
        status: editStatus,
      });
      setSelected(updated);
      setEditing(false);
      setComplaints((prev) => prev.map((c) => (c.id === updated.id ? updated : c)));
      onToast('success', `Updated ${updated.id}`);
      onDataChanged();
    } catch (err) {
      onToast('error', err instanceof Error ? err.message : 'Failed to save changes');
    }
  };

  return (
    <div className="space-y-5">
      {/* Filter & Action Bar */}
      <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm flex flex-col lg:flex-row gap-3 lg:items-center lg:justify-between">
        <form onSubmit={handleSearchSubmit} className="flex flex-wrap items-center gap-2.5 flex-1">
          <div className="relative flex-1 min-w-[220px] max-w-sm">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search ID, description, ward, cluster..."
              aria-label="Search grievances by ID, description, ward, or cluster"
              className="w-full pl-9 pr-3 py-2 text-sm border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500"
            />
          </div>

          <select
            value={category}
            onChange={(e) => setCategory(e.target.value)}
            aria-label="Filter by category"
            className="px-3 py-2 text-sm border border-slate-200 rounded-lg bg-white"
          >
            {CATEGORIES.map((c) => (
              <option key={c} value={c}>
                {c === 'All' ? 'All Categories' : c}
              </option>
            ))}
          </select>

          <select
            value={status}
            onChange={(e) => setStatus(e.target.value)}
            aria-label="Filter by status"
            className="px-3 py-2 text-sm border border-slate-200 rounded-lg bg-white"
          >
            {STATUSES.map((s) => (
              <option key={s} value={s}>
                {s === 'All' ? 'All Statuses' : s}
              </option>
            ))}
          </select>

          <select
            value={severity}
            onChange={(e) => setSeverity(e.target.value)}
            aria-label="Filter by severity"
            className="px-3 py-2 text-sm border border-slate-200 rounded-lg bg-white"
          >
            {SEVERITIES.map((sv) => (
              <option key={sv} value={sv}>
                {sv === 'All' ? 'All Severities' : sv}
              </option>
            ))}
          </select>

          <button
            type="submit"
            className="px-3.5 py-2 text-sm font-medium bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-lg"
          >
            Search
          </button>
        </form>

        <button
          type="button"
          onClick={() => {
            setCreateResult(null);
            setImagePreview(null);
            setShowAdd(true);
          }}
          className="inline-flex items-center justify-center gap-2 px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-sm font-medium shadow-sm shrink-0"
        >
          <Plus className="w-4 h-4" />
          Submit New Complaint
        </button>
      </div>

      {/* Complaints Table */}
      <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="px-5 py-3 border-b border-slate-200 flex items-center justify-between bg-slate-50/70">
          <span className="text-xs font-medium text-slate-600">
            Showing {complaints.length} grievance record{complaints.length === 1 ? '' : 's'}
          </span>
        </div>

        {loading ? (
          <div className="p-8 text-center text-sm text-slate-500">Loading grievance records...</div>
        ) : complaints.length === 0 ? (
          <div className="p-10 text-center text-sm text-slate-500">
            No complaints match the selected filters.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <caption className="sr-only">Citizen grievances with status and cluster links</caption>
              <thead>
                <tr className="border-b border-slate-200 text-[11px] font-semibold uppercase tracking-wider text-slate-500 bg-slate-50">
                  <th className="py-3 px-4">ID</th>
                  <th className="py-3 px-4">Description</th>
                  <th className="py-3 px-4">Category</th>
                  <th className="py-3 px-4">Ward / Location</th>
                  <th className="py-3 px-4">Date</th>
                  <th className="py-3 px-4">Severity</th>
                  <th className="py-3 px-4">Status</th>
                  <th className="py-3 px-4">Cluster</th>
                  <th className="py-3 px-4 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 text-sm">
                {complaints.map((c) => (
                  <tr key={c.id} className="hover:bg-slate-50/80 transition-colors">
                    <td className="py-3 px-4 font-mono text-xs font-semibold text-slate-700 whitespace-nowrap">
                      {c.id}
                    </td>
                    <td className="py-3 px-4 max-w-xs">
                      <div className="font-medium text-slate-900 truncate">{c.title}</div>
                      <div className="text-xs text-slate-500 truncate">{c.description}</div>
                    </td>
                    <td className="py-3 px-4 text-xs text-slate-700 whitespace-nowrap">{c.category}</td>
                    <td className="py-3 px-4 text-xs text-slate-600 whitespace-nowrap">{c.ward}</td>
                    <td className="py-3 px-4 text-xs text-slate-500 whitespace-nowrap">
                      {new Date(c.submitted_at).toLocaleDateString()}
                    </td>
                    <td className="py-3 px-4 whitespace-nowrap">
                      <LevelBadge level={c.severity} />
                    </td>
                    <td className="py-3 px-4 whitespace-nowrap">
                      <select
                        value={c.status}
                        onChange={(e) => handleStatusChange(c.id, e.target.value)}
                        aria-label={`Status for ${c.id}`}
                        className="text-xs border border-slate-200 rounded-md px-2 py-1 bg-white text-slate-700"
                      >
                        {STATUSES.filter((s) => s !== 'All').map((s) => (
                          <option key={s} value={s}>
                            {s}
                          </option>
                        ))}
                      </select>
                    </td>
                    <td className="py-3 px-4 whitespace-nowrap">
                      {c.cluster_id ? (
                        <button
                          onClick={() => onOpenCluster(c.cluster_id!)}
                          className="text-xs font-mono px-2 py-0.5 rounded bg-teal-50 text-teal-700 border border-teal-200 hover:bg-teal-100"
                        >
                          {c.cluster_id}
                        </button>
                      ) : (
                        <span className="text-xs text-slate-400">—</span>
                      )}
                    </td>
                    <td className="py-3 px-4 text-right whitespace-nowrap">
                      <button
                        onClick={() => openDetail(c)}
                        className="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-medium text-slate-700 bg-slate-100 hover:bg-slate-200 rounded-md"
                      >
                        <Eye className="w-3.5 h-3.5" /> View
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Complaint Detail / Edit Modal */}
      {selected && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label={`Complaint details for ${selected.id}`}
          className="fixed inset-0 z-50 bg-slate-900/50 flex items-center justify-center p-4"
        >
          <div className="bg-white rounded-xl border border-slate-200 max-w-2xl w-full max-h-[90vh] overflow-y-auto shadow-xl p-6 space-y-4">
            <div className="flex items-start justify-between gap-4">
              <div>
                <div className="flex items-center gap-2">
                  <span className="font-mono text-sm font-bold text-teal-700">{selected.id}</span>
                  <LevelBadge level={selected.severity} />
                  <StatusBadge status={selected.status} />
                  {selected.is_demo && <DemoBadge />}
                </div>
                <h3 className="text-lg font-semibold text-slate-900 mt-1">{selected.title}</h3>
              </div>
              <button
                type="button"
                onClick={() => setSelected(null)}
                aria-label="Close complaint details"
                className="text-slate-400 hover:text-slate-600 rounded focus:outline-none focus-visible:ring-2 focus-visible:ring-teal-500"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            {editing ? (
              <div className="space-y-3 border-t border-slate-200 pt-4">
                <div>
                  <label htmlFor="edit-complaint-title" className="block text-xs font-medium text-slate-600 mb-1">
                    Title
                  </label>
                  <input
                    id="edit-complaint-title"
                    value={editTitle}
                    onChange={(e) => setEditTitle(e.target.value)}
                    className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg"
                  />
                </div>
                <div>
                  <label htmlFor="edit-complaint-description" className="block text-xs font-medium text-slate-600 mb-1">
                    Description
                  </label>
                  <textarea
                    id="edit-complaint-description"
                    rows={3}
                    value={editDesc}
                    onChange={(e) => setEditDesc(e.target.value)}
                    className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg"
                  />
                </div>
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label htmlFor="edit-complaint-severity" className="block text-xs font-medium text-slate-600 mb-1">
                      Severity
                    </label>
                    <select
                      id="edit-complaint-severity"
                      value={editSeverity}
                      onChange={(e) => setEditSeverity(e.target.value as Severity)}
                      className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg"
                    >
                      {SEVERITIES.filter((s) => s !== 'All').map((s) => (
                        <option key={s} value={s}>
                          {s}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label htmlFor="edit-complaint-status" className="block text-xs font-medium text-slate-600 mb-1">
                      Status
                    </label>
                    <select
                      id="edit-complaint-status"
                      value={editStatus}
                      onChange={(e) => setEditStatus(e.target.value)}
                      className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg"
                    >
                      {STATUSES.filter((s) => s !== 'All').map((s) => (
                        <option key={s} value={s}>
                          {s}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>
                <div className="flex justify-end gap-2 pt-2">
                  <button
                    onClick={() => setEditing(false)}
                    className="px-3 py-1.5 text-sm text-slate-600 hover:bg-slate-100 rounded-lg"
                  >
                    Cancel
                  </button>
                  <button
                    onClick={handleSaveEdit}
                    className="px-4 py-1.5 text-sm font-medium bg-teal-600 hover:bg-teal-700 text-white rounded-lg"
                  >
                    Save Changes
                  </button>
                </div>
              </div>
            ) : (
              <>
                <p className="text-sm text-slate-700 leading-relaxed bg-slate-50 p-3.5 rounded-lg border border-slate-200">
                  {selected.description}
                </p>

                <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 text-xs">
                  <div className="p-2.5 rounded-lg bg-slate-50 border border-slate-100">
                    <div className="text-slate-400">Category</div>
                    <div className="font-medium text-slate-800 mt-0.5">{selected.category}</div>
                  </div>
                  <div className="p-2.5 rounded-lg bg-slate-50 border border-slate-100">
                    <div className="text-slate-400">Ward</div>
                    <div className="font-medium text-slate-800 mt-0.5">{selected.ward}</div>
                  </div>
                  <div className="p-2.5 rounded-lg bg-slate-50 border border-slate-100">
                    <div className="text-slate-400">Coordinates</div>
                    <div className="font-mono text-slate-800 mt-0.5">
                      {selected.latitude.toFixed(4)}, {selected.longitude.toFixed(4)}
                    </div>
                  </div>
                </div>

                {selected.ai_metadata && Object.keys(selected.ai_metadata).length > 0 && (
                  <div className="p-3.5 rounded-lg bg-teal-50/60 border border-teal-200 text-xs space-y-1.5">
                    <div className="font-semibold text-teal-900 flex items-center gap-1.5">
                      <Sparkles className="w-3.5 h-3.5 text-teal-600" /> AI Extraction Metadata
                    </div>
                    <div className="text-slate-700">
                      <span className="font-medium">Infrastructure:</span>{' '}
                      {String(selected.ai_metadata.relevant_infrastructure || 'N/A')}
                    </div>
                    <div className="text-slate-700">
                      <span className="font-medium">Issue Type:</span>{' '}
                      {String(selected.ai_metadata.issue_type || 'N/A')}
                    </div>
                    <div className="text-slate-500">
                      Mode: {String(selected.ai_metadata.analysis_mode || 'fallback')}
                    </div>
                  </div>
                )}

                <div className="flex items-center justify-between pt-2 border-t border-slate-200">
                  {selected.cluster_id ? (
                    <button
                      onClick={() => {
                        const cid = selected.cluster_id!;
                        setSelected(null);
                        onOpenCluster(cid);
                      }}
                      className="text-xs font-medium text-teal-700 hover:underline"
                    >
                      Inspect Root-Cause Cluster {selected.cluster_id} →
                    </button>
                  ) : (
                    <span className="text-xs text-slate-400">Standalone complaint</span>
                  )}
                  <button
                    onClick={() => setEditing(true)}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium bg-slate-100 hover:bg-slate-200 text-slate-800 rounded-lg"
                  >
                    <Edit3 className="w-3.5 h-3.5" /> Edit Complaint
                  </button>
                </div>
              </>
            )}
          </div>
        </div>
      )}

      {/* Add Complaint Modal */}
      {showAdd && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Submit new civic grievance"
          className="fixed inset-0 z-50 bg-slate-900/50 flex items-center justify-center p-4"
        >
          <div className="bg-white rounded-xl border border-slate-200 max-w-2xl w-full max-h-[90vh] overflow-y-auto shadow-xl p-6">
            <div className="flex items-center justify-between pb-3 border-b border-slate-200">
              <div>
                <h3 className="text-base font-semibold text-slate-900">Submit New Civic Grievance</h3>
                <p className="text-xs text-slate-500">
                  Automatically analyzed by AI and matched against existing complaint clusters
                </p>
              </div>
              <button
                type="button"
                onClick={() => setShowAdd(false)}
                aria-label="Close new complaint form"
                className="text-slate-400 hover:text-slate-600 rounded focus:outline-none focus-visible:ring-2 focus-visible:ring-teal-500"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            {createResult ? (
              <div className="mt-4 space-y-4">
                <div className="p-4 rounded-lg bg-emerald-50 border border-emerald-200 flex items-start gap-3">
                  <CheckCircle2 className="w-5 h-5 text-emerald-600 shrink-0 mt-0.5" />
                  <div className="text-sm">
                    <div className="font-semibold text-emerald-900">
                      Complaint {createResult.complaint.id} Recorded
                    </div>
                    <div className="text-emerald-800 mt-0.5">{createResult.cluster_assignment_note}</div>
                  </div>
                </div>

                <div className="p-4 rounded-lg bg-slate-50 border border-slate-200 text-xs space-y-1.5">
                  <div className="font-semibold text-slate-800">AI Structured Extraction</div>
                  <div>Summary: {createResult.ai_extraction.short_summary}</div>
                  <div>Infrastructure: {createResult.ai_extraction.relevant_infrastructure}</div>
                  <div>Keywords: {createResult.ai_extraction.relevant_keywords.join(', ')}</div>
                  <div className="text-slate-500">
                    Analysis Mode: {createResult.ai_extraction.analysis_mode} ({createResult.ai_extraction.model_name})
                  </div>
                </div>

                {createResult.similar_matches.length > 0 && (
                  <div className="space-y-2">
                    <div className="text-xs font-semibold text-slate-700">
                      Top Similar Historical Complaints Detected ({createResult.similar_matches.length})
                    </div>
                    {createResult.similar_matches.map((m) => (
                      <div
                        key={m.complaint_id}
                        className="p-2.5 rounded-lg border border-slate-200 text-xs flex items-center justify-between gap-2"
                      >
                        <div>
                          <span className="font-mono font-semibold">{m.complaint_id}</span> — {m.title}
                          <div className="text-slate-500 mt-0.5">{m.reason}</div>
                        </div>
                        <span className="font-semibold text-teal-700 shrink-0">
                          {Math.round(m.similarity_score * 100)}%
                        </span>
                      </div>
                    ))}
                  </div>
                )}

                <div className="flex justify-end gap-2 pt-2">
                  {createResult.assigned_cluster_id && (
                    <button
                      onClick={() => {
                        const cid = createResult.assigned_cluster_id!;
                        setShowAdd(false);
                        onOpenCluster(cid);
                      }}
                      className="px-4 py-2 text-sm font-medium bg-teal-600 text-white rounded-lg hover:bg-teal-700"
                    >
                      Open Cluster {createResult.assigned_cluster_id}
                    </button>
                  )}
                  <button
                    onClick={() => setShowAdd(false)}
                    className="px-4 py-2 text-sm font-medium bg-slate-100 text-slate-800 rounded-lg hover:bg-slate-200"
                  >
                    Done
                  </button>
                </div>
              </div>
            ) : (
              <form onSubmit={handleCreate} className="mt-4 space-y-4">
                <div>
                  <label htmlFor="complaint-title" className="block text-xs font-medium text-slate-700 mb-1">
                    Complaint Title *
                  </label>
                  <input
                    id="complaint-title"
                    required
                    minLength={3}
                    value={form.title}
                    onChange={(e) => setForm({ ...form, title: e.target.value })}
                    placeholder="e.g., Deep pothole near CMH Road bus stop"
                    className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg"
                  />
                </div>

                <div>
                  <label htmlFor="complaint-description" className="block text-xs font-medium text-slate-700 mb-1">
                    Detailed Description *
                  </label>
                  <textarea
                    id="complaint-description"
                    required
                    minLength={10}
                    rows={3}
                    value={form.description}
                    onChange={(e) => setForm({ ...form, description: e.target.value })}
                    placeholder="Describe the defect, exact landmark, duration, and civic impact..."
                    className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg"
                  />
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div>
                    <label htmlFor="complaint-category" className="block text-xs font-medium text-slate-700 mb-1">
                      Category
                    </label>
                    <select
                      id="complaint-category"
                      value={form.category}
                      onChange={(e) => setForm({ ...form, category: e.target.value })}
                      className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg"
                    >
                      {CATEGORIES.filter((c) => c !== 'All').map((c) => (
                        <option key={c} value={c}>
                          {c}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label htmlFor="complaint-ward" className="block text-xs font-medium text-slate-700 mb-1">
                      Ward / Area
                    </label>
                    <select
                      id="complaint-ward"
                      value={form.ward}
                      onChange={(e) => handleWardChange(e.target.value)}
                      className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg"
                    >
                      {Object.keys(WARD_COORDS).map((w) => (
                        <option key={w} value={w}>
                          {w}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>

                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                  <div>
                    <label htmlFor="complaint-latitude" className="block text-xs font-medium text-slate-700 mb-1">
                      Latitude
                    </label>
                    <input
                      id="complaint-latitude"
                      type="number"
                      step="0.0001"
                      required
                      value={form.latitude}
                      onChange={(e) => setForm({ ...form, latitude: parseFloat(e.target.value) })}
                      className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg font-mono"
                    />
                  </div>
                  <div>
                    <label htmlFor="complaint-longitude" className="block text-xs font-medium text-slate-700 mb-1">
                      Longitude
                    </label>
                    <input
                      id="complaint-longitude"
                      type="number"
                      step="0.0001"
                      required
                      value={form.longitude}
                      onChange={(e) => setForm({ ...form, longitude: parseFloat(e.target.value) })}
                      className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg font-mono"
                    />
                  </div>
                  <div>
                    <label htmlFor="complaint-severity" className="block text-xs font-medium text-slate-700 mb-1">
                      Severity
                    </label>
                    <select
                      id="complaint-severity"
                      value={form.severity}
                      onChange={(e) => setForm({ ...form, severity: e.target.value as Severity })}
                      className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg"
                    >
                      {SEVERITIES.filter((s) => s !== 'All').map((s) => (
                        <option key={s} value={s}>
                          {s}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label htmlFor="complaint-submitted-at" className="block text-xs font-medium text-slate-700 mb-1">
                      Submission Date
                    </label>
                    <input
                      id="complaint-submitted-at"
                      type="datetime-local"
                      value={form.submitted_at}
                      onChange={(e) => setForm({ ...form, submitted_at: e.target.value })}
                      className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg"
                    />
                  </div>
                </div>

                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">
                    Field Photo Attachment (Optional UI Preview)
                  </label>
                  <label className="flex items-center justify-center gap-2 border border-dashed border-slate-300 rounded-lg p-3 text-xs text-slate-500 hover:bg-slate-50 cursor-pointer">
                    <UploadCloud className="w-4 h-4 text-slate-400" />
                    <span>{imagePreview ? 'Image attached (preview ready)' : 'Attach site photo'}</span>
                    <input
                      type="file"
                      accept="image/*"
                      className="hidden"
                      onChange={(e) => {
                        const file = e.target.files?.[0];
                        if (file) setImagePreview(URL.createObjectURL(file));
                      }}
                    />
                  </label>
                  {imagePreview && (
                    <div className="mt-2 relative inline-block">
                      <img
                        src={imagePreview}
                        alt="Attached site preview"
                        className="max-h-44 rounded-lg border border-slate-200 object-cover"
                      />
                      <button
                        type="button"
                        onClick={() => setImagePreview(null)}
                        className="absolute top-1 right-1 p-1 rounded-full bg-white/90 border border-slate-200 text-slate-600 hover:text-rose-600"
                        aria-label="Remove attached photo"
                      >
                        <X className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  )}
                </div>

                <div className="flex justify-end gap-2 pt-2 border-t border-slate-200">
                  <button
                    type="button"
                    onClick={() => setShowAdd(false)}
                    className="px-4 py-2 text-sm text-slate-600 hover:bg-slate-100 rounded-lg"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    disabled={submitting}
                    className="inline-flex items-center gap-2 px-4 py-2 text-sm font-medium bg-teal-600 hover:bg-teal-700 text-white rounded-lg disabled:opacity-60"
                  >
                    <MapPin className="w-4 h-4" />
                    {submitting ? 'Analyzing & Matching...' : 'Submit & Run AI Match'}
                  </button>
                </div>
              </form>
            )}
          </div>
        </div>
      )}
    </div>
  );
};

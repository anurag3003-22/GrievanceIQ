import React, { useEffect, useMemo, useState } from 'react';
import { MapContainer, TileLayer, CircleMarker, Popup } from 'react-leaflet';
import { ArrowRight, Layers, MapPin } from 'lucide-react';
import { api } from '../services/api';
import type { ClusterSummary, Complaint } from '../types';
import { DemoBadge, LevelBadge, StatusBadge } from '../components/Badges';

interface HotspotMapProps {
  onOpenCluster: (clusterId: string) => void;
  onToast: (type: 'success' | 'error' | 'info', text: string) => void;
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
const SEVERITIES = ['All', 'Critical', 'High', 'Medium', 'Low'];

const PRIORITY_FILL: Record<string, string> = {
  Critical: '#e11d48',
  High: '#d97706',
  Medium: '#0d9488',
  Low: '#64748b',
};

export const HotspotMap: React.FC<HotspotMapProps> = ({ onOpenCluster, onToast }) => {
  const [clusters, setClusters] = useState<ClusterSummary[]>([]);
  const [complaints, setComplaints] = useState<Complaint[]>([]);
  const [loading, setLoading] = useState(true);

  const [category, setCategory] = useState('All');
  const [severity, setSeverity] = useState('All');
  const [recurrenceFilter, setRecurrenceFilter] = useState<'all' | 'recurring' | 'isolated'>('all');
  const [selectedHotspot, setSelectedHotspot] = useState<ClusterSummary | null>(null);

  useEffect(() => {
    const load = async () => {
      setLoading(true);
      try {
        const [cl, comp] = await Promise.all([api.getClusters(), api.getComplaints()]);
        setClusters(cl);
        setComplaints(comp);
        if (cl.length > 0) setSelectedHotspot(cl[0]);
      } catch (err) {
        onToast('error', err instanceof Error ? err.message : 'Failed to load map data');
      } finally {
        setLoading(false);
      }
    };
    load();
  }, []);

  const filteredClusters = useMemo(() => clusters.filter((cl) => {
    if (category !== 'All' && cl.category !== category) return false;
    if (severity !== 'All' && cl.priority_level !== severity) return false;
    if (recurrenceFilter === 'isolated') return false;
    return true;
  }), [clusters, category, severity, recurrenceFilter]);

  const filteredComplaints = useMemo(() => complaints.filter((c) => {
    if (category !== 'All' && c.category !== category) return false;
    if (severity !== 'All' && c.severity !== severity) return false;
    if (recurrenceFilter === 'recurring' && !c.is_recurring) return false;
    if (recurrenceFilter === 'isolated' && c.is_recurring) return false;
    return true;
  }), [complaints, category, severity, recurrenceFilter]);

  // Keep the side panel in sync when filters hide the currently selected hotspot.
  useEffect(() => {
    setSelectedHotspot((prev) => {
      if (prev && filteredClusters.some((c) => c.id === prev.id)) return prev;
      return filteredClusters[0] ?? null;
    });
  }, [filteredClusters]);

  return (
    <div className="space-y-4">
      {/* Filter Bar */}
      <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2.5">
          <select
            value={category}
            onChange={(e) => setCategory(e.target.value)}
            className="px-3 py-2 text-sm border border-slate-200 rounded-lg bg-white"
          >
            {CATEGORIES.map((c) => (
              <option key={c} value={c}>
                {c === 'All' ? 'All Categories' : c}
              </option>
            ))}
          </select>

          <select
            value={severity}
            onChange={(e) => setSeverity(e.target.value)}
            className="px-3 py-2 text-sm border border-slate-200 rounded-lg bg-white"
          >
            {SEVERITIES.map((s) => (
              <option key={s} value={s}>
                {s === 'All' ? 'All Severities / Priorities' : s}
              </option>
            ))}
          </select>

          <select
            value={recurrenceFilter}
            onChange={(e) => setRecurrenceFilter(e.target.value as 'all' | 'recurring' | 'isolated')}
            className="px-3 py-2 text-sm border border-slate-200 rounded-lg bg-white"
          >
            <option value="all">All Grievances & Hotspots</option>
            <option value="recurring">Recurring Hotspots Only</option>
            <option value="isolated">Isolated Complaints Only</option>
          </select>
        </div>

        <div className="flex items-center gap-4 text-xs text-slate-600">
          <span className="inline-flex items-center gap-1.5">
            <span className="w-3 h-3 rounded-full bg-rose-600 inline-block" /> Critical Hotspot
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="w-3 h-3 rounded-full bg-amber-600 inline-block" /> High Hotspot
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="w-3 h-3 rounded-full bg-teal-600 inline-block" /> Medium
          </span>
        </div>
      </div>

      {/* Map + Details Panel */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <div className="lg:col-span-8 bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden h-[560px] relative">
          {loading ? (
            <div className="h-full flex items-center justify-center text-sm text-slate-500">
              Loading OpenStreetMap & hotspot coordinates...
            </div>
          ) : (
            <MapContainer
              center={[12.9716, 77.5946]}
              zoom={11}
              style={{ height: '100%', width: '100%' }}
              scrollWheelZoom
            >
              <TileLayer
                attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
                url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
              />

              {/* Individual Complaint Pins */}
              {filteredComplaints.map((c) => (
                <CircleMarker
                  key={c.id}
                  center={[c.latitude, c.longitude]}
                  radius={4}
                  pathOptions={{
                    color: c.is_recurring ? '#0f766e' : '#64748b',
                    fillColor: c.is_recurring ? '#14b8a6' : '#94a3b8',
                    fillOpacity: 0.7,
                    weight: 1,
                  }}
                >
                  <Popup>
                    <div className="text-xs space-y-1 max-w-[220px]">
                      <div className="font-mono font-bold text-slate-800">{c.id}</div>
                      <div className="font-semibold text-slate-900">{c.title}</div>
                      <div className="text-slate-600">
                        {c.ward} • {c.category}
                      </div>
                      <div className="text-slate-500">
                        Severity: {c.severity} • Status: {c.status}
                      </div>
                    </div>
                  </Popup>
                </CircleMarker>
              ))}

              {/* Hotspot Cluster Markers */}
              {filteredClusters.map((cl) => {
                const color = PRIORITY_FILL[cl.priority_level] || '#0d9488';
                const radius = Math.min(26, Math.max(12, cl.total_complaints * 1.1));
                return (
                  <CircleMarker
                    key={cl.id}
                    center={[cl.latitude, cl.longitude]}
                    radius={radius}
                    pathOptions={{
                      color,
                      fillColor: color,
                      fillOpacity: 0.35,
                      weight: 2.5,
                    }}
                    eventHandlers={{
                      click: () => setSelectedHotspot(cl),
                    }}
                  >
                    <Popup>
                      <div className="text-xs space-y-1 max-w-[240px]">
                        <div className="font-mono font-bold text-teal-700">{cl.id}</div>
                        <div className="font-semibold text-slate-900">{cl.title}</div>
                        <div>
                          {cl.total_complaints} complaints • Priority: {cl.priority_level} ({cl.priority_score})
                        </div>
                      </div>
                    </Popup>
                  </CircleMarker>
                );
              })}
            </MapContainer>
          )}
        </div>

        {/* Right Details Panel */}
        <div className="lg:col-span-4 space-y-4">
          {selectedHotspot ? (
            <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-4">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <span className="font-mono text-xs font-bold text-teal-700">{selectedHotspot.id}</span>
                  <LevelBadge level={selectedHotspot.priority_level} />
                </div>
                {selectedHotspot.is_demo && <DemoBadge />}
              </div>

              <div>
                <h3 className="text-base font-bold text-slate-900">{selectedHotspot.title}</h3>
                <p className="text-xs text-slate-500 mt-1 flex items-center gap-1">
                  <MapPin className="w-3.5 h-3.5" /> {selectedHotspot.ward} ({selectedHotspot.latitude.toFixed(4)},{' '}
                  {selectedHotspot.longitude.toFixed(4)})
                </p>
              </div>

              <div className="grid grid-cols-2 gap-3 text-xs">
                <div className="p-3 rounded-lg bg-slate-50 border border-slate-100">
                  <div className="text-slate-500">Complaints in Hotspot</div>
                  <div className="text-lg font-bold text-slate-900">{selectedHotspot.total_complaints}</div>
                </div>
                <div className="p-3 rounded-lg bg-slate-50 border border-slate-100">
                  <div className="text-slate-500">Priority Score</div>
                  <div className="text-lg font-bold text-teal-700">{selectedHotspot.priority_score} / 100</div>
                </div>
              </div>

              <div className="flex items-center justify-between text-xs">
                <span className="text-slate-500">Category: {selectedHotspot.category}</span>
                <StatusBadge status={selectedHotspot.status} />
              </div>

              <button
                onClick={() => onOpenCluster(selectedHotspot.id)}
                className="w-full inline-flex items-center justify-center gap-2 px-4 py-2.5 text-sm font-medium bg-teal-600 hover:bg-teal-700 text-white rounded-lg"
              >
                <Layers className="w-4 h-4" />
                Open Root-Cause Analysis
                <ArrowRight className="w-4 h-4" />
              </button>
            </div>
          ) : (
            <div className="bg-white rounded-xl border border-slate-200 p-6 text-center text-sm text-slate-500">
              Click any hotspot circle on the map to inspect cluster details.
            </div>
          )}

          {/* Quick Hotspot Selector List */}
          <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
            <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-500 mb-2">
              Visible Hotspots ({filteredClusters.length})
            </h4>
            <div className="divide-y divide-slate-100 max-h-60 overflow-y-auto">
              {filteredClusters.map((cl) => (
                <button
                  key={cl.id}
                  onClick={() => setSelectedHotspot(cl)}
                  className={`w-full text-left py-2.5 px-2 rounded-lg text-xs flex items-center justify-between gap-2 ${
                    selectedHotspot?.id === cl.id ? 'bg-teal-50' : 'hover:bg-slate-50'
                  }`}
                >
                  <div className="min-w-0">
                    <div className="font-medium text-slate-900 truncate">{cl.title}</div>
                    <div className="text-slate-500">
                      {cl.ward} • {cl.total_complaints} complaints
                    </div>
                  </div>
                  <LevelBadge level={cl.priority_level} />
                </button>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};

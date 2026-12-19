import React, { useEffect, useState } from 'react';
import { FolderPlus, Archive, Edit3, Check, X, Layers } from 'lucide-react';
import { api } from '../services/api';
import { CampaignSummaryItem } from '../types';
import { PageId } from '../components/Sidebar';

interface CampaignManagerPageProps {
  selectedCampaign: string;
  onSelectCampaign: (campaignId: string) => void;
  onNavigate: (page: PageId) => void;
  onRefresh: () => void;
}

export const CampaignManagerPage: React.FC<CampaignManagerPageProps> = ({
  selectedCampaign,
  onSelectCampaign,
  onNavigate,
  onRefresh,
}) => {
  const [campaigns, setCampaigns] = useState<CampaignSummaryItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [includeArchived, setIncludeArchived] = useState(true);

  const [newName, setNewName] = useState('');
  const [newDesc, setNewDesc] = useState('');
  const [creating, setCreating] = useState(false);

  const [editingId, setEditingId] = useState<string | null>(null);
  const [editName, setEditName] = useState('');
  const [editDesc, setEditDesc] = useState('');

  const loadCampaigns = async () => {
    try {
      setLoading(true);
      setError(null);
      const list = await api.getCampaignDetails(includeArchived);
      setCampaigns(list);
    } catch (e: any) {
      setError(e?.message || 'Failed to load campaigns');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadCampaigns();
  }, [includeArchived]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newName.trim()) return;
    try {
      setCreating(true);
      setError(null);
      const created = await api.createCampaign({
        name: newName.trim(),
        description: newDesc.trim() || undefined,
      });
      setNewName('');
      setNewDesc('');
      onSelectCampaign(created.campaign_id);
      await loadCampaigns();
      onRefresh();
    } catch (err: any) {
      setError(err?.message || 'Failed to create campaign');
    } finally {
      setCreating(false);
    }
  };

  const handleSaveEdit = async (campaignId: string) => {
    if (!editName.trim()) return;
    try {
      await api.updateCampaign(campaignId, {
        name: editName.trim(),
        description: editDesc.trim(),
      });
      setEditingId(null);
      await loadCampaigns();
      onRefresh();
    } catch (err: any) {
      setError(err?.message || 'Failed to update campaign');
    }
  };

  const handleArchive = async (campaignId: string) => {
    try {
      await api.archiveCampaign(campaignId);
      await loadCampaigns();
      onRefresh();
    } catch (err: any) {
      setError(err?.message || 'Failed to archive campaign');
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
      <div className="glass-panel" style={{ padding: '20px', display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '12px' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
          <Layers size={20} color="#a855f7" />
          <div>
            <h2 style={{ fontSize: '18px', fontWeight: 700, color: '#fff', margin: 0 }}>
              Campaign Manager
            </h2>
            <p style={{ fontSize: '12px', color: 'var(--text-muted)', marginTop: '2px' }}>
              Create, rename, organize, and safely archive persistent Campaigns before or after running C2 operations.
            </p>
          </div>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: '12px', flexWrap: 'wrap' }}>
          <label className="glass-capsule" style={{ cursor: 'pointer', color: '#93c5fd' }}>
            <span>Import JSON Bundle</span>
            <input
              type="file"
              accept="application/json,.json"
              style={{ display: 'none' }}
              onChange={async (e) => {
                const file = e.target.files?.[0];
                if (!file) return;
                try {
                  const text = await file.text();
                  const bundle = JSON.parse(text);
                  const res = await api.importCampaignBundle(bundle);
                  await loadCampaigns();
                  onSelectCampaign(res.campaign_id);
                  onRefresh();
                } catch (err: any) {
                  setError(err?.message || 'Failed to import campaign bundle');
                } finally {
                  e.target.value = '';
                }
              }}
            />
          </label>
          <label style={{ display: 'flex', alignItems: 'center', gap: '8px', fontSize: '12px', color: 'var(--text-muted)', cursor: 'pointer' }}>
            <input
              type="checkbox"
              checked={includeArchived}
              onChange={(e) => setIncludeArchived(e.target.checked)}
            />
            <span>Show Archived</span>
          </label>
        </div>
      </div>

      {/* Create Campaign Form */}
      <form onSubmit={handleCreate} className="glass-panel" style={{ padding: '18px', display: 'flex', flexWrap: 'wrap', gap: '12px', alignItems: 'flex-end' }}>
        <div style={{ flex: '1 1 220px' }}>
          <label style={{ display: 'block', fontSize: '11px', color: 'var(--text-muted)', marginBottom: '4px' }}>
            Campaign Name *
          </label>
          <input
            type="text"
            placeholder="e.g. Red Exercise Alpha"
            value={newName}
            onChange={(e) => setNewName(e.target.value)}
            required
            className="glass-input"
            style={{ width: '100%' }}
          />
        </div>
        <div style={{ flex: '2 1 320px' }}>
          <label style={{ display: 'block', fontSize: '11px', color: 'var(--text-muted)', marginBottom: '4px' }}>
            Description (optional)
          </label>
          <input
            type="text"
            placeholder="Scope, objective, or exercise notes..."
            value={newDesc}
            onChange={(e) => setNewDesc(e.target.value)}
            className="glass-input"
            style={{ width: '100%' }}
          />
        </div>
        <button
          type="submit"
          disabled={creating || !newName.trim()}
          style={{
            background: 'rgba(114, 9, 183, 0.5)',
            border: '1px solid rgba(168, 85, 247, 0.6)',
            color: '#fff',
            borderRadius: '8px',
            padding: '9px 16px',
            fontSize: '12px',
            fontWeight: 700,
            cursor: 'pointer',
            display: 'flex',
            alignItems: 'center',
            gap: '6px',
          }}
        >
          <FolderPlus size={15} />
          <span>{creating ? 'Creating...' : 'Create Campaign'}</span>
        </button>
      </form>

      {error && (
        <div className="glass-panel" style={{ padding: '12px 16px', color: '#fca5a5', borderColor: 'rgba(239, 68, 68, 0.4)' }}>
          {error}
        </div>
      )}

      {/* Campaign List */}
      <div className="glass-panel" style={{ padding: '18px' }}>
        {loading && campaigns.length === 0 ? (
          <div style={{ padding: '24px', textAlign: 'center', color: 'var(--text-muted)' }}>Loading campaigns...</div>
        ) : campaigns.length === 0 ? (
          <div style={{ padding: '28px', textAlign: 'center', color: 'var(--text-muted)' }}>
            No campaigns found. Create your first Campaign above to organize independent Runs.
          </div>
        ) : (
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(320px, 1fr))', gap: '14px' }}>
            {campaigns.map((c) => {
              const isSelected = selectedCampaign === c.campaign_id;
              const isEditing = editingId === c.campaign_id;
              return (
                <div
                  key={c.campaign_id}
                  style={{
                    padding: '16px',
                    borderRadius: '10px',
                    background: isSelected ? 'rgba(114, 9, 183, 0.14)' : 'rgba(255, 255, 255, 0.03)',
                    border: `1px solid ${isSelected ? 'rgba(168, 85, 247, 0.6)' : 'var(--border-glass-bright)'}`,
                    display: 'flex',
                    flexDirection: 'column',
                    gap: '10px',
                  }}
                >
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: '8px' }}>
                    {isEditing ? (
                      <div style={{ flex: 1, display: 'flex', flexDirection: 'column', gap: '6px' }}>
                        <input
                          type="text"
                          value={editName}
                          onChange={(e) => setEditName(e.target.value)}
                          className="glass-input"
                        />
                        <input
                          type="text"
                          value={editDesc}
                          onChange={(e) => setEditDesc(e.target.value)}
                          placeholder="Description"
                          className="glass-input"
                        />
                      </div>
                    ) : (
                      <div>
                        <div style={{ fontSize: '15px', fontWeight: 700, color: '#fff' }}>{c.name}</div>
                        <div className="font-mono" style={{ fontSize: '11px', color: 'var(--text-dim)' }}>
                          {c.campaign_id} {c.is_legacy ? '• LEGACY' : ''}
                        </div>
                        {c.description && (
                          <p style={{ fontSize: '12px', color: 'var(--text-muted)', marginTop: '4px' }}>
                            {c.description}
                          </p>
                        )}
                      </div>
                    )}
                    <span
                      style={{
                        fontSize: '10px',
                        fontWeight: 700,
                        padding: '3px 8px',
                        borderRadius: '10px',
                        background:
                          c.status === 'ARCHIVED'
                            ? 'rgba(148, 163, 184, 0.2)'
                            : c.status === 'COMPLETED'
                            ? 'rgba(59, 130, 246, 0.2)'
                            : 'rgba(16, 185, 129, 0.2)',
                        color:
                          c.status === 'ARCHIVED'
                            ? '#cbd5e1'
                            : c.status === 'COMPLETED'
                            ? '#93c5fd'
                            : '#34d399',
                      }}
                    >
                      {c.status}
                    </span>
                  </div>

                  <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap', fontSize: '11px', color: 'var(--text-muted)' }}>
                    <span className="glass-capsule">Runs: <strong>{c.run_count}</strong></span>
                    <span className="glass-capsule">Events: <strong>{c.event_count}</strong></span>
                    <span className="glass-capsule">Agents: <strong>{c.agent_count}</strong></span>
                    <span className="glass-capsule">Active Alerts: <strong>{c.active_alerts}</strong></span>
                  </div>

                  <div style={{ fontSize: '11px', color: 'var(--text-dim)' }}>
                    Created: {new Date(c.created_at).toLocaleString()}
                  </div>

                  <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap', marginTop: 'auto' }}>
                    {isEditing ? (
                      <>
                        <button
                          onClick={() => handleSaveEdit(c.campaign_id)}
                          className="glass-capsule"
                          style={{ cursor: 'pointer', color: '#34d399' }}
                        >
                          <Check size={13} /> Save
                        </button>
                        <button
                          onClick={() => setEditingId(null)}
                          className="glass-capsule"
                          style={{ cursor: 'pointer', color: '#fca5a5' }}
                        >
                          <X size={13} /> Cancel
                        </button>
                      </>
                    ) : (
                      <>
                        <button
                          onClick={() => {
                            onSelectCampaign(c.campaign_id);
                            onNavigate('runs');
                          }}
                          className="glass-capsule"
                          style={{ cursor: 'pointer', color: '#c4b5fd' }}
                        >
                          View Runs
                        </button>
                        <button
                          onClick={() => {
                            onSelectCampaign(c.campaign_id);
                            onNavigate('c2_ops');
                          }}
                          className="glass-capsule"
                          style={{ cursor: 'pointer', color: '#93c5fd' }}
                        >
                          Run Scenario
                        </button>
                        <button
                          onClick={() => {
                            setEditingId(c.campaign_id);
                            setEditName(c.name);
                            setEditDesc(c.description || '');
                          }}
                          className="glass-capsule"
                          style={{ cursor: 'pointer' }}
                        >
                          <Edit3 size={12} /> Edit
                        </button>
                        <button
                          onClick={async () => {
                            try {
                              const bundle = await api.exportCampaignBundle(c.campaign_id);
                              const blob = new Blob([JSON.stringify(bundle, null, 2)], { type: 'application/json' });
                              const url = URL.createObjectURL(blob);
                              const a = document.createElement('a');
                              a.href = url;
                              a.download = `campaign_bundle_${c.campaign_id}.json`;
                              a.click();
                              URL.revokeObjectURL(url);
                            } catch (err: any) {
                              setError(err?.message || 'Failed to export campaign bundle');
                            }
                          }}
                          className="glass-capsule"
                          style={{ cursor: 'pointer', color: '#6ee7b7' }}
                        >
                          Export JSON
                        </button>
                        {c.status !== 'ARCHIVED' && (
                          <button
                            onClick={() => handleArchive(c.campaign_id)}
                            className="glass-capsule"
                            style={{ cursor: 'pointer', color: '#fbbf24' }}
                          >
                            <Archive size={12} /> Archive
                          </button>
                        )}
                      </>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
};

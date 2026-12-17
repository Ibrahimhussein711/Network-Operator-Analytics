import React, { useMemo, useState } from 'react';
import { Network, Server, Target, Cpu, AlertTriangle, Shield } from 'lucide-react';
import { AttackTopologyResponse, TopologyEdge, TopologyNode } from '../types';

interface TopologyGraphProps {
  topology: AttackTopologyResponse | null;
  loading?: boolean;
}

const STATUS_COLORS: Record<string, string> = {
  running: '#10b981',
  completed: '#3b82f6',
  stalled: '#f59e0b',
  timeout: '#ef4444',
  failed: '#dc2626',
  pending: '#8b5cf6',
};

function truncate(text: string, maxLen = 20): string {
  if (!text) return '';
  return text.length > maxLen ? `${text.slice(0, maxLen - 1)}…` : text;
}

export const TopologyGraph: React.FC<TopologyGraphProps> = ({ topology, loading }) => {
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);

  const layout = useMemo(() => {
    if (!topology || topology.nodes.length === 0) {
      return null;
    }

    const entities = topology.nodes.filter((n) => n.node_type === 'entity');
    const hosts = topology.nodes.filter((n) => n.node_type === 'host');
    const destinations = topology.nodes.filter((n) => n.node_type === 'destination');

    const maxRows = Math.max(1, entities.length, hosts.length, destinations.length);
    const rowHeight = 82;
    const svgHeight = Math.max(260, maxRows * rowHeight + 70);
    const svgWidth = 1040;

    const positions: Record<string, { x: number; y: number; node: TopologyNode }> = {};

    const placeColumn = (items: TopologyNode[], x: number) => {
      const totalSpan = items.length * rowHeight;
      const startY = (svgHeight - totalSpan) / 2 + rowHeight / 2 + 12;
      items.forEach((node, idx) => {
        positions[node.id] = { x, y: startY + idx * rowHeight, node };
      });
    };

    placeColumn(entities, 145);
    placeColumn(hosts, 485);
    placeColumn(destinations, 885);

    return { positions, svgWidth, svgHeight };
  }, [topology]);

  const selectedNode = useMemo(() => {
    if (!topology || !selectedNodeId) return null;
    return topology.nodes.find((n) => n.id === selectedNodeId) || null;
  }, [topology, selectedNodeId]);

  const relatedEdges = useMemo(() => {
    if (!topology || !selectedNodeId) return [];
    return topology.edges.filter((e) => e.source === selectedNodeId || e.target === selectedNodeId);
  }, [topology, selectedNodeId]);

  const isEdgeHighlighted = (edge: TopologyEdge) => {
    if (!selectedNodeId) return false;
    return edge.source === selectedNodeId || edge.target === selectedNodeId;
  };

  const summary = topology?.summary;

  return (
    <div className="card" style={{ marginBottom: '24px' }}>
      {/* Header + Summary Badges */}
      <div
        style={{
          display: 'flex',
          flexWrap: 'wrap',
          justifyContent: 'space-between',
          alignItems: 'center',
          gap: '12px',
          marginBottom: '16px',
        }}
      >
        <div>
          <div style={{ fontWeight: 700, fontSize: '15px', display: 'flex', alignItems: 'center', gap: '8px' }}>
            <Network size={18} color="#22d3ee" />
            <span>Attack & Pivot Topology Graph</span>
          </div>
          <div style={{ fontSize: '12px', color: 'var(--text-muted)', marginTop: '4px' }}>
            Correlated execution entities, pivot/compromised lab hosts, and C2/Exfil network destinations. Click any node to inspect.
          </div>
        </div>

        {summary && (
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '8px', fontSize: '12px' }}>
            <span
              className="font-mono"
              style={{
                padding: '4px 10px',
                borderRadius: '6px',
                background: 'rgba(59, 130, 246, 0.14)',
                border: '1px solid rgba(59, 130, 246, 0.35)',
                color: '#93c5fd',
              }}
            >
              Hosts: {summary.total_hosts}
            </span>
            <span
              className="font-mono"
              style={{
                padding: '4px 10px',
                borderRadius: '6px',
                background: summary.pivot_hosts.length > 0 ? 'rgba(245, 158, 11, 0.16)' : 'var(--bg-darker)',
                border: summary.pivot_hosts.length > 0 ? '1px solid rgba(245, 158, 11, 0.45)' : '1px solid var(--border)',
                color: summary.pivot_hosts.length > 0 ? '#fbbf24' : 'var(--text-muted)',
              }}
            >
              Pivots: {summary.pivot_hosts.length}
            </span>
            <span
              className="font-mono"
              style={{
                padding: '4px 10px',
                borderRadius: '6px',
                background: 'rgba(16, 185, 129, 0.14)',
                border: '1px solid rgba(16, 185, 129, 0.35)',
                color: '#6ee7b7',
              }}
            >
              Real Events: {summary.real_telemetry_events}
            </span>
            <span
              className="font-mono"
              style={{
                padding: '4px 10px',
                borderRadius: '6px',
                background: 'var(--bg-darker)',
                border: '1px solid var(--border)',
                color: 'var(--text-dim)',
              }}
            >
              Simulated: {summary.simulated_events}
            </span>
          </div>
        )}
      </div>

      {/* Empty or Loading State */}
      {loading && !topology ? (
        <div style={{ padding: '40px', textAlign: 'center', color: 'var(--text-muted)', fontSize: '13px' }}>
          Building attack topology graph...
        </div>
      ) : !layout || !topology ? (
        <div style={{ padding: '40px', textAlign: 'center', color: 'var(--text-dim)', fontSize: '13px' }}>
          No topology data available for the current filter scope.
        </div>
      ) : (
        <>
          {/* SVG Interactive Canvas */}
          <div
            style={{
              background: 'var(--bg-darker)',
              border: '1px solid var(--border)',
              borderRadius: '10px',
              maxHeight: '520px',
              overflowY: 'auto',
              padding: '8px',
            }}
          >
            <svg
              viewBox={`0 0 ${layout.svgWidth} ${layout.svgHeight}`}
              style={{ width: '100%', height: 'auto', display: 'block' }}
            >
              <defs>
                <marker
                  id="arrow-flow"
                  viewBox="0 0 10 10"
                  refX="8"
                  refY="5"
                  markerWidth="6"
                  markerHeight="6"
                  orient="auto-start-reverse"
                >
                  <path d="M 0 1 L 10 5 L 0 9 z" fill="#22d3ee" />
                </marker>
                <marker
                  id="arrow-struct"
                  viewBox="0 0 10 10"
                  refX="8"
                  refY="5"
                  markerWidth="5"
                  markerHeight="5"
                  orient="auto-start-reverse"
                >
                  <path d="M 0 1 L 10 5 L 0 9 z" fill="#64748b" />
                </marker>
              </defs>

              {/* Column Titles */}
              <text x="145" y="22" textAnchor="middle" fill="#94a3b8" fontSize="11" fontWeight="700">
                TRACKED ENTITIES
              </text>
              <text x="485" y="22" textAnchor="middle" fill="#94a3b8" fontSize="11" fontWeight="700">
                LAB & PIVOT HOSTS
              </text>
              <text x="885" y="22" textAnchor="middle" fill="#94a3b8" fontSize="11" fontWeight="700">
                DESTINATIONS / TARGETS
              </text>

              {/* Edges */}
              {topology.edges.map((edge, idx) => {
                const src = layout.positions[edge.source];
                const dst = layout.positions[edge.target];
                if (!src || !dst) return null;

                const highlighted = isEdgeHighlighted(edge);
                const dimmed = selectedNodeId !== null && !highlighted;

                if (edge.edge_type === 'spawned') {
                  const x1 = src.x - 102;
                  const y1 = src.y;
                  const x2 = dst.x - 102;
                  const y2 = dst.y;
                  const ctrlX = Math.min(x1, x2) - 42;
                  return (
                    <path
                      key={`edge-${idx}`}
                      d={`M ${x1} ${y1} C ${ctrlX} ${y1}, ${ctrlX} ${y2}, ${x2} ${y2}`}
                      fill="none"
                      stroke={highlighted ? '#c084fc' : '#7c3aed'}
                      strokeWidth={highlighted ? 2.2 : 1.4}
                      strokeDasharray="4 3"
                      opacity={dimmed ? 0.18 : 0.75}
                      markerEnd="url(#arrow-struct)"
                    />
                  );
                }

                const x1 = src.x + 102;
                const y1 = src.y;
                const x2 = dst.x - 102;
                const y2 = dst.y;
                const midX = (x1 + x2) / 2;
                const midY = (y1 + y2) / 2;

                const isFlow = edge.edge_type === 'network_flow';
                const flowLabel = isFlow
                  ? [
                      (edge.protocols || []).join('/').toUpperCase(),
                      (edge.ports || []).length > 0 ? `:${(edge.ports || []).join(',')}` : '',
                    ].join(' ')
                  : '';

                return (
                  <g key={`edge-${idx}`} opacity={dimmed ? 0.15 : 1}>
                    <line
                      x1={x1}
                      y1={y1}
                      x2={x2}
                      y2={y2}
                      stroke={isFlow ? (highlighted ? '#67e8f9' : '#06b6d4') : highlighted ? '#94a3b8' : '#475569'}
                      strokeWidth={isFlow ? (highlighted ? 2.6 : 1.8) : 1.2}
                      strokeDasharray={isFlow ? undefined : '5 4'}
                      markerEnd={isFlow ? 'url(#arrow-flow)' : 'url(#arrow-struct)'}
                    />
                    {isFlow && flowLabel && (
                      <g transform={`translate(${midX}, ${midY - 8})`}>
                        <rect
                          x="-66"
                          y="-11"
                          width="132"
                          height="16"
                          rx="4"
                          fill="#090d1a"
                          opacity="0.9"
                        />
                        <text
                          x="0"
                          y="0"
                          textAnchor="middle"
                          fill="#67e8f9"
                          fontSize="10"
                          fontFamily="JetBrains Mono, monospace"
                        >
                          {truncate(flowLabel, 20)}
                        </text>
                      </g>
                    )}
                  </g>
                );
              })}

              {/* Nodes */}
              {topology.nodes.map((node) => {
                const pos = layout.positions[node.id];
                if (!pos) return null;

                const isSelected = selectedNodeId === node.id;
                const isPivot = node.node_type === 'host' && (node.role === 'pivot' || node.roles_observed?.includes('pivot'));
                const statusColor = node.status ? STATUS_COLORS[node.status] || '#64748b' : undefined;

                let stroke = '#334155';
                let fill = '#0f172a';
                let badgeText = node.node_type.toUpperCase();
                let badgeColor = '#94a3b8';

                if (node.node_type === 'entity') {
                  stroke = statusColor || '#3b82f6';
                  badgeText = (node.entity_type || 'entity').toUpperCase();
                  badgeColor = statusColor || '#93c5fd';
                } else if (node.node_type === 'host') {
                  stroke = isPivot ? '#f59e0b' : '#3b82f6';
                  fill = isPivot ? '#1f1608' : '#0d1829';
                  badgeText = isPivot ? 'PIVOT HOST' : (node.role || 'host').toUpperCase();
                  badgeColor = isPivot ? '#fbbf24' : '#93c5fd';
                } else if (node.node_type === 'destination') {
                  stroke = '#06b6d4';
                  fill = '#081b26';
                  badgeText = (node.role || 'target').toUpperCase();
                  badgeColor = '#22d3ee';
                }

                return (
                  <g
                    key={node.id}
                    transform={`translate(${pos.x - 102}, ${pos.y - 29})`}
                    onClick={() => setSelectedNodeId(isSelected ? null : node.id)}
                    style={{ cursor: 'pointer' }}
                  >
                    <title>{`${node.label}${node.ip ? ` (${node.ip})` : ''} [${badgeText}]`}</title>
                    <rect
                      width="204"
                      height="58"
                      rx="8"
                      fill={fill}
                      stroke={isSelected ? '#ffffff' : stroke}
                      strokeWidth={isSelected ? 2.4 : 1.5}
                    />
                    <text
                      x="12"
                      y="20"
                      fill={badgeColor}
                      fontSize="10"
                      fontWeight="700"
                      fontFamily="JetBrains Mono, monospace"
                    >
                      {badgeText}
                      {node.status ? ` • ${String(node.status).toUpperCase()}` : ''}
                    </text>
                    <text
                      x="12"
                      y="38"
                      fill="#f8fafc"
                      fontSize="12"
                      fontWeight="700"
                      fontFamily="JetBrains Mono, monospace"
                    >
                      {truncate(node.label, 22)}
                    </text>
                    <text
                      x="12"
                      y="51"
                      fill="#94a3b8"
                      fontSize="10"
                      fontFamily="JetBrains Mono, monospace"
                    >
                      {node.ip
                        ? `IP: ${node.ip}`
                        : node.bytes_transferred_total
                        ? `Exfil: ${node.bytes_transferred_total.toLocaleString()} B`
                        : node.parent_id
                        ? `Parent: ${truncate(node.parent_id, 15)}`
                        : node.id}
                    </text>
                  </g>
                );
              })}
            </svg>
          </div>

          {/* Selected Node Inspector */}
          {selectedNode && (
            <div
              style={{
                marginTop: '14px',
                padding: '14px',
                borderRadius: '8px',
                background: 'var(--bg-darker)',
                border: '1px solid var(--border)',
                display: 'flex',
                flexWrap: 'wrap',
                justifyContent: 'space-between',
                gap: '16px',
                fontSize: '12px',
              }}
            >
              <div>
                <div style={{ fontWeight: 700, color: '#f8fafc', marginBottom: '4px', display: 'flex', alignItems: 'center', gap: '6px' }}>
                  {selectedNode.node_type === 'host' && <Server size={14} color="#fbbf24" />}
                  {selectedNode.node_type === 'destination' && <Target size={14} color="#22d3ee" />}
                  {selectedNode.node_type === 'entity' && <Cpu size={14} color="#a855f7" />}
                  <span className="font-mono">{selectedNode.label}</span>
                </div>
                <div style={{ color: 'var(--text-muted)' }}>
                  Type: <span className="font-mono">{selectedNode.node_type}</span>
                  {selectedNode.ip && (
                    <>
                      {' '}
                      | IP: <span className="font-mono">{selectedNode.ip}</span>
                    </>
                  )}
                  {selectedNode.role && (
                    <>
                      {' '}
                      | Role: <span className="font-mono">{selectedNode.role}</span>
                    </>
                  )}
                  {selectedNode.status && (
                    <>
                      {' '}
                      | Status: <span className="font-mono">{selectedNode.status}</span>
                    </>
                  )}
                </div>
              </div>

              <div style={{ color: 'var(--text-muted)' }}>
                Connected Links: <span className="font-mono" style={{ color: '#e2e8f0' }}>{relatedEdges.length}</span>
                {selectedNode.is_stalled && (
                  <span style={{ marginLeft: '12px', color: '#fbbf24', display: 'inline-flex', alignItems: 'center', gap: '4px' }}>
                    <AlertTriangle size={13} /> Stalled
                  </span>
                )}
                {selectedNode.role === 'pivot' && (
                  <span style={{ marginLeft: '12px', color: '#fbbf24', display: 'inline-flex', alignItems: 'center', gap: '4px' }}>
                    <Shield size={13} /> Pivot Point
                  </span>
                )}
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
};
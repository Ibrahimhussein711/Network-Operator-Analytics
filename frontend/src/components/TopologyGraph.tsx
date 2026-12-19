import React, { useMemo, useRef, useState } from 'react';
import {
  Network,
  Server,
  Target,
  Cpu,
  AlertTriangle,
  Shield,
  ZoomIn,
  ZoomOut,
  Maximize2,
  RotateCcw,
} from 'lucide-react';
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
  const [zoom, setZoom] = useState<number>(1);
  const [pan, setPan] = useState<{ x: number; y: number }>({ x: 0, y: 0 });
  const [dragging, setDragging] = useState(false);
  const [showEntities, setShowEntities] = useState(true);
  const [showHosts, setShowHosts] = useState(true);
  const [showDestinations, setShowDestinations] = useState(true);
  const dragStartRef = useRef<{ x: number; y: number; panX: number; panY: number } | null>(null);

  const layout = useMemo(() => {
    if (!topology || topology.nodes.length === 0) {
      return null;
    }

    const entities = showEntities ? topology.nodes.filter((n) => n.node_type === 'entity') : [];
    const hosts = showHosts ? topology.nodes.filter((n) => n.node_type === 'host') : [];
    const destinations = showDestinations ? topology.nodes.filter((n) => n.node_type === 'destination') : [];

    const rowHeight = 76;
    const headerOffset = 74;
    const svgWidth = 1080;

    const positions: Record<string, { x: number; y: number; node: TopologyNode }> = {};
    let maxBottomY = 260;

    const placeColumn = (items: TopologyNode[], x: number) => {
      if (items.length === 0) return;
      const step = items.length <= 4 ? 104 : rowHeight;
      items.forEach((node, idx) => {
        const y = headerOffset + idx * step;
        positions[node.id] = { x, y, node };
        if (y + 44 > maxBottomY) {
          maxBottomY = y + 44;
        }
      });
    };

    placeColumn(entities, 165);
    placeColumn(hosts, 520);
    placeColumn(destinations, 915);

    const svgHeight = Math.max(300, maxBottomY + 24);

    return { positions, svgWidth, svgHeight };
  }, [topology, showEntities, showHosts, showDestinations]);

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

  const handleZoomIn = () => setZoom((z) => Math.min(2.4, Number((z + 0.2).toFixed(2))));
  const handleZoomOut = () => setZoom((z) => Math.max(0.45, Number((z - 0.2).toFixed(2))));
  const handleFit = () => {
    setZoom(1);
    setPan({ x: 0, y: 0 });
  };

  const handleMouseDown = (e: React.MouseEvent<HTMLDivElement>) => {
    if ((e.target as HTMLElement).closest('[data-topo-node="true"]')) return;
    setDragging(true);
    dragStartRef.current = { x: e.clientX, y: e.clientY, panX: pan.x, panY: pan.y };
  };

  const handleMouseMove = (e: React.MouseEvent<HTMLDivElement>) => {
    if (!dragging || !dragStartRef.current) return;
    setPan({
      x: dragStartRef.current.panX + (e.clientX - dragStartRef.current.x),
      y: dragStartRef.current.panY + (e.clientY - dragStartRef.current.y),
    });
  };

  const handleMouseUp = () => {
    setDragging(false);
    dragStartRef.current = null;
  };

  const summary = topology?.summary;

  return (
    <div className="card" style={{ marginBottom: '20px' }}>
      {/* Header + Summary Badges + Zoom Controls */}
      <div
        style={{
          display: 'flex',
          flexWrap: 'wrap',
          justifyContent: 'space-between',
          alignItems: 'center',
          gap: '12px',
          marginBottom: '14px',
        }}
      >
        <div>
          <div style={{ fontWeight: 700, fontSize: '15px', display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
            <Network size={18} color="#22d3ee" />
            <span>Attack & Pivot Topology Graph</span>
            {topology?.campaign_id && (
              <span className="glass-capsule" style={{ fontSize: '11px', padding: '2px 8px' }}>
                <code>{topology.campaign_id}</code>
                {topology.run_id ? ` / ${topology.run_id}` : ''}
              </span>
            )}
          </div>
          <div style={{ fontSize: '12px', color: 'var(--text-muted)', marginTop: '4px' }}>
            Correlated entities, target/pivot hosts, and C2/exfiltration destinations. Click any node to inspect; drag canvas to pan.
          </div>
        </div>

        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '8px', alignItems: 'center' }}>
          {summary && (
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px', fontSize: '11px' }}>
              <span
                className="font-mono"
                style={{
                  padding: '4px 9px',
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
                  padding: '4px 9px',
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
                  padding: '4px 9px',
                  borderRadius: '6px',
                  background: 'var(--bg-darker)',
                  border: '1px solid var(--border)',
                  color: '#fbbf24',
                }}
              >
                Sim: {summary.simulated_events}
              </span>
              <span
                className="font-mono"
                style={{
                  padding: '4px 9px',
                  borderRadius: '6px',
                  background: 'var(--bg-darker)',
                  border: '1px solid var(--border)',
                  color: summary.real_telemetry_events > 0 ? '#6ee7b7' : 'var(--text-dim)',
                }}
              >
                External: {summary.real_telemetry_events}
              </span>
            </div>
          )}

          {/* Interactive Filter & Zoom/Fit Toolbar */}
          {layout && (
            <div style={{ display: 'flex', gap: '4px', alignItems: 'center', flexWrap: 'wrap' }}>
              <button
                type="button"
                aria-label="Toggle agents and entities"
                aria-pressed={showEntities}
                onClick={() => setShowEntities((v) => !v)}
                className="btn btn-outline"
                style={{ padding: '4px 8px', fontSize: '11px', opacity: showEntities ? 1 : 0.45 }}
              >
                Agents/Tasks
              </button>
              <button
                type="button"
                aria-label="Toggle hosts"
                aria-pressed={showHosts}
                onClick={() => setShowHosts((v) => !v)}
                className="btn btn-outline"
                style={{ padding: '4px 8px', fontSize: '11px', opacity: showHosts ? 1 : 0.45 }}
              >
                Hosts
              </button>
              <button
                type="button"
                aria-label="Toggle destinations"
                aria-pressed={showDestinations}
                onClick={() => setShowDestinations((v) => !v)}
                className="btn btn-outline"
                style={{ padding: '4px 8px', fontSize: '11px', opacity: showDestinations ? 1 : 0.45 }}
              >
                Destinations
              </button>
              <button type="button" aria-label="Zoom out topology" onClick={handleZoomOut} className="btn btn-outline" style={{ padding: '5px 8px' }} title="Zoom Out">
                <ZoomOut size={14} />
              </button>
              <span className="font-mono" style={{ fontSize: '11px', color: 'var(--text-muted)', minWidth: '40px', textAlign: 'center' }}>
                {Math.round(zoom * 100)}%
              </span>
              <button type="button" aria-label="Zoom in topology" onClick={handleZoomIn} className="btn btn-outline" style={{ padding: '5px 8px' }} title="Zoom In">
                <ZoomIn size={14} />
              </button>
              <button type="button" onClick={handleFit} className="btn btn-outline" style={{ padding: '5px 8px' }} title="Fit to Screen">
                <Maximize2 size={14} />
              </button>
              {selectedNodeId && (
                <button
                  type="button"
                  onClick={() => setSelectedNodeId(null)}
                  className="btn btn-outline"
                  style={{ padding: '5px 8px' }}
                  title="Clear Selection"
                >
                  <RotateCcw size={14} />
                </button>
              )}
            </div>
          )}
        </div>
      </div>

      {/* Legend */}
      {layout && (
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '14px', fontSize: '11px', color: 'var(--text-muted)', marginBottom: '10px' }}>
          <span><span style={{ color: '#10b981' }}>●</span> Active / Running</span>
          <span><span style={{ color: '#3b82f6' }}>●</span> Completed / Target Host</span>
          <span><span style={{ color: '#f59e0b' }}>●</span> Stalled / Pivot Host</span>
          <span><span style={{ color: '#ef4444' }}>●</span> Failed / Timed Out</span>
          <span><span style={{ color: '#7c3aed' }}>╌╌</span> Spawned (Parent→Child)</span>
          <span><span style={{ color: '#06b6d4' }}>──</span> Network Flow</span>
        </div>
      )}

      {/* Empty or Loading State */}
      {loading && !topology ? (
        <div style={{ padding: '40px', textAlign: 'center', color: 'var(--text-muted)', fontSize: '13px' }}>
          Building attack topology graph...
        </div>
      ) : !layout || !topology ? (
        <div style={{ padding: '40px', textAlign: 'center', color: 'var(--text-dim)', fontSize: '13px' }}>
          No topology data available for the current Campaign/Run scope. Execute a Run in C2 Operations to populate the graph.
        </div>
      ) : (
        <>
          {/* SVG Interactive Pan/Zoom Canvas */}
          <div
            onMouseDown={handleMouseDown}
            onMouseMove={handleMouseMove}
            onMouseUp={handleMouseUp}
            onMouseLeave={handleMouseUp}
            style={{
              background: 'var(--bg-darker)',
              border: '1px solid var(--border)',
              borderRadius: '10px',
              height: '480px',
              overflow: 'auto',
              cursor: dragging ? 'grabbing' : 'grab',
              position: 'relative',
              userSelect: 'none',
            }}
          >
            <svg
              viewBox={`0 0 ${layout.svgWidth} ${layout.svgHeight}`}
              style={{
                width: `${100 * zoom}%`,
                minWidth: `${layout.svgWidth * 0.65 * zoom}px`,
                height: 'auto',
                display: 'block',
                transform: `translate(${pan.x}px, ${pan.y}px)`,
                transition: dragging ? 'none' : 'transform 0.12s ease-out',
              }}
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
              <text x="165" y="24" textAnchor="middle" fill="#94a3b8" fontSize="11" fontWeight="700">
                TRACKED ENTITIES
              </text>
              <text x="520" y="24" textAnchor="middle" fill="#94a3b8" fontSize="11" fontWeight="700">
                LAB & PIVOT HOSTS
              </text>
              <text x="915" y="24" textAnchor="middle" fill="#94a3b8" fontSize="11" fontWeight="700">
                DESTINATIONS / C2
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
                  const ctrlX = Math.max(14, Math.min(x1, x2) - 42);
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
                        <rect x="-66" y="-11" width="132" height="16" rx="4" fill="#090d1a" opacity="0.9" />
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
                    data-topo-node="true"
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
                  {selectedNode.ip && <> | IP: <span className="font-mono">{selectedNode.ip}</span></>}
                  {selectedNode.role && <> | Role: <span className="font-mono">{selectedNode.role}</span></>}
                  {selectedNode.status && <> | Status: <span className="font-mono">{selectedNode.status}</span></>}
                  {selectedNode.parent_id && <> | Parent: <span className="font-mono">{selectedNode.parent_id}</span></>}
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

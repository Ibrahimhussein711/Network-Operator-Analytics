import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { Header } from '../components/Header';
import { OverviewPage } from '../pages/OverviewPage';
import { EntitiesPage } from '../pages/EntitiesPage';
import { TopologyGraph } from '../components/TopologyGraph';

describe('Project 07 Frontend UI & Empty States', () => {
  beforeEach(() => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({
          campaign_id: null,
          run_id: null,
          bucket_sec: 5,
          effective_bucket_sec: 5,
          start_ts: null,
          end_ts: null,
          total_events: 0,
          buckets: [],
          alert_markers: [],
        }),
      })
    );
  });

  it('renders live WebSocket status indicators in Header', () => {
    const baseProps = {
      campaigns: [],
      runs: [],
      selectedCampaign: '',
      selectedRun: '',
      onSelectCampaign: vi.fn(),
      onSelectRun: vi.fn(),
      isLive: true,
      isReady: true,
      c2Mode: {
        synthetic_mode: true,
        mode: 'synthetic' as const,
        environment: 'testing',
        trusted_sources_count: 0,
        trusted_sources_configured: false,
        c2_ingest_endpoint: '/api/v1/c2/ingest',
      },
      onTriggerWatchdogs: vi.fn().mockResolvedValue(undefined),
      onRefresh: vi.fn(),
    };

    const { rerender } = render(<Header {...baseProps} wsStatus="connected" />);
    expect(screen.getByText('WS Connected')).toBeInTheDocument();

    rerender(<Header {...baseProps} wsStatus="reconnecting" />);
    expect(screen.getByText('WS Reconnecting')).toBeInTheDocument();

    rerender(<Header {...baseProps} wsStatus="disconnected" />);
    expect(screen.getByText('WS Disconnected')).toBeInTheDocument();
  });

  it('renders OverviewPage empty state when no telemetry exists', () => {
    render(
      <OverviewPage
        overview={null}
        recentEvents={[]}
        activeAlerts={[]}
        onSelectEvent={vi.fn()}
        onNavigate={vi.fn()}
      />
    );
    expect(screen.getByText('No telemetry stream recorded yet.')).toBeInTheDocument();
    expect(screen.getByText('No events captured in this scope.')).toBeInTheDocument();
  });

  it('renders EntitiesPage host summary and opens host detail drawer', () => {
    const entities = [
      {
        entity_id: 'ag-01',
        entity_type: 'agent' as const,
        parent_id: null,
        campaign_id: 'c1',
        run_id: 'run-01',
        current_status: 'completed' as const,
        is_terminal: true,
        is_stalled: false,
        is_established: false,
        timeout_sec: null,
        first_seen_ts: '2026-12-19T10:00:00Z',
        last_seen_ts: '2026-12-19T10:01:00Z',
        last_received_at: '2026-12-19T10:01:00Z',
        bytes_transferred_total: 0,
        event_count: 3,
      },
    ];
    const events = [
      {
        event_id: 'e-1',
        schema_version: '1.0.0',
        campaign_id: 'c1',
        run_id: 'run-01',
        ts: '2026-12-19T10:00:00Z',
        source: 'p4_c2' as const,
        type: 'agent_registered',
        status: 'running' as const,
        host: { host_id: 'srv-target-01', ip: '10.0.1.10', role: 'target' },
        technique: { id: 'c2', internal_name: 'c2', attack_id: 'T1071', attack_name: 'App Layer', tactic: 'C2' },
        correlation: { entity_id: 'ag-01', entity_type: 'agent' as const, parent_id: null },
        details: {},
        metadata: { is_simulated: true, generator: 'gen_c2_traffic.py', inferred: false },
      },
    ];

    render(<EntitiesPage entities={entities} events={events} />);
    expect(screen.getByText('Host Summary (1)')).toBeInTheDocument();
    const hostCell = screen.getByText('srv-target-01');
    fireEvent.click(hostCell);
    expect(screen.getByRole('dialog', { name: /Host details for srv-target-01/i })).toBeInTheDocument();
  });

  it('renders TopologyGraph empty state when no topology data exists', () => {
    render(<TopologyGraph topology={null} loading={false} />);
    expect(screen.getByText(/No topology data available/i)).toBeInTheDocument();
  });
});

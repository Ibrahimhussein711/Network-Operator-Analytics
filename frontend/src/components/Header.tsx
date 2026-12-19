import React, { useState } from 'react';
import {
  Flame,
  CheckCircle2,
  ChevronDown,
  Loader2,
  RefreshCw,
  HelpCircle,
} from 'lucide-react';
import { C2ModeResponse } from '../types';

export type WsConnectionStatus = 'connected' | 'disconnected' | 'reconnecting';

interface HeaderProps {
  campaigns: string[];
  runs: string[];
  selectedCampaign: string;
  selectedRun: string;
  onSelectCampaign: (campaign: string) => void;
  onSelectRun: (run: string) => void;
  isLive: boolean;
  isReady: boolean;
  wsStatus: WsConnectionStatus;
  c2Mode: C2ModeResponse | null;
  onTriggerWatchdogs: () => Promise<void>;
  onRefresh: () => void;
  onOpenGuide?: () => void;
}

export const Header: React.FC<HeaderProps> = ({
  campaigns,
  runs,
  selectedCampaign,
  selectedRun,
  onSelectCampaign,
  onSelectRun,
  isLive,
  isReady,
  wsStatus,
  c2Mode,
  onTriggerWatchdogs,
  onRefresh,
  onOpenGuide,
}) => {
  const [loadingAction, setLoadingAction] = useState<string | null>(null);
  const [notification, setNotification] = useState<{ msg: string; type: 'success' | 'error' } | null>(null);

  const handleAction = async (name: string, fn: () => Promise<any>) => {
    try {
      setLoadingAction(name);
      await fn();
      setNotification({ msg: `${name} executed successfully`, type: 'success' });
      setTimeout(() => setNotification(null), 4000);
    } catch (e: any) {
      setNotification({ msg: `${name} failed: ${e.message}`, type: 'error' });
      setTimeout(() => setNotification(null), 5000);
    } finally {
      setLoadingAction(null);
    }
  };

  const isSynthetic = c2Mode?.synthetic_mode ?? true;
  const wsLabel =
    wsStatus === 'connected' ? 'WS Connected' : wsStatus === 'reconnecting' ? 'WS Reconnecting' : 'WS Disconnected';
  const wsColor =
    wsStatus === 'connected' ? '#10b981' : wsStatus === 'reconnecting' ? '#f59e0b' : '#ef4444';

  return (
    <header className="header">
      {/* Option 2 Left: Title & Subtitle */}
      <div className="header-title-container">
        <h1
          style={{
            fontSize: 'clamp(16px, 1.4vw, 20px)',
            fontWeight: 800,
            letterSpacing: '-0.3px',
            color: '#ffffff',
          }}
        >
          Network Operator Analytics Console
        </h1>
        <p
          style={{
            fontSize: 'clamp(11px, 0.9vw, 12px)',
            color: 'var(--text-muted)',
            fontWeight: 500,
            marginTop: '2px',
          }}
        >
          Monitor &bull; Analyze &bull; Respond
        </p>
      </div>

      {/* Option 2 Right: Scopes, Live Badge, Actions */}
      <div className="header-controls-container">
        {/* Campaign Capsule Dropdown */}
        <div className="glass-capsule">
          <span style={{ color: 'var(--text-muted)', fontWeight: 500 }}>Campaign:</span>
          <select
            value={selectedCampaign}
            onChange={(e) => onSelectCampaign(e.target.value)}
          >
            <option value="">ALL CAMPAIGNS</option>
            {campaigns.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
          <ChevronDown size={14} color="var(--text-muted)" />
        </div>

        {/* Run Capsule Dropdown */}
        <div className="glass-capsule">
          <span style={{ color: 'var(--text-muted)', fontWeight: 500 }}>Run:</span>
          <select
            value={selectedRun}
            onChange={(e) => onSelectRun(e.target.value)}
          >
            <option value="">ALL RUNS</option>
            {runs.map((r) => (
              <option key={r} value={r}>
                {r}
              </option>
            ))}
          </select>
          <ChevronDown size={14} color="var(--text-muted)" />
        </div>

        {/* Operating Mode Badge */}
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: '6px',
            padding: '5px 12px',
            borderRadius: '20px',
            fontSize: '11px',
            fontWeight: 700,
            letterSpacing: '0.4px',
            background: isSynthetic ? 'rgba(245, 158, 11, 0.16)' : 'rgba(16, 185, 129, 0.16)',
            border: `1px solid ${isSynthetic ? 'rgba(245, 158, 11, 0.4)' : 'rgba(16, 185, 129, 0.4)'}`,
            color: isSynthetic ? '#fbbf24' : '#34d399',
          }}
        >
          <span>{isSynthetic ? 'SYNTHETIC MODE' : 'LIVE INGESTION MODE'}</span>
        </div>

        {/* WebSocket Status Badge */}
        <div
          className="live-pill"
          title={`API: ${isLive && isReady ? 'Ready' : 'Checking'} | Stream: ${wsLabel}`}
          style={{ borderColor: `${wsColor}55` }}
        >
          <span
            className="pulse-dot"
            style={{ backgroundColor: wsColor, boxShadow: `0 0 8px ${wsColor}` }}
          />
          <span>{wsLabel}</span>
        </div>

        {/* Refresh Button */}
        <button
          onClick={onRefresh}
          title="Refresh Telemetry"
          style={{
            background: 'rgba(255, 255, 255, 0.05)',
            border: '1px solid var(--border-glass-bright)',
            color: 'var(--text-lavender)',
            borderRadius: '20px',
            padding: '6px 12px',
            fontSize: '12px',
            fontWeight: 600,
            cursor: 'pointer',
            display: 'flex',
            alignItems: 'center',
            gap: '5px',
          }}
        >
          <RefreshCw size={13} />
          <span>Refresh</span>
        </button>

        {/* Watchdog Trigger Button */}
        <button
          onClick={() => handleAction('Watchdogs', onTriggerWatchdogs)}
          disabled={loadingAction !== null}
          title="Trigger Watchdog Detection"
          style={{
            background: 'rgba(239, 35, 60, 0.15)',
            border: '1px solid rgba(239, 35, 60, 0.35)',
            color: '#ff4d6d',
            borderRadius: '20px',
            padding: '6px 14px',
            fontSize: '12px',
            fontWeight: 600,
            cursor: 'pointer',
            display: 'flex',
            alignItems: 'center',
            gap: '6px',
            transition: 'all 0.15s ease',
          }}
        >
          {loadingAction === 'Watchdogs' ? <Loader2 size={13} className="animate-spin" /> : <Flame size={13} />}
          <span>Watchdogs</span>
        </button>

        {onOpenGuide && (
          <button
            onClick={onOpenGuide}
            aria-label="Open Demo Guide"
            title="Two-Run Demo Guide"
            className="glass-capsule"
            style={{ cursor: 'pointer', color: '#93c5fd', fontWeight: 600 }}
          >
            <HelpCircle size={13} />
            <span>Demo Guide</span>
          </button>
        )}
      </div>

      {/* Floating toast notification */}
      {notification && (
        <div
          style={{
            position: 'fixed',
            bottom: '24px',
            right: '24px',
            background: notification.type === 'success' ? 'rgba(16, 185, 129, 0.9)' : 'rgba(239, 68, 68, 0.9)',
            color: 'white',
            padding: '10px 18px',
            borderRadius: '8px',
            fontSize: '13px',
            fontWeight: 600,
            boxShadow: '0 8px 24px rgba(0,0,0,0.5)',
            zIndex: 100,
            display: 'flex',
            alignItems: 'center',
            gap: '8px',
          }}
        >
          <CheckCircle2 size={16} />
          <span>{notification.msg}</span>
        </div>
      )}
    </header>
  );
};

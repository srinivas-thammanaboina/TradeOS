import React from 'react'
import { useQuery } from '@tanstack/react-query'
import { api } from '../api'
import { useWS } from '../ws'

const regimeColors: Record<string, string> = {
  trending: '#4ade80',
  range: '#60a5fa',
  event_day: '#f59e0b',
  low_vol: '#a78bfa',
  high_vol: '#ef4444',
  transitional: '#94a3b8',
  no_trade: '#dc2626',
}

const modeColors: Record<string, string> = {
  full: '#4ade80',
  reduced: '#fbbf24',
  defensive: '#f97316',
  blocked: '#ef4444',
}

export default function MarketState() {
  const { connected } = useWS()
  const { data: current } = useQuery({
    queryKey: ['market-state-current'],
    queryFn: api.getMarketStateCurrent,
    refetchInterval: 10000,
  })
  const { data: history } = useQuery({
    queryKey: ['market-state-history'],
    queryFn: api.getMarketStateHistory,
    refetchInterval: 30000,
  })
  const { data: eligibility } = useQuery({
    queryKey: ['playbook-eligibility'],
    queryFn: api.getPlaybookEligibility,
    refetchInterval: 30000,
  })
  const { data: windows } = useQuery({
    queryKey: ['session-windows'],
    queryFn: api.getSessionWindows,
    refetchInterval: 60000,
  })

  return (
    <div>
      <div style={{ display: 'flex', alignItems: 'center', gap: 16, marginBottom: 16 }}>
        <h2>Market State</h2>
        <span style={{
          fontSize: 11, padding: '2px 8px', borderRadius: 4,
          background: connected ? '#064e3b' : '#7f1d1d',
          color: connected ? '#4ade80' : '#ef4444',
        }}>
          {connected ? 'Live' : 'Offline'}
        </span>
      </div>

      {/* Current State Card */}
      <div style={{ display: 'flex', gap: 16, marginBottom: 24, flexWrap: 'wrap' }}>
        <div style={{ padding: 20, background: '#111', borderRadius: 8, minWidth: 180 }}>
          <div style={{ fontSize: 12, color: '#888', marginBottom: 4 }}>Regime</div>
          <div style={{
            fontSize: 24, fontWeight: 700,
            color: regimeColors[current?.regime] || '#888',
            textTransform: 'uppercase',
          }}>
            {current?.regime || '—'}
          </div>
        </div>

        <div style={{ padding: 20, background: '#111', borderRadius: 8, minWidth: 180 }}>
          <div style={{ fontSize: 12, color: '#888', marginBottom: 4 }}>Trade Mode</div>
          <div style={{
            fontSize: 24, fontWeight: 700,
            color: modeColors[current?.trade_mode] || '#888',
            textTransform: 'uppercase',
          }}>
            {current?.trade_mode || '—'}
          </div>
        </div>

        <div style={{ padding: 20, background: '#111', borderRadius: 8, minWidth: 140 }}>
          <div style={{ fontSize: 12, color: '#888', marginBottom: 4 }}>Confidence</div>
          <div style={{ fontSize: 24, fontWeight: 700 }}>
            {current?.confidence != null ? `${(current.confidence * 100).toFixed(0)}%` : '—'}
          </div>
        </div>

        <div style={{ padding: 20, background: '#111', borderRadius: 8, minWidth: 180 }}>
          <div style={{ fontSize: 12, color: '#888', marginBottom: 4 }}>Session Window</div>
          <div style={{ fontSize: 16, fontWeight: 600 }}>
            {windows?.current_window?.replace(/_/g, ' ') || '—'}
          </div>
          <div style={{ fontSize: 12, color: '#666' }}>
            mode: {windows?.current_mode || '—'}
          </div>
        </div>

        <div style={{ padding: 20, background: '#111', borderRadius: 8, minWidth: 140 }}>
          <div style={{ fontSize: 12, color: '#888', marginBottom: 4 }}>Trading</div>
          <div style={{
            fontSize: 18, fontWeight: 700,
            color: current?.blocked ? '#ef4444' : current?.trading_allowed ? '#4ade80' : '#fbbf24',
          }}>
            {current?.blocked ? 'BLOCKED' : current?.trading_allowed ? 'ALLOWED' : 'RESTRICTED'}
          </div>
        </div>
      </div>

      {/* Reason Codes */}
      {current?.reason_codes?.length > 0 && (
        <div style={{ marginBottom: 24 }}>
          <h3 style={{ marginBottom: 8, fontSize: 14, color: '#888' }}>Reason Codes</h3>
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
            {current.reason_codes.map((code: string, i: number) => (
              <span key={i} style={{
                padding: '4px 10px', background: '#1a1a2e', borderRadius: 4,
                fontSize: 12, color: '#a78bfa',
              }}>
                {code}
              </span>
            ))}
          </div>
        </div>
      )}

      {/* Playbook Eligibility */}
      <div style={{ display: 'flex', gap: 24, marginBottom: 24, flexWrap: 'wrap' }}>
        <div style={{ flex: 1, minWidth: 280 }}>
          <h3 style={{ marginBottom: 8, fontSize: 14, color: '#4ade80' }}>Eligible Playbooks</h3>
          {(eligibility?.eligible ?? []).map((pb: any) => (
            <div key={pb.playbook_code} style={{
              padding: 8, background: '#0a1a0a', borderRadius: 4, marginBottom: 4,
              border: '1px solid #1a3a1a', fontSize: 13,
            }}>
              {pb.playbook_code.replace(/_/g, ' ')}
            </div>
          ))}
          {!eligibility?.eligible?.length && (
            <p style={{ color: '#666', fontSize: 13 }}>No playbooks eligible</p>
          )}
        </div>

        <div style={{ flex: 1, minWidth: 280 }}>
          <h3 style={{ marginBottom: 8, fontSize: 14, color: '#ef4444' }}>Suppressed Playbooks</h3>
          {(eligibility?.suppressed ?? []).map((pb: any) => (
            <div key={pb.playbook_code} style={{
              padding: 8, background: '#1a0a0a', borderRadius: 4, marginBottom: 4,
              border: '1px solid #3a1a1a', fontSize: 13,
            }}>
              <span>{pb.playbook_code.replace(/_/g, ' ')}</span>
              <span style={{ color: '#888', marginLeft: 8, fontSize: 11 }}>
                {(pb.reason_codes || []).join(', ')}
              </span>
            </div>
          ))}
          {!eligibility?.suppressed?.length && (
            <p style={{ color: '#666', fontSize: 13 }}>None suppressed</p>
          )}
        </div>
      </div>

      {/* State Timeline */}
      <h3 style={{ marginBottom: 8, fontSize: 14, color: '#888' }}>Today's State Timeline</h3>
      <div style={{ maxHeight: 300, overflow: 'auto' }}>
        <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 12 }}>
          <thead>
            <tr style={{ borderBottom: '1px solid #333', color: '#666' }}>
              <th style={{ textAlign: 'left', padding: 6 }}>Time</th>
              <th style={{ textAlign: 'left', padding: 6 }}>Regime</th>
              <th style={{ textAlign: 'left', padding: 6 }}>Mode</th>
              <th style={{ textAlign: 'right', padding: 6 }}>Confidence</th>
              <th style={{ textAlign: 'left', padding: 6 }}>Reasons</th>
            </tr>
          </thead>
          <tbody>
            {(history?.snapshots ?? []).map((s: any) => (
              <tr key={s.id} style={{ borderBottom: '1px solid #1a1a1a' }}>
                <td style={{ padding: 6, color: '#888' }}>
                  {s.snapshot_time?.slice(11, 19)}
                </td>
                <td style={{ padding: 6, color: regimeColors[s.regime] || '#888' }}>
                  {s.regime}
                </td>
                <td style={{ padding: 6, color: modeColors[s.trade_mode] || '#888' }}>
                  {s.trade_mode}
                </td>
                <td style={{ padding: 6, textAlign: 'right' }}>
                  {s.confidence != null ? `${(s.confidence * 100).toFixed(0)}%` : '—'}
                </td>
                <td style={{ padding: 6, color: '#666' }}>
                  {(() => {
                    try { return JSON.parse(s.reason_codes || '[]').join(', ') }
                    catch { return s.reason_codes || '' }
                  })()}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {!history?.snapshots?.length && (
          <p style={{ color: '#666', padding: 16, textAlign: 'center' }}>No snapshots yet today</p>
        )}
      </div>
    </div>
  )
}

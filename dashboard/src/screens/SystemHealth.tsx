import React from 'react'
import { useQuery } from '@tanstack/react-query'
import { api } from '../api'

const tierColors: Record<string, string> = {
  healthy: '#4ade80', degraded: '#fbbf24', critical: '#f97316', emergency: '#ef4444',
}
const gradeColors: Record<string, string> = {
  excellent: '#4ade80', good: '#60a5fa', acceptable: '#fbbf24', poor: '#f97316', critical: '#ef4444',
}

export default function SystemHealth() {
  const { data: health } = useQuery({ queryKey: ['health-current'], queryFn: api.getHealthCurrent, refetchInterval: 10000 })
  const { data: quality } = useQuery({ queryKey: ['quality-today'], queryFn: api.getQualityToday, refetchInterval: 15000 })
  const { data: rolling } = useQuery({ queryKey: ['quality-rolling'], queryFn: api.getQualityRolling, refetchInterval: 10000 })
  const { data: governor } = useQuery({ queryKey: ['quality-governor'], queryFn: api.getQualityGovernor, refetchInterval: 10000 })
  const { data: anomalies } = useQuery({ queryKey: ['anomalies'], queryFn: api.getHealthAnomalies, refetchInterval: 30000 })

  const tier = health?.tier || 'unknown'

  return (
    <div>
      <h2 style={{ marginBottom: 16 }}>System Health</h2>

      {/* Health + Quality Summary */}
      <div style={{ display: 'flex', gap: 16, marginBottom: 24, flexWrap: 'wrap' }}>
        <div style={{ padding: 20, background: '#111', borderRadius: 8, minWidth: 180 }}>
          <div style={{ fontSize: 12, color: '#888' }}>Health Tier</div>
          <div style={{ fontSize: 24, fontWeight: 700, color: tierColors[tier] || '#888', textTransform: 'uppercase' }}>
            {tier}
          </div>
          <div style={{ fontSize: 12, color: '#666' }}>Penalty: {health?.penalty_points ?? 0} pts</div>
        </div>

        <div style={{ padding: 20, background: '#111', borderRadius: 8, minWidth: 160 }}>
          <div style={{ fontSize: 12, color: '#888' }}>Action</div>
          <div style={{ fontSize: 16, fontWeight: 600, color: health?.recommended_action === 'allow' ? '#4ade80' : '#fbbf24' }}>
            {health?.recommended_action?.replace(/_/g, ' ') || '—'}
          </div>
        </div>

        <div style={{ padding: 20, background: '#111', borderRadius: 8, minWidth: 160 }}>
          <div style={{ fontSize: 12, color: '#888' }}>Avg Slippage</div>
          <div style={{ fontSize: 20, fontWeight: 600 }}>{rolling?.avg_slippage_ticks ?? '—'} ticks</div>
        </div>

        <div style={{ padding: 20, background: '#111', borderRadius: 8, minWidth: 160 }}>
          <div style={{ fontSize: 12, color: '#888' }}>Avg Latency</div>
          <div style={{ fontSize: 20, fontWeight: 600 }}>{rolling?.avg_fill_latency_ms ?? '—'} ms</div>
        </div>

        <div style={{ padding: 20, background: '#111', borderRadius: 8, minWidth: 140 }}>
          <div style={{ fontSize: 12, color: '#888' }}>Poor Fill Rate</div>
          <div style={{ fontSize: 20, fontWeight: 600, color: (rolling?.poor_fill_rate ?? 0) > 0.3 ? '#ef4444' : '#4ade80' }}>
            {rolling?.poor_fill_rate != null ? `${(rolling.poor_fill_rate * 100).toFixed(0)}%` : '—'}
          </div>
        </div>

        {governor?.system_halted && (
          <div style={{ padding: 20, background: '#2a0000', border: '1px solid #ef4444', borderRadius: 8 }}>
            <div style={{ fontSize: 16, fontWeight: 700, color: '#ef4444' }}>QUALITY HALT</div>
          </div>
        )}
      </div>

      {/* Active Penalties */}
      {health?.active_penalties && Object.keys(health.active_penalties).length > 0 && (
        <div style={{ marginBottom: 24 }}>
          <h3 style={{ fontSize: 14, color: '#888', marginBottom: 8 }}>Active Penalties</h3>
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
            {Object.entries(health.active_penalties).map(([signal, points]: [string, any]) => (
              <div key={signal} style={{
                padding: '6px 12px', background: '#1a1a1a', border: '1px solid #333',
                borderRadius: 6, fontSize: 12,
              }}>
                <span style={{ color: '#fbbf24' }}>{signal.replace(/_/g, ' ')}</span>
                <span style={{ color: '#888', marginLeft: 8 }}>+{points}</span>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Grade Breakdown */}
      <div style={{ display: 'flex', gap: 24, marginBottom: 24, flexWrap: 'wrap' }}>
        <div style={{ flex: 1, minWidth: 280 }}>
          <h3 style={{ fontSize: 14, color: '#888', marginBottom: 8 }}>Fill Quality Grades</h3>
          <div style={{ display: 'flex', gap: 8 }}>
            {Object.entries(quality?.summary?.grade_breakdown ?? {}).map(([grade, count]: [string, any]) => (
              <div key={grade} style={{ textAlign: 'center', flex: 1 }}>
                <div style={{
                  height: Math.max(8, count * 12), background: gradeColors[grade] || '#666',
                  borderRadius: 4, marginBottom: 4, minWidth: 32,
                }} />
                <div style={{ fontSize: 11, color: gradeColors[grade] || '#666' }}>{grade}</div>
                <div style={{ fontSize: 12, color: '#888' }}>{count}</div>
              </div>
            ))}
          </div>
          <div style={{ fontSize: 12, color: '#666', marginTop: 6 }}>
            Total fills: {quality?.summary?.total_fills ?? 0}
          </div>
        </div>

        <div style={{ flex: 1, minWidth: 280 }}>
          <h3 style={{ fontSize: 14, color: '#888', marginBottom: 8 }}>Halted Instruments</h3>
          {(governor?.halted_instruments ?? []).length > 0 ? (
            (governor.halted_instruments).map((inst: string) => (
              <div key={inst} style={{
                padding: 8, background: '#1a0a0a', border: '1px solid #3a1a1a',
                borderRadius: 4, marginBottom: 4, fontSize: 13, color: '#ef4444',
              }}>{inst} — HALTED</div>
            ))
          ) : (
            <p style={{ color: '#4ade80', fontSize: 13 }}>No instruments halted</p>
          )}
        </div>
      </div>

      {/* Execution Quality Records */}
      <h3 style={{ fontSize: 14, color: '#888', marginBottom: 8 }}>Recent Fills</h3>
      <div style={{ maxHeight: 250, overflow: 'auto' }}>
        <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 12 }}>
          <thead>
            <tr style={{ borderBottom: '1px solid #333', color: '#666' }}>
              <th style={{ textAlign: 'left', padding: 6 }}>Time</th>
              <th style={{ textAlign: 'left', padding: 6 }}>Instrument</th>
              <th style={{ textAlign: 'right', padding: 6 }}>Fill Price</th>
              <th style={{ textAlign: 'right', padding: 6 }}>Slippage</th>
              <th style={{ textAlign: 'right', padding: 6 }}>Latency</th>
              <th style={{ textAlign: 'center', padding: 6 }}>Grade</th>
            </tr>
          </thead>
          <tbody>
            {(quality?.records ?? []).slice(0, 20).map((r: any, i: number) => (
              <tr key={i} style={{ borderBottom: '1px solid #1a1a1a' }}>
                <td style={{ padding: 6, color: '#888' }}>{r.created_at?.slice(11, 19)}</td>
                <td style={{ padding: 6 }}>{r.instrument_root}</td>
                <td style={{ padding: 6, textAlign: 'right' }}>{r.fill_price}</td>
                <td style={{ padding: 6, textAlign: 'right' }}>{r.slippage_ticks ?? '-'}t</td>
                <td style={{ padding: 6, textAlign: 'right' }}>{r.fill_latency_ms ?? '-'}ms</td>
                <td style={{ padding: 6, textAlign: 'center', color: gradeColors[r.quality_grade] || '#888' }}>
                  {r.quality_grade}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Anomalies */}
      <h3 style={{ fontSize: 14, color: '#888', marginTop: 24, marginBottom: 8 }}>Anomalies</h3>
      {(anomalies?.anomalies ?? []).length > 0 ? (
        (anomalies.anomalies).slice(0, 10).map((a: any, i: number) => (
          <div key={i} style={{
            padding: 8, borderBottom: '1px solid #1a1a1a', fontSize: 12,
            display: 'flex', justifyContent: 'space-between',
          }}>
            <span style={{ color: a.severity === 'halt' ? '#ef4444' : a.severity === 'degrade' ? '#f97316' : '#fbbf24' }}>
              [{a.severity}]
            </span>
            <span>{a.anomaly_type}</span>
            <span style={{ color: '#666' }}>{a.component}</span>
            <span style={{ color: '#555' }}>{a.created_at?.slice(11, 19)}</span>
          </div>
        ))
      ) : (
        <p style={{ color: '#4ade80', fontSize: 13 }}>No anomalies</p>
      )}
    </div>
  )
}

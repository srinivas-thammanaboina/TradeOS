import React from 'react'
import { useQuery } from '@tanstack/react-query'
import { api } from '../api'

const modeColors: Record<string, string> = {
  normal: '#4ade80',
  reduced: '#fbbf24',
  defensive: '#f97316',
  blocked: '#ef4444',
}

export default function RiskBudget() {
  const { data: summary } = useQuery({ queryKey: ['risk-summary'], queryFn: api.getRiskSummaryToday, refetchInterval: 10000 })
  const { data: allocations } = useQuery({ queryKey: ['risk-alloc'], queryFn: api.getRiskAllocationsToday, refetchInterval: 15000 })
  const { data: skips } = useQuery({ queryKey: ['risk-skips'], queryFn: api.getRiskSkipsToday, refetchInterval: 15000 })

  const budget = summary?.budget
  const pnl = summary?.session_pnl ?? 0
  const pnlColor = pnl >= 0 ? '#4ade80' : '#ef4444'

  return (
    <div>
      <h2 style={{ marginBottom: 16 }}>Risk Budget</h2>

      {/* Summary Cards */}
      <div style={{ display: 'flex', gap: 16, marginBottom: 24, flexWrap: 'wrap' }}>
        <div style={{ padding: 20, background: '#111', borderRadius: 8, minWidth: 160 }}>
          <div style={{ fontSize: 12, color: '#888' }}>Session P&L</div>
          <div style={{ fontSize: 24, fontWeight: 700, color: pnlColor }}>${pnl.toFixed(2)}</div>
        </div>

        <div style={{ padding: 20, background: '#111', borderRadius: 8, minWidth: 160 }}>
          <div style={{ fontSize: 12, color: '#888' }}>Budget Mode</div>
          <div style={{
            fontSize: 20, fontWeight: 700, textTransform: 'uppercase',
            color: modeColors[budget?.budget_mode] || '#888',
          }}>
            {budget?.budget_mode || '—'}
          </div>
        </div>

        <div style={{ padding: 20, background: '#111', borderRadius: 8, minWidth: 200 }}>
          <div style={{ fontSize: 12, color: '#888' }}>Budget</div>
          <div style={{ fontSize: 18, fontWeight: 600 }}>
            ${budget?.session_budget_remaining?.toFixed(2) ?? '—'}
            <span style={{ fontSize: 13, color: '#666' }}> / ${budget?.session_budget_total?.toFixed(2) ?? '—'}</span>
          </div>
          {budget && budget.session_budget_total > 0 && (
            <div style={{
              height: 4, background: '#333', borderRadius: 2, marginTop: 6,
            }}>
              <div style={{
                height: 4, borderRadius: 2,
                width: `${Math.max(0, Math.min(100, (budget.session_budget_remaining / budget.session_budget_total) * 100))}%`,
                background: budget.session_budget_remaining / budget.session_budget_total > 0.5 ? '#4ade80' :
                  budget.session_budget_remaining / budget.session_budget_total > 0.2 ? '#fbbf24' : '#ef4444',
              }} />
            </div>
          )}
        </div>

        <div style={{ padding: 20, background: '#111', borderRadius: 8, minWidth: 120 }}>
          <div style={{ fontSize: 12, color: '#888' }}>W / L</div>
          <div style={{ fontSize: 20 }}>{summary?.win_count ?? 0} / {summary?.loss_count ?? 0}</div>
        </div>

        <div style={{ padding: 20, background: '#111', borderRadius: 8, minWidth: 120 }}>
          <div style={{ fontSize: 12, color: '#888' }}>Skips</div>
          <div style={{ fontSize: 20 }}>{summary?.skip_count ?? 0}</div>
        </div>

        {summary?.halted && (
          <div style={{ padding: 20, background: '#2a0000', borderRadius: 8, border: '1px solid #ef4444', minWidth: 120 }}>
            <div style={{ fontSize: 16, fontWeight: 700, color: '#ef4444' }}>HALTED</div>
          </div>
        )}
      </div>

      {/* Skip Reason Breakdown */}
      {skips?.summary?.by_reason && Object.keys(skips.summary.by_reason).length > 0 && (
        <div style={{ marginBottom: 24 }}>
          <h3 style={{ marginBottom: 8, fontSize: 14, color: '#888' }}>Skip Reasons</h3>
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
            {Object.entries(skips.summary.by_reason).map(([reason, count]: [string, any]) => (
              <div key={reason} style={{
                padding: '6px 12px', background: '#1a1a1a', borderRadius: 6,
                border: '1px solid #333', fontSize: 12,
              }}>
                <span style={{ color: '#fbbf24' }}>{reason.replace(/_/g, ' ')}</span>
                <span style={{ color: '#888', marginLeft: 6 }}>×{count}</span>
              </div>
            ))}
          </div>
          {skips.summary.no_trade_day && (
            <div style={{ marginTop: 8, fontSize: 13, color: '#a78bfa' }}>
              No-trade day — this is a valid outcome when conditions don't support trading.
            </div>
          )}
        </div>
      )}

      {/* Allocation History */}
      <h3 style={{ marginBottom: 8, fontSize: 14, color: '#888' }}>Allocations</h3>
      <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 12, marginBottom: 24 }}>
        <thead>
          <tr style={{ borderBottom: '1px solid #333', color: '#666' }}>
            <th style={{ textAlign: 'left', padding: 6 }}>Time</th>
            <th style={{ textAlign: 'left', padding: 6 }}>Playbook</th>
            <th style={{ textAlign: 'left', padding: 6 }}>Decision</th>
            <th style={{ textAlign: 'right', padding: 6 }}>Qty</th>
            <th style={{ textAlign: 'right', padding: 6 }}>Max Loss</th>
            <th style={{ textAlign: 'left', padding: 6 }}>Reason</th>
          </tr>
        </thead>
        <tbody>
          {(allocations?.allocations ?? []).map((a: any, i: number) => (
            <tr key={i} style={{ borderBottom: '1px solid #1a1a1a' }}>
              <td style={{ padding: 6, color: '#888' }}>{a.created_at?.slice(11, 19)}</td>
              <td style={{ padding: 6 }}>{a.playbook_code?.replace(/_/g, ' ') || '—'}</td>
              <td style={{ padding: 6, color: a.allocation_decision?.includes('allocate') ? '#4ade80' : '#fbbf24' }}>
                {a.allocation_decision?.replace(/_/g, ' ')}
              </td>
              <td style={{ padding: 6, textAlign: 'right' }}>{a.allocated_qty ?? 0}</td>
              <td style={{ padding: 6, textAlign: 'right' }}>${Number(a.max_loss_dollars ?? 0).toFixed(2)}</td>
              <td style={{ padding: 6, color: '#666' }}>{a.reason?.slice(0, 50)}</td>
            </tr>
          ))}
          {!allocations?.allocations?.length && (
            <tr><td colSpan={6} style={{ padding: 16, color: '#666', textAlign: 'center' }}>No allocations yet</td></tr>
          )}
        </tbody>
      </table>

      {/* Skip Details */}
      <h3 style={{ marginBottom: 8, fontSize: 14, color: '#888' }}>Skip Details</h3>
      <div style={{ maxHeight: 250, overflow: 'auto' }}>
        {(skips?.skips ?? []).map((s: any, i: number) => (
          <div key={i} style={{
            display: 'flex', justifyContent: 'space-between', padding: 6,
            borderBottom: '1px solid #1a1a1a', fontSize: 12,
          }}>
            <span style={{ color: '#888' }}>{s.created_at?.slice(11, 19)}</span>
            <span>{s.instrument_root} {s.setup_id}</span>
            <span style={{ color: '#fbbf24' }}>{s.skip_reason?.replace(/_/g, ' ')}</span>
            <span style={{ color: '#666' }}>{s.rationale?.slice(0, 40)}</span>
          </div>
        ))}
        {!skips?.skips?.length && (
          <p style={{ color: '#666', textAlign: 'center', padding: 16 }}>No skips recorded</p>
        )}
      </div>
    </div>
  )
}

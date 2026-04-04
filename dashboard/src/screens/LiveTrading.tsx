import React from 'react'
import { useQuery } from '@tanstack/react-query'
import { api } from '../api'
import { useWS } from '../ws'

export default function LiveTrading() {
  const { connected } = useWS()
  const { data: session } = useQuery({ queryKey: ['session'], queryFn: api.getSessionToday, refetchInterval: 5000 })
  const { data: positions } = useQuery({ queryKey: ['positions'], queryFn: api.getPositionsToday, refetchInterval: 5000 })
  const { data: decisions } = useQuery({ queryKey: ['decisions'], queryFn: api.getDecisionsToday, refetchInterval: 5000 })

  const sess = session?.session
  const pnl = sess?.session_pnl ?? 0
  const pnlColor = pnl >= 0 ? '#4ade80' : '#ef4444'

  return (
    <div>
      <div style={{ display: 'flex', alignItems: 'center', gap: 16, marginBottom: 16 }}>
        <h2>Live Trading</h2>
        <span style={{ fontSize: 11, padding: '2px 8px', borderRadius: 4, background: connected ? '#064e3b' : '#7f1d1d', color: connected ? '#4ade80' : '#ef4444' }}>
          {connected ? 'WS Connected' : 'WS Disconnected'}
        </span>
      </div>

      {sess && (
        <div style={{ display: 'flex', gap: 16, marginBottom: 16 }}>
          <div style={{ padding: 16, background: '#111', borderRadius: 8, flex: 1 }}>
            <div style={{ fontSize: 12, color: '#888' }}>Session P&L</div>
            <div style={{ fontSize: 24, fontWeight: 700, color: pnlColor }}>${Number(pnl).toFixed(2)}</div>
          </div>
          <div style={{ padding: 16, background: '#111', borderRadius: 8, flex: 1 }}>
            <div style={{ fontSize: 12, color: '#888' }}>W / L / Skip</div>
            <div style={{ fontSize: 18 }}>{sess.win_count} / {sess.loss_count} / {sess.skip_count ?? 0}</div>
          </div>
          <div style={{ padding: 16, background: '#111', borderRadius: 8, flex: 1 }}>
            <div style={{ fontSize: 12, color: '#888' }}>Phase</div>
            <div style={{ fontSize: 18, textTransform: 'capitalize' }}>{sess.phase}</div>
          </div>
        </div>
      )}

      <h3 style={{ marginBottom: 8 }}>Positions</h3>
      <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13 }}>
        <thead>
          <tr style={{ borderBottom: '1px solid #333', color: '#888' }}>
            <th style={{ textAlign: 'left', padding: 8 }}>Instrument</th>
            <th style={{ textAlign: 'left', padding: 8 }}>Contract</th>
            <th style={{ textAlign: 'left', padding: 8 }}>Side</th>
            <th style={{ textAlign: 'right', padding: 8 }}>Qty</th>
            <th style={{ textAlign: 'right', padding: 8 }}>Entry</th>
            <th style={{ textAlign: 'right', padding: 8 }}>P&L</th>
          </tr>
        </thead>
        <tbody>
          {(positions?.positions ?? []).map((p: any) => (
            <tr key={p.id} style={{ borderBottom: '1px solid #222' }}>
              <td style={{ padding: 8 }}>{p.instrument_root}</td>
              <td style={{ padding: 8, color: '#888' }}>{p.contract_symbol}</td>
              <td style={{ padding: 8, color: p.side === 'long' ? '#4ade80' : '#ef4444' }}>{p.side}</td>
              <td style={{ padding: 8, textAlign: 'right' }}>{p.remaining_quantity}/{p.quantity}</td>
              <td style={{ padding: 8, textAlign: 'right' }}>{p.avg_entry_price}</td>
              <td style={{ padding: 8, textAlign: 'right', color: (p.realized_pnl ?? 0) >= 0 ? '#4ade80' : '#ef4444' }}>
                ${Number(p.realized_pnl ?? 0).toFixed(2)}
              </td>
            </tr>
          ))}
          {(!positions?.positions?.length) && <tr><td colSpan={6} style={{ padding: 16, color: '#666', textAlign: 'center' }}>No positions</td></tr>}
        </tbody>
      </table>

      <h3 style={{ marginTop: 24, marginBottom: 8 }}>Decisions</h3>
      <div style={{ maxHeight: 300, overflow: 'auto' }}>
        {(decisions?.decisions ?? []).map((d: any) => (
          <div key={d.id} style={{ padding: 8, borderBottom: '1px solid #1a1a1a', fontSize: 12 }}>
            <span style={{ color: '#888' }}>{d.setup_id}</span>{' '}
            <span style={{ color: d.decision_type === 'entry' ? '#4ade80' : d.decision_type === 'skip' ? '#fbbf24' : '#ef4444' }}>{d.decision_type}</span>{' '}
            <span style={{ color: '#666' }}>{d.rationale}</span>
          </div>
        ))}
      </div>
    </div>
  )
}

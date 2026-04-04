import React from 'react'
import { useQuery } from '@tanstack/react-query'
import { api } from '../api'

export default function Journal() {
  const { data } = useQuery({ queryKey: ['journal'], queryFn: () => api.getJournal() })

  return (
    <div>
      <h2 style={{ marginBottom: 16 }}>Trade Journal</h2>
      <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13 }}>
        <thead>
          <tr style={{ borderBottom: '1px solid #333', color: '#888' }}>
            <th style={{ textAlign: 'left', padding: 8 }}>Date</th>
            <th style={{ textAlign: 'left', padding: 8 }}>Instrument</th>
            <th style={{ textAlign: 'left', padding: 8 }}>Side</th>
            <th style={{ textAlign: 'right', padding: 8 }}>Entry</th>
            <th style={{ textAlign: 'right', padding: 8 }}>Exit</th>
            <th style={{ textAlign: 'right', padding: 8 }}>P&L</th>
            <th style={{ textAlign: 'right', padding: 8 }}>Ticks</th>
            <th style={{ textAlign: 'center', padding: 8 }}>Grade</th>
            <th style={{ textAlign: 'left', padding: 8 }}>Exit Reason</th>
          </tr>
        </thead>
        <tbody>
          {(data?.positions ?? []).map((p: any) => (
            <tr key={p.id} style={{ borderBottom: '1px solid #222' }}>
              <td style={{ padding: 8, color: '#888' }}>{p.session_date}</td>
              <td style={{ padding: 8 }}>{p.instrument_root}</td>
              <td style={{ padding: 8, color: p.side === 'long' ? '#4ade80' : '#ef4444' }}>{p.side}</td>
              <td style={{ padding: 8, textAlign: 'right' }}>{p.avg_entry_price}</td>
              <td style={{ padding: 8, textAlign: 'right' }}>{p.avg_exit_price ?? '-'}</td>
              <td style={{ padding: 8, textAlign: 'right', color: (p.realized_pnl ?? 0) >= 0 ? '#4ade80' : '#ef4444' }}>
                ${Number(p.realized_pnl ?? 0).toFixed(2)}
              </td>
              <td style={{ padding: 8, textAlign: 'right' }}>{p.realized_pnl_ticks ?? '-'}</td>
              <td style={{ padding: 8, textAlign: 'center' }}>{p.process_grade ?? '-'}</td>
              <td style={{ padding: 8, color: '#888' }}>{p.exit_reason ?? '-'}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p style={{ fontSize: 12, color: '#666', marginTop: 8 }}>Total: {data?.total ?? 0} trades</p>
    </div>
  )
}

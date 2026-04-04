import React from 'react'
import { useQuery } from '@tanstack/react-query'
import { api } from '../api'

export default function MemoryInsights() {
  const { data: retrieved } = useQuery({ queryKey: ['retrieved'], queryFn: api.getRetrievedSessions })
  const { data: all } = useQuery({ queryKey: ['allSessions'], queryFn: api.getPatternSessions })

  return (
    <div>
      <h2 style={{ marginBottom: 16 }}>Memory Insights</h2>
      <h3 style={{ marginBottom: 8 }}>Top Retrieved Sessions</h3>
      {(retrieved?.sessions ?? []).map((s: any) => (
        <div key={s.id} style={{ padding: 12, background: '#111', borderRadius: 6, marginBottom: 8 }}>
          <div style={{ display: 'flex', justifyContent: 'space-between' }}>
            <span>{s.session_date}</span>
            <span style={{ color: '#888' }}>Regime: {s.regime_tag ?? 'unknown'}</span>
            <span style={{ color: (s.session_pnl ?? 0) >= 0 ? '#4ade80' : '#ef4444' }}>${Number(s.session_pnl ?? 0).toFixed(2)}</span>
          </div>
          {s.lessons && <p style={{ fontSize: 12, color: '#888', marginTop: 4 }}>{s.lessons}</p>}
        </div>
      ))}
      <p style={{ fontSize: 12, color: '#666', marginTop: 16 }}>Total sessions in memory: {all?.total ?? 0}</p>
    </div>
  )
}

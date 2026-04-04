import React from 'react'
import { useQuery } from '@tanstack/react-query'
import { api } from '../api'

export default function BotProgress() {
  const { data } = useQuery({ queryKey: ['progress'], queryFn: api.getProgress })

  if (!data) return <p style={{ color: '#666' }}>Loading...</p>

  return (
    <div>
      <h2 style={{ marginBottom: 16 }}>Bot Progress</h2>
      <div style={{ display: 'flex', gap: 16, marginBottom: 24, flexWrap: 'wrap' }}>
        <div style={{ padding: 16, background: '#111', borderRadius: 8, minWidth: 150 }}>
          <div style={{ fontSize: 12, color: '#888' }}>Phase</div>
          <div style={{ fontSize: 20, textTransform: 'capitalize', color: '#4ade80' }}>{data.phase}</div>
        </div>
        <div style={{ padding: 16, background: '#111', borderRadius: 8, minWidth: 150 }}>
          <div style={{ fontSize: 12, color: '#888' }}>Sessions</div>
          <div style={{ fontSize: 20 }}>{data.total_sessions}</div>
          {data.sessions_to_apprentice > 0 && (
            <div style={{ fontSize: 11, color: '#888' }}>{data.sessions_to_apprentice} to Apprentice</div>
          )}
        </div>
        <div style={{ padding: 16, background: '#111', borderRadius: 8, minWidth: 150 }}>
          <div style={{ fontSize: 12, color: '#888' }}>Win Rate</div>
          <div style={{ fontSize: 20 }}>{(data.win_rate * 100).toFixed(1)}%</div>
        </div>
        <div style={{ padding: 16, background: '#111', borderRadius: 8, minWidth: 150 }}>
          <div style={{ fontSize: 12, color: '#888' }}>Total Trades</div>
          <div style={{ fontSize: 20 }}>{data.total_trades}</div>
        </div>
        <div style={{ padding: 16, background: '#111', borderRadius: 8, minWidth: 150 }}>
          <div style={{ fontSize: 12, color: '#888' }}>Domain</div>
          <div style={{ fontSize: 20, textTransform: 'capitalize' }}>{data.trading_domain}</div>
        </div>
      </div>

      <h3 style={{ marginBottom: 8 }}>Plan Accuracy Trend</h3>
      <div style={{ display: 'flex', gap: 8 }}>
        {(data.accuracy_trend ?? []).reverse().map((a: any, i: number) => (
          <div key={i} style={{ textAlign: 'center' }}>
            <div style={{
              width: 32, height: Math.max(8, (a.plan_accuracy_score ?? 0) * 100),
              background: (a.plan_accuracy_score ?? 0) >= 0.7 ? '#4ade80' : '#fbbf24',
              borderRadius: 4,
            }} />
            <div style={{ fontSize: 10, color: '#666', marginTop: 4 }}>{a.session_date?.slice(5)}</div>
          </div>
        ))}
      </div>

      <h3 style={{ marginTop: 24, marginBottom: 8 }}>Weekly P&L</h3>
      {(data.weekly_pnl ?? []).map((w: any, i: number) => (
        <div key={i} style={{ display: 'flex', justifyContent: 'space-between', padding: 4, fontSize: 13 }}>
          <span style={{ color: '#888' }}>{w.week?.slice(0, 10)}</span>
          <span style={{ color: (w.weekly_pnl ?? 0) >= 0 ? '#4ade80' : '#ef4444' }}>
            ${Number(w.weekly_pnl ?? 0).toFixed(2)}
          </span>
        </div>
      ))}
    </div>
  )
}

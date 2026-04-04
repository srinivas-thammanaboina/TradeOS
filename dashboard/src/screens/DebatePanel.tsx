import React, { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { api } from '../api'

export default function DebatePanel() {
  const queryClient = useQueryClient()
  const { data: open } = useQuery({ queryKey: ['debates-open'], queryFn: api.getOpenDebates })
  const { data: history } = useQuery({ queryKey: ['debates-history'], queryFn: api.getDebateHistory })
  const [notes, setNotes] = useState('')

  const respond = useMutation({
    mutationFn: ({ id, response }: { id: number; response: string }) =>
      api.respondToDebate(id, response, notes),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['debates-open'] })
      queryClient.invalidateQueries({ queryKey: ['debates-history'] })
      setNotes('')
    },
  })

  return (
    <div>
      <h2 style={{ marginBottom: 16 }}>Debate Panel</h2>
      <h3 style={{ color: '#fbbf24', marginBottom: 8 }}>Open Items</h3>
      {(open?.items ?? []).map((item: any) => (
        <div key={item.id} style={{ padding: 16, background: '#111', borderRadius: 8, marginBottom: 12 }}>
          <p style={{ fontWeight: 600 }}>{item.proposal}</p>
          <p style={{ fontSize: 12, color: '#888' }}>Confidence: {item.bot_confidence} | Priority: {item.priority_score}</p>
          <textarea
            placeholder="Your notes..." value={notes} onChange={e => setNotes(e.target.value)}
            style={{ width: '100%', padding: 8, marginTop: 8, background: '#1a1a1a', border: '1px solid #333', borderRadius: 4, color: '#e0e0e0', fontSize: 12, fontFamily: 'inherit' }}
            rows={2}
          />
          <div style={{ display: 'flex', gap: 6, marginTop: 8 }}>
            {['agree', 'disagree', 'needs_data', 'modify'].map(r => (
              <button key={r} onClick={() => respond.mutate({ id: item.id, response: r })}
                style={{ padding: '4px 12px', background: '#222', color: '#ccc', border: '1px solid #444', borderRadius: 4, cursor: 'pointer', fontSize: 11, fontFamily: 'inherit' }}>
                {r}
              </button>
            ))}
          </div>
        </div>
      ))}
      {!open?.items?.length && <p style={{ color: '#666' }}>No open debate items</p>}

      <h3 style={{ color: '#888', marginTop: 24, marginBottom: 8 }}>History</h3>
      {(history?.items ?? []).slice(0, 10).map((item: any) => (
        <div key={item.id} style={{ padding: 8, borderBottom: '1px solid #1a1a1a', fontSize: 12 }}>
          <span style={{ color: '#888' }}>{item.session_date}</span>{' '}
          <span>{item.proposal?.slice(0, 80)}</span>{' '}
          <span style={{ color: item.status === 'agreed' ? '#4ade80' : '#ef4444' }}>[{item.status}]</span>
        </div>
      ))}
    </div>
  )
}

import React, { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { api } from '../api'

export default function MorningPlan() {
  const queryClient = useQueryClient()
  const [planText, setPlanText] = useState('')
  const { data: plan } = useQuery({ queryKey: ['todayPlan'], queryFn: api.getTodayPlan, retry: false })
  const { data: preconditions } = useQuery({ queryKey: ['preconditions'], queryFn: api.getPreconditions })

  const upload = useMutation({
    mutationFn: () => api.uploadPlan(planText),
    onSuccess: () => { queryClient.invalidateQueries({ queryKey: ['todayPlan'] }); setPlanText('') },
  })
  const approve = useMutation({
    mutationFn: api.approvePlan,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['todayPlan'] }),
  })
  const reject = useMutation({
    mutationFn: api.rejectPlan,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['todayPlan'] }),
  })

  return (
    <div>
      <h2 style={{ marginBottom: 16 }}>Morning Plan</h2>
      {plan && (
        <div style={{ padding: 16, background: '#111', borderRadius: 8, marginBottom: 16 }}>
          <p>Status: <span style={{ color: plan.status === 'approved' ? '#4ade80' : '#fbbf24' }}>{plan.status}</span></p>
          <pre style={{ fontSize: 12, whiteSpace: 'pre-wrap', color: '#999' }}>{JSON.stringify(plan.plan_json, null, 2)}</pre>
        </div>
      )}
      <textarea
        value={planText} onChange={e => setPlanText(e.target.value)}
        placeholder="Enter your futures trading plan for today..."
        rows={8}
        style={{ width: '100%', padding: 12, background: '#1a1a1a', border: '1px solid #333', borderRadius: 6, color: '#e0e0e0', fontFamily: 'inherit', fontSize: 13, marginBottom: 12 }}
      />
      <div style={{ display: 'flex', gap: 8 }}>
        <button onClick={() => upload.mutate()} disabled={!planText} style={{ padding: '8px 16px', background: '#3b82f6', color: '#fff', border: 'none', borderRadius: 4, cursor: 'pointer', fontFamily: 'inherit' }}>Upload Plan</button>
        <button onClick={() => approve.mutate()} style={{ padding: '8px 16px', background: '#4ade80', color: '#000', border: 'none', borderRadius: 4, cursor: 'pointer', fontFamily: 'inherit' }}>Approve</button>
        <button onClick={() => reject.mutate()} style={{ padding: '8px 16px', background: '#ef4444', color: '#fff', border: 'none', borderRadius: 4, cursor: 'pointer', fontFamily: 'inherit' }}>Reject</button>
      </div>
    </div>
  )
}

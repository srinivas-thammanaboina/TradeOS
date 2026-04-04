import React, { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { api } from '../api'

export default function Retrospection() {
  const [reviewDate, setReviewDate] = useState(new Date().toISOString().slice(0, 10))
  const { data: eod } = useQuery({ queryKey: ['eod', reviewDate], queryFn: () => api.getEODReview(reviewDate), retry: false })

  return (
    <div>
      <h2 style={{ marginBottom: 16 }}>Retrospection</h2>
      <input
        type="date" value={reviewDate} onChange={e => setReviewDate(e.target.value)}
        style={{ padding: 8, background: '#1a1a1a', border: '1px solid #333', borderRadius: 4, color: '#e0e0e0', marginBottom: 16, fontFamily: 'inherit' }}
      />
      {eod ? (
        <div style={{ padding: 16, background: '#111', borderRadius: 8 }}>
          <pre style={{ fontSize: 12, whiteSpace: 'pre-wrap', color: '#ccc' }}>
            {JSON.stringify(eod.content, null, 2)}
          </pre>
        </div>
      ) : (
        <p style={{ color: '#666' }}>No EOD review found for {reviewDate}</p>
      )}
    </div>
  )
}

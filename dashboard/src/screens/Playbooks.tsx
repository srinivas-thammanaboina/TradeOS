import React, { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { api } from '../api'

const statusColors: Record<string, string> = {
  active: '#4ade80',
  disabled: '#ef4444',
  probation: '#fbbf24',
  retired: '#666',
}

export default function Playbooks() {
  const [selectedCode, setSelectedCode] = useState<string | null>(null)
  const { data: playbooks } = useQuery({ queryKey: ['playbooks'], queryFn: api.getPlaybooks })
  const { data: eligibility } = useQuery({ queryKey: ['playbook-elig-today'], queryFn: api.getPlaybookEligibilityToday })
  const { data: detail } = useQuery({
    queryKey: ['playbook-detail', selectedCode],
    queryFn: () => api.getPlaybook(selectedCode!),
    enabled: !!selectedCode,
  })

  const parse = (val: any) => {
    if (!val) return []
    if (Array.isArray(val)) return val
    try { return JSON.parse(val) } catch { return [] }
  }

  return (
    <div>
      <h2 style={{ marginBottom: 16 }}>Playbooks</h2>

      {/* Playbook List */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(320px, 1fr))', gap: 12, marginBottom: 24 }}>
        {(playbooks?.playbooks ?? []).map((pb: any) => {
          const isSelected = selectedCode === pb.playbook_code
          return (
            <div
              key={pb.playbook_code}
              onClick={() => setSelectedCode(isSelected ? null : pb.playbook_code)}
              style={{
                padding: 16, background: isSelected ? '#1a1a2e' : '#111', borderRadius: 8,
                border: `1px solid ${isSelected ? '#4ade80' : '#222'}`,
                cursor: 'pointer', transition: 'border-color 0.2s',
              }}
            >
              <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 6 }}>
                <span style={{ fontWeight: 600, fontSize: 14 }}>
                  {pb.playbook_code.replace(/_/g, ' ')}
                </span>
                <span style={{ fontSize: 11, color: statusColors[pb.status] || '#888', textTransform: 'uppercase' }}>
                  {pb.status}
                </span>
              </div>
              <p style={{ fontSize: 12, color: '#888', margin: 0, lineHeight: 1.4 }}>
                {pb.description?.slice(0, 100)}
              </p>
              <div style={{ display: 'flex', gap: 6, marginTop: 8, flexWrap: 'wrap' }}>
                {parse(pb.valid_regimes).map((r: string) => (
                  <span key={r} style={{
                    padding: '2px 6px', background: '#0a1a0a', border: '1px solid #1a3a1a',
                    borderRadius: 3, fontSize: 10, color: '#4ade80',
                  }}>{r}</span>
                ))}
                {parse(pb.invalid_regimes).map((r: string) => (
                  <span key={r} style={{
                    padding: '2px 6px', background: '#1a0a0a', border: '1px solid #3a1a1a',
                    borderRadius: 3, fontSize: 10, color: '#ef4444',
                  }}>{r}</span>
                ))}
              </div>
              <div style={{ fontSize: 11, color: '#666', marginTop: 6 }}>
                Instruments: {parse(pb.allowed_instruments).join(', ') || 'all'}
                {' | '}Max attempts: {pb.max_daily_attempts}
              </div>
            </div>
          )
        })}
      </div>

      {/* Detail Panel */}
      {detail?.playbook && (
        <div style={{ padding: 20, background: '#111', borderRadius: 8, marginBottom: 24 }}>
          <h3 style={{ marginBottom: 12, color: '#4ade80' }}>
            {detail.playbook.name}
          </h3>
          <p style={{ fontSize: 13, color: '#ccc', marginBottom: 12 }}>{detail.playbook.description}</p>

          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: 12, fontSize: 12 }}>
            <div>
              <div style={{ color: '#888' }}>Valid Regimes</div>
              <div>{parse(detail.playbook.valid_regimes).join(', ') || 'none'}</div>
            </div>
            <div>
              <div style={{ color: '#888' }}>Session Windows</div>
              <div>{parse(detail.playbook.valid_session_windows).map((w: string) => w.replace(/_/g, ' ')).join(', ') || 'all'}</div>
            </div>
            <div>
              <div style={{ color: '#888' }}>Expected MAE / MFE</div>
              <div>{detail.playbook.expected_mae_ticks ?? '—'} / {detail.playbook.expected_mfe_ticks ?? '—'} ticks</div>
            </div>
          </div>

          {/* Version History */}
          {detail.versions?.length > 0 && (
            <div style={{ marginTop: 16 }}>
              <h4 style={{ fontSize: 13, color: '#888', marginBottom: 6 }}>Version History</h4>
              {detail.versions.map((v: any) => (
                <div key={v.id} style={{ fontSize: 11, color: '#666', padding: '2px 0' }}>
                  v{v.version} — {v.created_by} — {v.created_at?.slice(0, 10)}
                  {v.logic_summary && <span style={{ color: '#888' }}> — {v.logic_summary.slice(0, 60)}</span>}
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Today's Eligibility Events */}
      <h3 style={{ marginBottom: 8, fontSize: 14, color: '#888' }}>Today's Eligibility Events</h3>
      <div style={{ maxHeight: 250, overflow: 'auto' }}>
        {(eligibility?.events ?? []).map((e: any, i: number) => (
          <div key={i} style={{
            display: 'flex', justifyContent: 'space-between', padding: 6,
            borderBottom: '1px solid #1a1a1a', fontSize: 12,
          }}>
            <span style={{ color: e.eligible ? '#4ade80' : '#ef4444' }}>
              {e.eligible ? 'ELIGIBLE' : 'SUPPRESSED'}
            </span>
            <span>{e.playbook_code?.replace(/_/g, ' ') || e.playbook_name}</span>
            <span style={{ color: '#666' }}>
              {(() => { try { return JSON.parse(e.reason_codes || '[]').join(', ') } catch { return '' } })()}
            </span>
            <span style={{ color: '#555' }}>{e.created_at?.slice(11, 19)}</span>
          </div>
        ))}
        {!eligibility?.events?.length && (
          <p style={{ color: '#666', textAlign: 'center', padding: 16 }}>No eligibility events yet today</p>
        )}
      </div>
    </div>
  )
}

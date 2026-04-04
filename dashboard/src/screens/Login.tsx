import React, { useState } from 'react'
import { api } from '../api'

export default function Login({ onLogin }: { onLogin: () => void }) {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError('')
    try {
      await api.login(email, password)
      onLogin()
    } catch (err: any) {
      setError(err.message || 'Login failed')
    }
  }

  return (
    <div style={{ display: 'flex', justifyContent: 'center', alignItems: 'center', minHeight: '100vh' }}>
      <form onSubmit={handleSubmit} style={{ width: 320, padding: 32, background: '#111', borderRadius: 8 }}>
        <h2 style={{ color: '#4ade80', marginBottom: 24 }}>TradeOS Futures</h2>
        <input
          type="email" placeholder="Email" value={email} onChange={e => setEmail(e.target.value)}
          style={{ width: '100%', padding: 10, marginBottom: 12, background: '#1a1a1a', border: '1px solid #333', borderRadius: 4, color: '#e0e0e0', fontFamily: 'inherit' }}
        />
        <input
          type="password" placeholder="Password" value={password} onChange={e => setPassword(e.target.value)}
          style={{ width: '100%', padding: 10, marginBottom: 16, background: '#1a1a1a', border: '1px solid #333', borderRadius: 4, color: '#e0e0e0', fontFamily: 'inherit' }}
        />
        {error && <p style={{ color: '#ef4444', fontSize: 13, marginBottom: 12 }}>{error}</p>}
        <button type="submit" style={{ width: '100%', padding: 10, background: '#4ade80', color: '#000', border: 'none', borderRadius: 4, fontWeight: 600, cursor: 'pointer', fontFamily: 'inherit' }}>
          Login
        </button>
      </form>
    </div>
  )
}

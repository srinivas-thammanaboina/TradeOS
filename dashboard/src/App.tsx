import React, { useState } from 'react'
import { WSProvider } from './ws'
import Login from './screens/Login'
import MorningPlan from './screens/MorningPlan'
import LiveTrading from './screens/LiveTrading'
import MarketState from './screens/MarketState'
import Playbooks from './screens/Playbooks'
import RiskBudget from './screens/RiskBudget'
import SystemHealth from './screens/SystemHealth'
import Journal from './screens/Journal'
import Retrospection from './screens/Retrospection'
import DebatePanel from './screens/DebatePanel'
import MemoryInsights from './screens/MemoryInsights'
import BotProgress from './screens/BotProgress'

type Screen = 'plan' | 'live' | 'state' | 'playbooks' | 'risk' | 'health' | 'journal' | 'review' | 'debate' | 'memory' | 'progress'

export default function App() {
  const [loggedIn, setLoggedIn] = useState(!!document.cookie.includes('access_token'))
  const [screen, setScreen] = useState<Screen>('live')

  if (!loggedIn) return <Login onLogin={() => setLoggedIn(true)} />

  const screens: Record<Screen, React.ReactNode> = {
    plan: <MorningPlan />,
    live: <LiveTrading />,
    state: <MarketState />,
    playbooks: <Playbooks />,
    risk: <RiskBudget />,
    health: <SystemHealth />,
    journal: <Journal />,
    review: <Retrospection />,
    debate: <DebatePanel />,
    memory: <MemoryInsights />,
    progress: <BotProgress />,
  }

  const navItems: { key: Screen; label: string }[] = [
    { key: 'plan', label: 'Plan' },
    { key: 'live', label: 'Live' },
    { key: 'state', label: 'State' },
    { key: 'playbooks', label: 'Playbooks' },
    { key: 'risk', label: 'Risk' },
    { key: 'health', label: 'Health' },
    { key: 'journal', label: 'Journal' },
    { key: 'review', label: 'Review' },
    { key: 'debate', label: 'Debate' },
    { key: 'memory', label: 'Memory' },
    { key: 'progress', label: 'Progress' },
  ]

  return (
    <WSProvider>
      <div style={{ minHeight: '100vh', background: '#0a0a0b', color: '#e0e0e0' }}>
        <nav style={{
          display: 'flex', alignItems: 'center', gap: 16, padding: '12px 24px',
          borderBottom: '1px solid #222', background: '#0f0f10',
        }}>
          <span style={{ fontWeight: 700, fontSize: 16, color: '#4ade80', marginRight: 24 }}>
            TradeOS Futures
          </span>
          {navItems.map(({ key, label }) => (
            <button
              key={key}
              onClick={() => setScreen(key)}
              style={{
                background: screen === key ? '#1a1a2e' : 'transparent',
                color: screen === key ? '#4ade80' : '#888',
                border: 'none', padding: '6px 14px', borderRadius: 6,
                cursor: 'pointer', fontSize: 13, fontFamily: 'inherit',
              }}
            >
              {label}
            </button>
          ))}
          <div style={{ flex: 1 }} />
          <button
            onClick={() => { document.cookie = 'access_token=; max-age=0'; setLoggedIn(false) }}
            style={{
              background: 'transparent', color: '#666', border: '1px solid #333',
              padding: '4px 12px', borderRadius: 4, cursor: 'pointer', fontSize: 12, fontFamily: 'inherit',
            }}
          >
            Logout
          </button>
        </nav>
        <main style={{ padding: 24 }}>{screens[screen]}</main>
      </div>
    </WSProvider>
  )
}

const BASE = ''

async function request(path: string, options: RequestInit = {}) {
  const res = await fetch(`${BASE}${path}`, {
    credentials: 'include',
    headers: { 'Content-Type': 'application/json', ...options.headers as any },
    ...options,
  })
  if (res.status === 401) {
    window.location.href = '/'
    throw new Error('Unauthorized')
  }
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }))
    throw new Error(err.detail || res.statusText)
  }
  return res.json()
}

export const api = {
  // Auth
  login: (email: string, password: string) =>
    request('/auth/login', { method: 'POST', body: JSON.stringify({ email, password }) }),
  logout: () => request('/auth/logout', { method: 'POST' }),

  // Health
  health: () => request('/health'),

  // Plan
  uploadPlan: (text_input: string, chart_image_base64?: string) =>
    request('/api/plan/upload', { method: 'POST', body: JSON.stringify({ text_input, chart_image_base64 }) }),
  getTodayPlan: () => request('/api/plan/today'),
  approvePlan: () => request('/api/plan/approve', { method: 'POST' }),
  rejectPlan: () => request('/api/plan/reject', { method: 'POST' }),
  getPreconditions: () => request('/api/plan/preconditions'),

  // Trades
  getPositionsToday: () => request('/api/positions/today'),
  getPosition: (id: number) => request(`/api/positions/${id}`),
  getDecisionsToday: () => request('/api/decisions/today'),
  getJournal: (params?: string) => request(`/api/journal${params ? `?${params}` : ''}`),
  getSessionToday: () => request('/api/session/today'),

  // Reviews
  getEODReview: (date: string) => request(`/api/reviews/eod/${date}`),
  getWeeklyReview: (date: string) => request(`/api/reviews/weekly/${date}`),

  // Debate
  getOpenDebates: () => request('/api/debate/open'),
  getDebateHistory: () => request('/api/debate/history'),
  respondToDebate: (id: number, response: string, notes?: string) =>
    request(`/api/debate/${id}/respond`, { method: 'POST', body: JSON.stringify({ response, trader_notes: notes }) }),

  // Market State
  getMarketStateCurrent: () => request('/api/market-state/current'),
  getMarketStateHistory: () => request('/api/market-state/history/today'),
  getPlaybookEligibility: () => request('/api/market-state/eligibility'),
  getSessionWindows: () => request('/api/market-state/session-windows'),

  // Quality & Health
  getQualityToday: () => request('/api/quality/today'),
  getQualityRolling: () => request('/api/quality/rolling'),
  getQualityGovernor: () => request('/api/quality/governor'),
  getHealthCurrent: () => request('/api/health/current'),
  getHealthAnomalies: () => request('/api/health/anomalies'),

  // Risk
  getRiskBudgetToday: () => request('/api/risk/budget/today'),
  getRiskAllocationsToday: () => request('/api/risk/allocations/today'),
  getRiskSkipsToday: () => request('/api/risk/skips/today'),
  getRiskSummaryToday: () => request('/api/risk/summary/today'),

  // Playbooks
  getPlaybooks: () => request('/api/playbooks/'),
  getPlaybook: (code: string) => request(`/api/playbooks/${code}`),
  getPlaybookEligibilityToday: () => request('/api/playbooks/eligibility/today'),

  // Memory & Progress
  getRules: (status?: string) => request(`/api/rules${status ? `?status=${status}` : ''}`),
  getPatternSessions: () => request('/api/memory/sessions'),
  getRetrievedSessions: () => request('/api/memory/retrieved'),
  getProgress: () => request('/api/progress'),
}

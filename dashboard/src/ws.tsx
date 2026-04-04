import React, { createContext, useContext, useEffect, useRef, useState, ReactNode } from 'react'

interface WSContextType {
  lastEvent: any
  connected: boolean
}

const WSContext = createContext<WSContextType>({ lastEvent: null, connected: false })

export function WSProvider({ children }: { children: ReactNode }) {
  const [lastEvent, setLastEvent] = useState<any>(null)
  const [connected, setConnected] = useState(false)
  const wsRef = useRef<WebSocket | null>(null)

  useEffect(() => {
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
    const ws = new WebSocket(`${protocol}//${window.location.host}/ws`)
    wsRef.current = ws

    ws.onopen = () => setConnected(true)
    ws.onclose = () => {
      setConnected(false)
      setTimeout(() => {
        // Reconnect
        wsRef.current = new WebSocket(`${protocol}//${window.location.host}/ws`)
      }, 3000)
    }
    ws.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data)
        setLastEvent(data)
      } catch {}
    }

    // Ping every 30s
    const interval = setInterval(() => {
      if (ws.readyState === WebSocket.OPEN) ws.send('ping')
    }, 30000)

    return () => {
      clearInterval(interval)
      ws.close()
    }
  }, [])

  return <WSContext.Provider value={{ lastEvent, connected }}>{children}</WSContext.Provider>
}

export function useWS() {
  return useContext(WSContext)
}

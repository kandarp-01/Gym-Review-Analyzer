import { useCallback, useEffect, useState } from 'react'
import axios from 'axios'
import { api } from '../services/api.js'

export function useApi(request, params) {
  const [state, setState] = useState({ data: null, error: null })
  const [version, setVersion] = useState(0)
  const refresh = useCallback(() => setVersion((v) => v + 1), [])
  const key = JSON.stringify(params ?? null)

  useEffect(() => {
    const controller = new AbortController()
    request(JSON.parse(key), controller.signal)
      .then((data) => setState({ data, error: null }))
      .catch((error) => {
        if (axios.isCancel(error)) return
        const detail = error.response?.data?.detail
        setState({
          data: null,
          error: typeof detail === 'string' ? detail : 'Could not reach the backend. Is it running?',
        })
      })
    return () => controller.abort()
  }, [request, key, version])

  return { ...state, refresh }
}

export function useLatestRun() {
  const [state, setState] = useState({ data: null, error: null, revision: 0 })
  useEffect(() => {
    let active = true
    let timer
    let inFlight = false
    let wasRunning = false
    const load = async () => {
      if (inFlight) return
      inFlight = true
      try {
        const latest = await api.latestRun(null)
        if (!active) return
        const running = latest.execution?.state === 'running'
        setState((old) => ({ data: latest, error: null,
          revision: old.revision + (old.data?.execution?.state === 'running' && !running ? 1 : 0) }))
        wasRunning = running
        if (running) timer = setTimeout(load, 2000)
      } catch (error) {
        if (active) setState((old) => ({ ...old, error: 'Could not refresh latest analysis status.' }))
        if (active) setState((old) => ({ ...old, error: 'Could not refresh latest analysis status.' }))
        if (active && wasRunning) timer = setTimeout(load, 2000)
      } finally { inFlight = false }
    }
    load()
    return () => { active = false; clearTimeout(timer) }
  }, [])
  return state
}

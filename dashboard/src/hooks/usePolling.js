import { useState, useEffect, useRef } from 'react'

export function usePolling(url, intervalMs = 5000) {
  const [data, setData]       = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError]     = useState(null)
  const urlRef                = useRef(url)
  urlRef.current              = url

  useEffect(() => {
    let active = true

    const fetchData = async () => {
      try {
        const res = await fetch(urlRef.current)
        if (!res.ok) throw new Error(`HTTP ${res.status}`)
        const json = await res.json()
        if (active) { setData(json); setError(null); setLoading(false) }
      } catch (e) {
        if (active) setError(e.message)
      }
    }

    fetchData()
    const id = setInterval(fetchData, intervalMs)
    return () => { active = false; clearInterval(id) }
  }, [intervalMs])

  return { data, loading, error }
}

import { useEffect, useState } from 'react'
import { api } from '../api/client'
import type { JobManifest } from '../types'

const terminal = new Set(['READY', 'FAILED', 'INTERRUPTED'])

export function useJobPolling(jobId: string | null) {
  const [job, setJob] = useState<JobManifest | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    if (!jobId) return
    let active = true
    let timer: number | undefined

    const poll = async () => {
      try {
        const next = await api.job(jobId)
        if (!active) return
        setJob(next)
        setError('')
        if (!terminal.has(next.status)) timer = window.setTimeout(poll, 2000)
      } catch (reason) {
        if (!active) return
        setError(reason instanceof Error ? reason.message : 'Could not load the job.')
        timer = window.setTimeout(poll, 3000)
      }
    }

    void poll()
    return () => {
      active = false
      if (timer) window.clearTimeout(timer)
    }
  }, [jobId])

  return { job, error, setJob }
}


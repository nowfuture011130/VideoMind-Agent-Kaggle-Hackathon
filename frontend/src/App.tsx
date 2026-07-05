import { BrainCircuit } from 'lucide-react'
import { useEffect, useState } from 'react'
import { ThemeToggle } from './components/ThemeToggle'
import { useTheme } from './hooks/useTheme'
import { HomePage } from './pages/HomePage'
import { JobPage } from './pages/JobPage'

function jobFromLocation() {
  const match = window.location.pathname.match(/^\/jobs\/([a-f0-9-]+)$/)
  return match?.[1] ?? null
}

export default function App() {
  const [jobId, setJobId] = useState<string | null>(jobFromLocation)
  const { theme, toggleTheme } = useTheme()

  useEffect(() => {
    const onPopState = () => setJobId(jobFromLocation())
    window.addEventListener('popstate', onPopState)
    return () => window.removeEventListener('popstate', onPopState)
  }, [])

  const navigate = (next: string | null) => {
    window.history.pushState({}, '', next ? `/jobs/${next}` : '/')
    setJobId(next)
  }

  return (
    <div className="min-h-screen">
      <header className="theme-header">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-5">
          <button onClick={() => navigate(null)} className="text-theme-primary flex items-center gap-2">
            <span className="accent-icon"><BrainCircuit size={20} /></span>
            <strong>VideoMind Agent</strong>
          </button>
          <div className="flex items-center gap-2">
            <span className="theme-badge hidden text-xs sm:inline-flex">Authorized local videos only</span>
            <ThemeToggle theme={theme} onToggle={toggleTheme} />
          </div>
        </div>
      </header>
      {jobId ? (
        <JobPage jobId={jobId} onBack={() => navigate(null)} />
      ) : (
        <HomePage onCreated={navigate} onOpen={navigate} />
      )}
      <footer className="theme-footer px-5 py-8 text-center text-xs">
        Local-first transcript intelligence · No third-party video downloading · Delete jobs when finished
      </footer>
    </div>
  )
}

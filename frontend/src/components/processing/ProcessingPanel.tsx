import { Bot, CheckCircle2, CircleDashed, CircleX, LoaderCircle } from 'lucide-react'
import type { JobManifest } from '../../types'

const stages = [
  ['VALIDATING', 'Safety Agent'],
  ['EXTRACTING_AUDIO', 'Processing Agent'],
  ['TRANSCRIBING', 'Whisper transcription'],
  ['NORMALIZING', 'Transcript Agent'],
  ['GENERATING_SUBTITLES', 'Subtitle Agent'],
  ['INDEXING', 'Retrieval index'],
  ['SUMMARIZING', 'Summary Agent'],
] as const

type StageStatus = (typeof stages)[number][0]
type StageState = 'completed' | 'active' | 'pending' | 'failed'

function getStageState(
  stageStatus: StageStatus,
  stageIndex: number,
  currentIndex: number,
  activeStatus: string,
  jobStatus: JobManifest['status'],
): StageState {
  if (jobStatus === 'READY' || stageIndex < currentIndex) return 'completed'
  if (jobStatus === 'FAILED' && stageStatus === activeStatus) return 'failed'
  if (stageStatus === activeStatus) return 'active'
  return 'pending'
}

function StageIcon({ state }: { state: StageState }) {
  if (state === 'completed') {
    return <CheckCircle2 size={18} className="success-icon" aria-hidden="true" />
  }
  if (state === 'active') {
    return <LoaderCircle size={18} className="stage-spinner" aria-hidden="true" />
  }
  if (state === 'failed') {
    return <CircleX size={18} className="failed-icon" aria-hidden="true" />
  }
  return <CircleDashed size={18} aria-hidden="true" />
}

export function ProcessingPanel({ job }: { job: JobManifest }) {
  const activeStatus = job.status === 'FAILED' ? job.error?.failed_stage ?? '' : job.status
  const current = stages.findIndex(([status]) => status === activeStatus)
  return (
    <section className="glass-card mx-auto max-w-3xl p-7">
      <div className="flex items-center gap-3">
        <span className="violet-panel text-theme-violet rounded-xl border p-3"><Bot /></span>
        <div>
          <p className="text-theme-muted text-sm">Processing {job.display_filename}</p>
          <h2 className="text-theme-primary text-xl font-semibold">{job.stage}</h2>
        </div>
      </div>
      <div className="progress-track mt-7 h-2 overflow-hidden rounded-full">
        <div
          className="progress-fill h-full rounded-full transition-all"
          style={{ width: `${job.progress}%` }}
        />
      </div>
      <p className="text-theme-muted mt-2 text-right text-sm">{job.progress}%</p>
      <div className="mt-7 grid gap-3 sm:grid-cols-2">
        {stages.map(([status, label], index) => {
          const state = getStageState(status, index, current, activeStatus, job.status)
          return (
            <div
              key={status}
              className={`flex items-center gap-3 rounded-xl p-3 text-sm ${
                state === 'active'
                  ? 'active-stage'
                  : state === 'failed'
                    ? 'failed-stage'
                    : 'inactive-stage'
              }`}
              aria-current={state === 'active' ? 'step' : undefined}
            >
              <StageIcon state={state} />
              {label}
            </div>
          )
        })}
      </div>
    </section>
  )
}

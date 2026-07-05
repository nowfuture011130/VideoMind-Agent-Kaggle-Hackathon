import { FileVideo, LockKeyhole, UploadCloud } from 'lucide-react'
import { useRef, useState } from 'react'
import type { Capabilities } from '../../types'

interface Props {
  capabilities: Capabilities | null
  uploading: boolean
  onUpload: (file: File, authorized: boolean) => Promise<void>
}

export function UploadCard({ capabilities, uploading, onUpload }: Props) {
  const [file, setFile] = useState<File | null>(null)
  const [authorized, setAuthorized] = useState(false)
  const input = useRef<HTMLInputElement>(null)

  const submit = async () => {
    if (file && authorized) await onUpload(file, authorized)
  }

  return (
    <section className="glass-card mx-auto max-w-3xl p-6 sm:p-9">
      <button
        type="button"
        onClick={() => input.current?.click()}
        onDragOver={(event) => event.preventDefault()}
        onDrop={(event) => {
          event.preventDefault()
          setFile(event.dataTransfer.files[0] ?? null)
        }}
        className="upload-zone group flex min-h-64 w-full flex-col items-center justify-center rounded-3xl border border-dashed px-6 text-center transition"
      >
        <span className="accent-icon mb-5 rounded-2xl p-4">
          {file ? <FileVideo size={34} /> : <UploadCloud size={34} />}
        </span>
        <strong className="text-theme-primary text-xl">
          {file ? file.name : 'Drop an authorized local video here'}
        </strong>
        <span className="text-theme-muted mt-2 text-sm">
          MP4, MOV, M4V, MKV, or WebM · up to {capabilities?.max_upload_mb ?? 500} MB
        </span>
      </button>
      <input
        ref={input}
        type="file"
        accept=".mp4,.mov,.m4v,.mkv,.webm,video/*"
        className="hidden"
        onChange={(event) => setFile(event.target.files?.[0] ?? null)}
      />

      <label className="surface-subtle text-theme-secondary mt-6 flex cursor-pointer items-start gap-3 rounded-2xl p-4 text-sm">
        <input
          type="checkbox"
          checked={authorized}
          onChange={(event) => setAuthorized(event.target.checked)}
          className="mt-1 accent-cyan-600 dark:accent-cyan-300"
        />
        <span>
          I own this video or have permission to analyze it. I understand VideoMind does not
          download third-party videos or bypass platform restrictions.
        </span>
      </label>

      {!capabilities?.ffmpeg_available && (
        <div className="alert-warning mt-4 flex gap-3 rounded-2xl p-4 text-sm">
          <LockKeyhole className="shrink-0" size={20} />
          ffmpeg is not available on the backend. Install it before processing videos.
        </div>
      )}

      <button
        type="button"
        disabled={!file || !authorized || uploading || !capabilities?.ffmpeg_available}
        onClick={() => void submit()}
        className="primary-button mt-6 w-full rounded-2xl px-5 py-3.5 font-semibold transition disabled:cursor-not-allowed disabled:opacity-40"
      >
        {uploading ? 'Uploading securely…' : 'Start multi-agent analysis'}
      </button>
    </section>
  )
}

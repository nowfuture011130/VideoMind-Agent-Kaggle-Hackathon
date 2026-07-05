import { FileSearch, Sparkles } from 'lucide-react'
import ReactMarkdown from 'react-markdown'
import type { Capabilities, SummaryResult } from '../../types'
import { formatTime } from '../../utils/time'
import { AiStatusBanner } from '../AiStatusBanner'

export function SummaryPanel({
  summary,
  onSeek,
  capabilities,
}: {
  summary: SummaryResult
  onSeek: (seconds: number) => void
  capabilities: Capabilities | null
}) {
  const currentGeminiAvailable = capabilities?.ai_available === true
  const fallbackMessage = currentGeminiAvailable
    ? 'This saved summary was generated earlier in fallback mode. Gemini is currently configured, but existing job results are not regenerated automatically.'
    : summary.reason_message ??
      capabilities?.ai_reason_message ??
      'AI generation was unavailable when this summary was created.'
  const fallbackDetail = currentGeminiAvailable
    ? 'Reprocess the video to generate a new Gemini summary. The current transcript and subtitle files remain valid.'
    : 'The transcript and subtitle files are unaffected, but this extractive summary may be less polished and less interpretive than a Gemini-generated result.'

  return (
    <div className="space-y-7">
      {summary.generation_mode !== 'gemini' && (
        <AiStatusBanner
          title={
            currentGeminiAvailable
              ? 'This summary was generated in fallback mode'
              : 'Extractive fallback summary'
          }
          message={fallbackMessage}
          detail={fallbackDetail}
        />
      )}
      <div className="violet-panel rounded-2xl border p-5">
        <div className="text-theme-violet mb-2 flex items-center gap-2 text-xs font-semibold uppercase tracking-wider">
          {summary.generation_mode === 'gemini' ? (
            <>
              <Sparkles size={15} /> AI-generated summary
            </>
          ) : (
            <>
              <FileSearch size={15} /> Transcript-derived overview
            </>
          )}
        </div>
        <p className="text-theme-primary text-lg leading-8">{summary.one_sentence_summary}</p>
      </div>
      <div className="markdown text-theme-secondary">
        <ReactMarkdown>{summary.detailed_summary_markdown}</ReactMarkdown>
      </div>
      <div>
        <h3 className="section-title">Chapter outline</h3>
        <div className="mt-3 grid gap-3">
          {summary.chapters.map((chapter, index) => (
            <button
              key={`${chapter.start}-${index}`}
              onClick={() => onSeek(chapter.start)}
              className="surface-subtle surface-hover rounded-2xl p-4 text-left"
            >
              <span className="text-theme-accent font-mono text-xs">{formatTime(chapter.start)}</span>
              <strong className="text-theme-primary ml-3">{chapter.title}</strong>
              <p className="text-theme-muted mt-2 text-sm leading-6">{chapter.summary}</p>
            </button>
          ))}
        </div>
      </div>
      <div>
        <h3 className="section-title">Key takeaways</h3>
        <ul className="text-theme-secondary mt-3 grid gap-2 text-sm">
          {summary.key_takeaways.map((item) => (
            <li key={item} className="surface-subtle rounded-xl px-4 py-3">• {item}</li>
          ))}
        </ul>
      </div>
    </div>
  )
}

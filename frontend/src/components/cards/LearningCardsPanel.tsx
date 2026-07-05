import {
  ArrowLeft,
  ArrowRight,
  BookOpenCheck,
  Clock3,
  RefreshCw,
  RotateCw,
  Sparkles,
} from 'lucide-react'
import { useEffect, useState } from 'react'
import type { Capabilities, LearningCardsResult, VideoType } from '../../types'
import { AiStatusBanner } from '../AiStatusBanner'

const videoTypeLabels: Record<VideoType, string> = {
  course_or_tutorial: 'Course or tutorial',
  meeting: 'Meeting',
  interview_or_podcast: 'Interview or podcast',
  product_demo_or_how_to: 'Product demo or how-to',
  news_or_documentary: 'News or documentary',
  vlog_or_narrative: 'Vlog or narrative',
  general: 'General video',
  not_suitable: 'Not suitable',
}

const styleDescriptions: Record<VideoType, string> = {
  course_or_tutorial: 'Concept, step, and recall cards',
  meeting: 'Decision, action-item, and follow-up cards',
  interview_or_podcast: 'Insight, quote, and viewpoint cards',
  product_demo_or_how_to: 'Feature, workflow, and FAQ cards',
  news_or_documentary: 'Fact, timeline, and cause-effect cards',
  vlog_or_narrative: 'Moment, event, and people/place cards',
  general: 'Key-point, moment, and FAQ cards',
  not_suitable: 'No reliable card style detected',
}

export function LearningCardsPanel({
  result,
  loading,
  error,
  onSeek,
  onRetry,
  onRegenerate,
  capabilities,
}: {
  result: LearningCardsResult | null
  loading: boolean
  error: string | null
  onSeek: (seconds: number) => void
  onRetry: () => void
  onRegenerate: () => void
  capabilities: Capabilities | null
}) {
  const [currentIndex, setCurrentIndex] = useState(0)
  const [isFlipped, setIsFlipped] = useState(false)
  const cardCount = result?.cards.length ?? 0

  useEffect(() => {
    setCurrentIndex(0)
    setIsFlipped(false)
  }, [result])

  useEffect(() => {
    const handleKeyDown = (event: KeyboardEvent) => {
      if (!result?.suitable || !result.cards.length) return
      if (event.target instanceof HTMLInputElement || event.target instanceof HTMLTextAreaElement) {
        return
      }
      if (event.key === 'ArrowLeft' && currentIndex > 0) {
        setCurrentIndex((index) => index - 1)
        setIsFlipped(false)
      }
      if (event.key === 'ArrowRight' && currentIndex < result.cards.length - 1) {
        setCurrentIndex((index) => index + 1)
        setIsFlipped(false)
      }
    }
    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [currentIndex, result])

  if (loading) {
    return (
      <div className="cards-loading flex min-h-[420px] flex-col items-center justify-center text-center">
        <RefreshCw className="stage-spinner" size={28} />
        <h2 className="text-theme-primary mt-4 font-semibold">Creating learning cards</h2>
        <p className="text-theme-muted mt-2 max-w-md text-sm leading-6">
          VideoMind is classifying the video and selecting transcript-grounded card styles.
        </p>
      </div>
    )
  }

  if (error) {
    return (
      <div className="cards-empty rounded-2xl border border-dashed p-8 text-center">
        <h2 className="text-theme-primary font-semibold">Learning cards could not be loaded</h2>
        <p className="text-theme-muted mt-2 text-sm">{error}</p>
        <button onClick={onRetry} className="secondary-button mt-5 rounded-xl px-4 py-2 text-sm">
          Try again
        </button>
      </div>
    )
  }

  if (!result) return null

  if (!result.suitable) {
    return (
      <div className="cards-empty rounded-2xl border border-dashed p-8 text-center">
        <BookOpenCheck className="text-theme-muted mx-auto" size={30} />
        <h2 className="text-theme-primary mt-4 text-lg font-semibold">
          Learning cards are not recommended for this video
        </h2>
        <p className="text-theme-muted mx-auto mt-2 max-w-lg text-sm leading-6">
          {result.reason_message ??
            'This video does not contain enough clear educational, factual, instructional, or memorable content to generate useful learning cards.'}
        </p>
        <p className="text-theme-accent mt-4 text-sm">Try Summary or Grounded chat instead.</p>
      </div>
    )
  }

  if (!cardCount) {
    return (
      <div className="cards-empty rounded-2xl border border-dashed p-8 text-center">
        <BookOpenCheck className="text-theme-muted mx-auto" size={30} />
        <h2 className="text-theme-primary mt-4 text-lg font-semibold">
          No learning cards are available
        </h2>
        <p className="text-theme-muted mt-2 text-sm">
          Try regenerating the cards, or use Summary and Grounded chat instead.
        </p>
      </div>
    )
  }

  const currentCard = result.cards[currentIndex]
  const moveTo = (nextIndex: number) => {
    setCurrentIndex(nextIndex)
    setIsFlipped(false)
  }

  return (
    <div>
      {result.generation_mode === 'fallback' && (
        <div>
          <AiStatusBanner
            title={fallbackTitle(result.reason_code)}
            message={fallbackMessage(result, capabilities)}
            detail={fallbackDetail(result.reason_code)}
          />
          {result.can_regenerate && capabilities?.ai_available && (
            <button
              onClick={onRegenerate}
              className="secondary-button mt-3 inline-flex items-center gap-2 rounded-xl px-4 py-2 text-sm"
            >
              <RefreshCw size={15} /> Regenerate with Gemini
            </button>
          )}
        </div>
      )}

      <div className={result.generation_mode === 'fallback' ? 'mt-5' : ''}>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <p className="section-title">Detected video type</p>
            <h2 className="text-theme-primary mt-1 text-xl font-semibold">
              {videoTypeLabels[result.video_type]}
            </h2>
            <p className="text-theme-muted mt-1 text-sm">
              {styleDescriptions[result.video_type]}
            </p>
          </div>
          <span className="pill text-xs">
            <Sparkles size={14} />
            {result.generation_mode === 'gemini' ? 'Gemini generated' : 'Fallback generated'}
          </span>
        </div>

        <div className="mx-auto mt-7 max-w-3xl">
          <div className="flashcard-scene">
            <div
              key={currentCard.id}
              role="button"
              tabIndex={0}
              aria-label={
                isFlipped
                  ? 'Flashcard answer. Press Enter or Space to show the question.'
                  : 'Flashcard question. Press Enter or Space to reveal the answer.'
              }
              aria-pressed={isFlipped}
              onClick={() => setIsFlipped((flipped) => !flipped)}
              onKeyDown={(event) => {
                if (event.target !== event.currentTarget) return
                if (event.key === 'Enter' || event.key === ' ') {
                  event.preventDefault()
                  setIsFlipped((flipped) => !flipped)
                }
              }}
              className={`flashcard-shell ${isFlipped ? 'is-flipped' : ''}`}
            >
              <section className="flashcard-face flashcard-front">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="flex flex-wrap items-center gap-2 text-xs">
                    <span className="card-type-badge">
                      {currentCard.card_type.replaceAll('_', ' ')}
                    </span>
                    <span className={`confidence-badge confidence-${currentCard.confidence}`}>
                      {currentCard.confidence} confidence
                    </span>
                  </div>
                  <span className="text-theme-muted inline-flex items-center gap-1.5 font-mono text-xs">
                    <Clock3 size={14} /> {currentCard.timestamp_label}
                  </span>
                </div>
                <div className="flex flex-1 items-center justify-center py-10 text-center">
                  <p className="text-theme-primary max-w-xl text-xl font-semibold leading-8 sm:text-2xl">
                    {currentCard.front}
                  </p>
                </div>
                <p className="text-theme-muted text-center text-xs">
                  Click the card or press Enter / Space to reveal the answer
                </p>
              </section>

              <section className="flashcard-face flashcard-back">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <span className="card-type-badge">
                    {currentCard.card_type.replaceAll('_', ' ')} answer
                  </span>
                  <button
                    onClick={(event) => {
                      event.stopPropagation()
                      onSeek(currentCard.timestamp_start)
                    }}
                    className="text-theme-accent inline-flex items-center gap-1.5 font-mono text-xs font-semibold"
                    aria-label={`Seek video to ${currentCard.timestamp_label}`}
                  >
                    <Clock3 size={14} /> {currentCard.timestamp_label} · Seek video
                  </button>
                </div>
                <div className="flex flex-1 flex-col justify-center py-7">
                  <p className="text-theme-primary text-lg font-semibold leading-7">
                    {currentCard.back}
                  </p>
                  <div className="card-evidence mt-5 border-t pt-4">
                    <p className="section-title">Transcript evidence</p>
                    <p className="text-theme-secondary mt-2 text-sm leading-6">
                      {currentCard.evidence_excerpt}
                    </p>
                    {currentCard.reason && (
                      <p className="text-theme-muted mt-3 text-xs italic">
                        {currentCard.reason}
                      </p>
                    )}
                  </div>
                </div>
                <p className="text-theme-muted text-center text-xs">
                  Click the card or press Enter / Space to show the question
                </p>
              </section>
            </div>
          </div>

          <div className="mt-5 flex items-center justify-center gap-3">
            <button
              onClick={() => moveTo(currentIndex - 1)}
              disabled={currentIndex === 0}
              className="flashcard-nav-button"
              aria-label="Previous learning card"
            >
              <ArrowLeft size={19} />
            </button>
            <span className="text-theme-secondary min-w-24 text-center text-sm font-medium">
              Card {currentIndex + 1} of {cardCount}
            </span>
            <button
              onClick={() => moveTo(currentIndex + 1)}
              disabled={currentIndex === cardCount - 1}
              className="flashcard-nav-button"
              aria-label="Next learning card"
            >
              <ArrowRight size={19} />
            </button>
          </div>

          <div className="mt-3 text-center">
            <button
              onClick={() => setIsFlipped((flipped) => !flipped)}
              className="secondary-button inline-flex items-center gap-2 rounded-xl px-4 py-2 text-sm"
              aria-label={isFlipped ? 'Show flashcard question' : 'Reveal flashcard answer'}
            >
              <RotateCw size={15} />
              {isFlipped ? 'Show question' : 'Reveal answer'}
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}

function fallbackTitle(reasonCode: string | null) {
  if (reasonCode === 'stale_fallback_cache') return 'AI-powered cards are now available'
  if (reasonCode === 'schema_validation_failed') return 'Learning Cards response issue'
  if (reasonCode === 'provider_unavailable') return 'Learning Cards temporarily unavailable'
  if (reasonCode === 'invalid_model') return 'Learning Cards model configuration issue'
  return 'Transcript fallback cards'
}

function fallbackMessage(
  result: LearningCardsResult,
  capabilities: Capabilities | null,
) {
  if (result.reason_message) return result.reason_message
  if (!capabilities?.ai_available) {
    return 'Gemini API key is not configured. These cards were generated from transcript fallback mode.'
  }
  return 'These cards were generated from transcript fallback mode.'
}

function fallbackDetail(reasonCode: string | null) {
  if (reasonCode === 'stale_fallback_cache') {
    return 'The existing cards are preserved until you choose to regenerate them.'
  }
  if (reasonCode === 'schema_validation_failed') {
    return 'Gemini is available, but the latest Cards response did not match the required structured format. No internal provider details are exposed.'
  }
  if (reasonCode === 'provider_unavailable') {
    return 'Gemini is configured and may still work for chat. This Cards request failed independently and can be retried.'
  }
  if (reasonCode === 'invalid_model') {
    return 'Check the configured Gemini model, then regenerate the cards.'
  }
  return 'The cards remain tied to timestamped transcript evidence, but their wording may be less tailored than Gemini-generated cards.'
}

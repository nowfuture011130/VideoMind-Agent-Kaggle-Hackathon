import { Download, Languages, LocateFixed, Pause, Search } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { api, artifactUrl } from '../../api/client'
import type { VideoSubtitleSelection } from '../../pages/JobPage'
import type {
  TranscriptDocument,
  TranslationCatalog,
  TranslationLanguage,
} from '../../types'
import { formatTime } from '../../utils/time'

interface Props {
  jobId: string
  transcript: TranscriptDocument
  onSeek: (seconds: number) => void
  currentTime: number
  onSubtitleSelectionChange: (selection: VideoSubtitleSelection) => void
}

type FollowMode = 'enabled' | 'paused' | 'disabled'

const USER_SCROLL_COOLDOWN_MS = 4000

export function TranscriptPanel({
  jobId,
  transcript,
  onSeek,
  currentTime,
  onSubtitleSelectionChange,
}: Props) {
  const [query, setQuery] = useState('')
  const [catalog, setCatalog] = useState<TranslationCatalog | null>(null)
  const [selectedLanguage, setSelectedLanguage] = useState('original')
  const [displayedTranscript, setDisplayedTranscript] = useState(transcript)
  const [translationLoading, setTranslationLoading] = useState(false)
  const [translationError, setTranslationError] = useState<string | null>(null)
  const [activeSegmentId, setActiveSegmentId] = useState<string | null>(null)
  const [followMode, setFollowMode] = useState<FollowMode>('enabled')
  const containerRef = useRef<HTMLDivElement>(null)
  const rowRefs = useRef(new Map<string, HTMLButtonElement>())
  const isUserScrolling = useRef(false)
  const lastUserScrollAt = useRef(0)
  const scrollCooldown = useRef<number | null>(null)
  const programmaticScrollUntil = useRef(0)

  useEffect(() => {
    setDisplayedTranscript(transcript)
    setSelectedLanguage('original')
    setTranslationError(null)
    void api
      .translations(jobId)
      .then((nextCatalog) => {
        setCatalog(nextCatalog)
        setSelectedLanguage(nextCatalog.initial_language)
        const initial = nextCatalog.languages.find(
          (language) => language.code === nextCatalog.initial_language,
        )
        if (initial) {
          onSubtitleSelectionChange(toVideoSubtitleSelection(initial, true))
        }
      })
      .catch((reason) =>
        setTranslationError(
          reason instanceof Error
            ? reason.message
            : 'Translation options could not be loaded.',
        ),
      )
  }, [jobId, transcript, onSubtitleSelectionChange])

  const segments = useMemo(
    () =>
      displayedTranscript.segments.filter((segment) =>
        segment.text.toLowerCase().includes(query.toLowerCase()),
      ),
    [query, displayedTranscript.segments],
  )
  const displayedSegmentIds = useMemo(
    () => new Set(segments.map((segment) => segment.id)),
    [segments],
  )

  useEffect(() => {
    const matchingSegment = findActiveSegment(displayedTranscript, currentTime)
    const nextId = matchingSegment?.id ?? null
    setActiveSegmentId((current) => (current === nextId ? current : nextId))
  }, [currentTime, displayedTranscript])

  useEffect(() => {
    if (
      !activeSegmentId ||
      followMode !== 'enabled' ||
      !displayedSegmentIds.has(activeSegmentId) ||
      query
    ) {
      return
    }
    const now = Date.now()
    if (
      isUserScrolling.current ||
      now - lastUserScrollAt.current < USER_SCROLL_COOLDOWN_MS
    ) {
      return
    }
    const container = containerRef.current
    const row = rowRefs.current.get(activeSegmentId)
    if (!container || !row) return
    const position = rowPosition(container, row)
    if (position.inComfortZone) return
    scrollRowToCenter(container, row, programmaticScrollUntil)
  }, [activeSegmentId, displayedSegmentIds, followMode, query])

  useEffect(
    () => () => {
      if (scrollCooldown.current !== null) {
        window.clearTimeout(scrollCooldown.current)
      }
    },
    [],
  )

  const activeLanguage = catalog?.languages.find(
    (language) => language.code === selectedLanguage,
  )

  const changeLanguage = async (languageCode: string) => {
    if (!catalog || translationLoading) return
    const previousLanguage = selectedLanguage
    const option = catalog.languages.find((language) => language.code === languageCode)
    if (!option) return
    setTranslationError(null)
    setSelectedLanguage(languageCode)
    setQuery('')
    if (!option.requires_translation) {
      setDisplayedTranscript(transcript)
      onSubtitleSelectionChange(toVideoSubtitleSelection(option, true))
      return
    }
    onSubtitleSelectionChange(toVideoSubtitleSelection(option, false))
    setTranslationLoading(true)
    try {
      const result = await api.translation(jobId, option.code, option.cached)
      setDisplayedTranscript(result.transcript)
      onSubtitleSelectionChange(toVideoSubtitleSelection(option, true))
      setCatalog((current) =>
        current
          ? {
              ...current,
              languages: current.languages.map((language) =>
                language.code === option.code ? { ...language, cached: true } : language,
              ),
            }
          : current,
      )
    } catch (reason) {
      setSelectedLanguage(previousLanguage)
      const previousOption = catalog?.languages.find(
        (language) => language.code === previousLanguage,
      )
      if (previousOption) {
        onSubtitleSelectionChange(
          toVideoSubtitleSelection(previousOption, previousOption.cached),
        )
      }
      setTranslationError(
        reason instanceof Error ? reason.message : 'Transcript translation failed.',
      )
    } finally {
      setTranslationLoading(false)
    }
  }

  const subtitleUrl = (format: string) =>
    activeLanguage?.requires_translation
      ? artifactUrl.translatedSubtitle(jobId, selectedLanguage, format)
      : artifactUrl.subtitle(jobId, format)

  const noteUserScrollIntent = () => {
    if (Date.now() < programmaticScrollUntil.current) return
    isUserScrolling.current = true
    lastUserScrollAt.current = Date.now()
    if (scrollCooldown.current !== null) {
      window.clearTimeout(scrollCooldown.current)
    }
    scrollCooldown.current = window.setTimeout(() => {
      isUserScrolling.current = false
    }, USER_SCROLL_COOLDOWN_MS)
  }

  const handleTranscriptScroll = () => {
    if (Date.now() < programmaticScrollUntil.current || !isUserScrolling.current) return
    if (!activeSegmentId || !displayedSegmentIds.has(activeSegmentId)) return
    const container = containerRef.current
    const row = rowRefs.current.get(activeSegmentId)
    if (!container || !row) return
    if (!rowPosition(container, row).isVisible && followMode === 'enabled') {
      setFollowMode('paused')
    }
  }

  const centerActiveSegment = () => {
    if (!activeSegmentId || !displayedSegmentIds.has(activeSegmentId)) return
    const container = containerRef.current
    const row = rowRefs.current.get(activeSegmentId)
    if (container && row) {
      scrollRowToCenter(container, row, programmaticScrollUntil)
    }
  }

  const toggleFollow = () => {
    if (followMode === 'enabled') {
      setFollowMode('disabled')
      return
    }
    isUserScrolling.current = false
    lastUserScrollAt.current = 0
    setFollowMode('enabled')
    window.requestAnimationFrame(centerActiveSegment)
  }

  const seekFromTranscript = (segmentId: string, start: number) => {
    isUserScrolling.current = false
    lastUserScrollAt.current = 0
    setFollowMode('enabled')
    setActiveSegmentId(segmentId)
    onSeek(start)
    window.requestAnimationFrame(() => {
      const container = containerRef.current
      const row = rowRefs.current.get(segmentId)
      if (container && row) {
        scrollRowToCenter(container, row, programmaticScrollUntil)
      }
    })
  }

  return (
    <div>
      <div className="translation-toolbar mb-4 rounded-2xl p-4">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <label className="text-theme-secondary flex items-center gap-2 text-sm font-medium">
            <Languages size={17} className="text-theme-accent" />
            Transcript language
            <select
              value={selectedLanguage}
              onChange={(event) => void changeLanguage(event.target.value)}
              disabled={!catalog || translationLoading}
              aria-label="Transcript display language"
              className="input-theme ml-1 rounded-lg px-3 py-2 text-sm"
            >
              {(catalog?.languages ?? defaultLanguages()).map((language) => (
                <option
                  key={language.code}
                  value={language.code}
                  disabled={!language.available}
                >
                  {language.label}
                  {language.native_label !== language.label
                    ? ` · ${language.native_label}`
                    : ''}
                </option>
              ))}
            </select>
          </label>
          <span className="text-theme-muted text-xs">
            {translationLoading
              ? `Translating transcript to ${activeLanguage?.label ?? selectedLanguage}…`
              : activeLanguage?.cached && activeLanguage.requires_translation
                ? 'Cached translation'
                : activeLanguage?.is_same_as_original || activeLanguage?.is_original
                  ? 'Original transcript'
                  : ''}
          </span>
        </div>
        <p className="text-theme-muted mt-3 text-xs leading-5">
          Translation only changes this transcript view and subtitle downloads. Summary, chat,
          and cards continue using the original transcript for grounding.
        </p>
        {!catalog?.ai_available && catalog?.reason_message && (
          <p className="translation-warning mt-2 text-xs">
            {catalog.reason_message} Translation to another language is disabled.
          </p>
        )}
        {translationError && (
          <p role="alert" className="translation-error mt-2 text-xs">
            {translationError} The previous transcript remains displayed.
          </p>
        )}
      </div>

      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <label className="input-theme flex flex-1 items-center gap-2 rounded-xl px-3">
          <Search size={17} className="text-theme-muted" />
          <input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Search transcript"
            className="text-theme-primary h-11 w-full bg-transparent text-sm outline-none"
          />
        </label>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={toggleFollow}
            className={`follow-control ${
              followMode === 'enabled' ? 'follow-enabled' : 'follow-inactive'
            }`}
            aria-label={
              followMode === 'enabled'
                ? 'Disable transcript follow playback'
                : 'Resume transcript follow playback'
            }
            aria-pressed={followMode === 'enabled'}
          >
            {followMode === 'enabled' ? <LocateFixed size={14} /> : <Pause size={14} />}
            {followMode === 'enabled'
              ? 'Following playback'
              : followMode === 'paused'
                ? 'Resume follow'
                : 'Follow playback'}
          </button>
          {['srt', 'vtt', 'txt'].map((format) => (
            <a
              key={format}
              href={subtitleUrl(format)}
              aria-disabled={translationLoading}
              onClick={(event) => translationLoading && event.preventDefault()}
              className={`secondary-button inline-flex items-center gap-1 rounded-xl px-3 py-2 text-xs font-semibold uppercase ${
                translationLoading ? 'pointer-events-none opacity-45' : ''
              }`}
            >
              <Download size={14} /> {format}
            </a>
          ))}
        </div>
      </div>
      <div
        ref={containerRef}
        onWheel={noteUserScrollIntent}
        onTouchStart={noteUserScrollIntent}
        onPointerDown={noteUserScrollIntent}
        onKeyDown={(event) => {
          if (
            ['ArrowUp', 'ArrowDown', 'PageUp', 'PageDown', 'Home', 'End', ' '].includes(
              event.key,
            )
          ) {
            noteUserScrollIntent()
          }
        }}
        onScroll={handleTranscriptScroll}
        tabIndex={0}
        aria-label="Timestamped transcript"
        className="transcript-scroll mt-5 max-h-[560px] space-y-1 overflow-y-auto pr-2"
      >
        {!segments.length && (
          <div className="text-theme-muted rounded-xl py-10 text-center text-sm">
            No transcript lines match this search.
          </div>
        )}
        {segments.map((segment) => (
          <button
            key={segment.id}
            ref={(element) => {
              if (element) rowRefs.current.set(segment.id, element)
              else rowRefs.current.delete(segment.id)
            }}
            onClick={() => seekFromTranscript(segment.id, segment.start)}
            aria-current={segment.id === activeSegmentId ? 'true' : undefined}
            className={`transcript-row flex w-full gap-4 rounded-xl px-3 py-3 text-left ${
              segment.id === activeSegmentId ? 'transcript-row-active' : 'surface-hover'
            }`}
          >
            <span className="transcript-timestamp min-w-14 font-mono text-xs">
              {formatTime(segment.start)}
            </span>
            <span className="transcript-text text-sm leading-6">{segment.text}</span>
          </button>
        ))}
      </div>
    </div>
  )
}

function findActiveSegment(transcript: TranscriptDocument, currentTime: number) {
  let active = null
  for (const segment of transcript.segments) {
    if (segment.start <= currentTime && currentTime < segment.end) {
      if (!active || segment.start >= active.start) active = segment
    }
  }
  return active
}

function rowPosition(container: HTMLElement, row: HTMLElement) {
  const containerRect = container.getBoundingClientRect()
  const rowRect = row.getBoundingClientRect()
  const center = rowRect.top + rowRect.height / 2 - containerRect.top
  return {
    isVisible: rowRect.bottom > containerRect.top && rowRect.top < containerRect.bottom,
    inComfortZone:
      center >= containerRect.height * 0.35 && center <= containerRect.height * 0.65,
  }
}

function scrollRowToCenter(
  container: HTMLElement,
  row: HTMLElement,
  programmaticScrollUntil: React.MutableRefObject<number>,
) {
  const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  programmaticScrollUntil.current = Date.now() + (reduceMotion ? 100 : 900)
  const containerRect = container.getBoundingClientRect()
  const rowRect = row.getBoundingClientRect()
  const rowTopWithinScrollContent =
    container.scrollTop + (rowRect.top - containerRect.top)
  const target =
    rowTopWithinScrollContent - (container.clientHeight - rowRect.height) / 2
  const maximumScrollTop = Math.max(0, container.scrollHeight - container.clientHeight)
  container.scrollTo({
    top: Math.min(maximumScrollTop, Math.max(0, target)),
    behavior: reduceMotion ? 'auto' : 'smooth',
  })
}

function defaultLanguages(): TranslationLanguage[] {
  return [
    {
      code: 'original',
      label: 'Original',
      native_label: 'Original',
      is_original: true,
      is_same_as_original: false,
      available: true,
      requires_translation: false,
      cached: false,
    },
  ]
}

function toVideoSubtitleSelection(
  language: TranslationLanguage,
  ready: boolean,
): VideoSubtitleSelection {
  return {
    code: language.code,
    label: language.label,
    useOriginal: !language.requires_translation,
    ready: !language.requires_translation || ready,
  }
}

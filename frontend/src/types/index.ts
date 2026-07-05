export type JobStatus =
  | 'UPLOADED'
  | 'VALIDATING'
  | 'EXTRACTING_AUDIO'
  | 'TRANSCRIBING'
  | 'NORMALIZING'
  | 'GENERATING_SUBTITLES'
  | 'INDEXING'
  | 'SUMMARIZING'
  | 'READY'
  | 'FAILED'
  | 'INTERRUPTED'

export interface JobManifest {
  id: string
  display_filename: string
  media_type: string
  size_bytes: number
  duration_seconds: number | null
  language: string | null
  transcription_model: string | null
  status: JobStatus
  stage: string
  progress: number
  created_at: string
  completed_at: string | null
  results: {
    transcript: boolean
    subtitles: boolean
    summary: boolean
    index: boolean
  }
  error: { code: string; message: string; failed_stage: string } | null
}

export interface TranscriptSegment {
  id: string
  start: number
  end: number
  text: string
  confidence: number | null
}

export interface TranscriptDocument {
  language: string | null
  duration_seconds: number
  full_text: string
  segments: TranscriptSegment[]
}

export interface TranslationLanguage {
  code: string
  label: string
  native_label: string
  is_original: boolean
  is_same_as_original: boolean
  available: boolean
  requires_translation: boolean
  cached: boolean
}

export interface TranslationCatalog {
  source_language: string | null
  initial_language: string
  ai_available: boolean
  reason_code: string | null
  reason_message: string | null
  languages: TranslationLanguage[]
}

export interface TranslationResult {
  job_id: string
  source_language: string | null
  target_language: string
  is_original_passthrough: boolean
  generation_mode: 'original' | 'gemini' | 'cached' | 'error'
  translated_at: string | null
  transcript: TranscriptDocument
  subtitles_available: boolean
  reason_code: string | null
  reason_message: string | null
}

export interface Chapter {
  title: string
  start: number
  end: number | null
  summary: string
}

export interface SummaryResult {
  one_sentence_summary: string
  detailed_summary_markdown: string
  chapters: Chapter[]
  key_takeaways: string[]
  important_moments: Array<{
    start: number
    end: number | null
    title: string
    reason: string
  }>
  generation_mode: 'gemini' | 'fallback'
  ai_available: boolean
  reason_code: string | null
  reason_message: string | null
}

export interface ChatAnswer {
  answer: string
  citations: Array<{
    chunk_id: string
    start: number
    end: number
    excerpt: string
    timestamp_label: string | null
    reason: string | null
    relevance: 'strong' | 'moderate' | 'limited' | null
  }>
  grounded: boolean
  retrieval_mode: string
  response_mode: string
  ai_available: boolean
  reason_code: string | null
  reason_message: string | null
}

export type VideoType =
  | 'course_or_tutorial'
  | 'meeting'
  | 'interview_or_podcast'
  | 'product_demo_or_how_to'
  | 'news_or_documentary'
  | 'vlog_or_narrative'
  | 'general'
  | 'not_suitable'

export interface LearningCard {
  id: string
  front: string
  back: string
  card_type: string
  video_type: VideoType
  timestamp_start: number
  timestamp_end: number
  timestamp_label: string
  evidence_excerpt: string
  confidence: 'high' | 'medium' | 'low'
  reason: string | null
}

export interface LearningCardsResult {
  suitable: boolean
  video_type: VideoType
  generation_mode: 'gemini' | 'fallback' | 'error'
  reason_code: string | null
  reason_message: string | null
  ai_available: boolean
  generated_at: string
  can_regenerate: boolean
  cache_status: 'fresh' | 'stale_fallback'
  cards: LearningCard[]
}

export interface Capabilities {
  ffmpeg_available: boolean
  whisper_model: string
  gemini_available: boolean
  embeddings_available: boolean
  ai_available: boolean
  provider_status: 'configured' | 'not_configured'
  ai_reason_code: string | null
  ai_reason_message: string | null
  supported_formats: string[]
  max_upload_mb: number
}

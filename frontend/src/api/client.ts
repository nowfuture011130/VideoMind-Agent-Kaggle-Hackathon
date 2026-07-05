import type {
  Capabilities,
  ChatAnswer,
  JobManifest,
  LearningCardsResult,
  SummaryResult,
  TranslationCatalog,
  TranslationResult,
  TranscriptDocument,
} from '../types'

async function request<T>(url: string, options?: RequestInit): Promise<T> {
  const response = await fetch(url, options)
  if (!response.ok) {
    let message = `Request failed (${response.status})`
    try {
      const body = await response.json()
      message = body.detail ?? message
    } catch {
      // Preserve the status-based error.
    }
    throw new Error(message)
  }
  return response.status === 204 ? (undefined as T) : response.json()
}

export const api = {
  capabilities: () => request<Capabilities>('/api/capabilities'),
  jobs: () => request<JobManifest[]>('/api/jobs'),
  job: (jobId: string) => request<JobManifest>(`/api/jobs/${jobId}`),
  transcript: (jobId: string) =>
    request<TranscriptDocument>(`/api/jobs/${jobId}/transcript`),
  translations: (jobId: string) =>
    request<TranslationCatalog>(`/api/jobs/${jobId}/translations`),
  translation: (jobId: string, languageCode: string, cached: boolean) =>
    request<TranslationResult>(
      `/api/jobs/${jobId}/translations/${languageCode}${cached ? '/transcript' : ''}`,
      cached ? undefined : { method: 'POST' },
    ),
  summary: (jobId: string) =>
    request<SummaryResult>(`/api/jobs/${jobId}/summary`),
  cards: (jobId: string) =>
    request<LearningCardsResult>(`/api/jobs/${jobId}/cards`),
  regenerateCards: (jobId: string) =>
    request<LearningCardsResult>(`/api/jobs/${jobId}/cards/regenerate`, {
      method: 'POST',
    }),
  upload: (file: File, authorizedUse: boolean) => {
    const body = new FormData()
    body.append('file', file)
    body.append('authorized_use', String(authorizedUse))
    return request<{ job_id: string; status: string }>('/api/jobs', {
      method: 'POST',
      body,
    })
  },
  chat: (
    jobId: string,
    question: string,
    history: Array<{ role: string; content: string }>,
  ) =>
    request<ChatAnswer>(`/api/jobs/${jobId}/chat`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question, history }),
    }),
  deleteJob: (jobId: string) =>
    request<void>(`/api/jobs/${jobId}`, { method: 'DELETE' }),
}

export const artifactUrl = {
  media: (jobId: string) => `/api/jobs/${jobId}/media`,
  subtitle: (jobId: string, format: string) =>
    `/api/jobs/${jobId}/subtitles/${format}`,
  translatedSubtitle: (jobId: string, languageCode: string, format: string) =>
    `/api/jobs/${jobId}/translations/${languageCode}/subtitles/${format}`,
}

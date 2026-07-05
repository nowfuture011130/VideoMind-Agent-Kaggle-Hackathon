import { Bot, Send, UserRound } from 'lucide-react'
import { useState } from 'react'
import { api } from '../../api/client'
import type { Capabilities, ChatAnswer } from '../../types'
import { formatTime } from '../../utils/time'
import { AiStatusBanner } from '../AiStatusBanner'

export type ChatMessage = {
  role: 'user' | 'assistant'
  content: string
  result?: ChatAnswer
}

type ChatAiStatus = {
  ai_available: boolean
  reason_code: string | null
  reason_message: string | null
}

function cleanAnswerText(text: string) {
  return text
    .replace(
      /\s*\[(?:\d+(?:\.\d+)?|\d{1,2}:\d{2}(?::\d{2})?)\s*[–-]\s*(?:\d+(?:\.\d+)?|\d{1,2}:\d{2}(?::\d{2})?)\]/g,
      '',
    )
    .replace(/\s*\[(?:evidence|source)\s*\d+\]/gi, '')
    .replace(/ {2,}/g, ' ')
    .trim()
}

function evidenceHeading(citations: ChatAnswer['citations']) {
  return citations.some((citation) => citation.relevance === 'limited')
    ? 'Limited evidence found'
    : 'Evidence from transcript'
}

export function ChatPanel({
  jobId,
  onSeek,
  capabilities,
  messages,
  onMessagesChange,
  aiStatus,
  onAiStatusChange,
}: {
  jobId: string
  onSeek: (seconds: number) => void
  capabilities: Capabilities | null
  messages: ChatMessage[]
  onMessagesChange: (messages: ChatMessage[]) => void
  aiStatus: ChatAiStatus | null
  onAiStatusChange: (status: ChatAiStatus) => void
}) {
  const [question, setQuestion] = useState('')
  const [loading, setLoading] = useState(false)

  const send = async () => {
    const text = question.trim()
    if (!text || loading) return
    const userMessage: ChatMessage = { role: 'user', content: text }
    const messagesWithQuestion = [...messages, userMessage]
    onMessagesChange(messagesWithQuestion)
    setQuestion('')
    setLoading(true)
    try {
      const result = await api.chat(
        jobId,
        text,
        messages.slice(-4).map(({ role, content }) => ({ role, content })),
      )
      if (result.response_mode === 'gemini') {
        onAiStatusChange({
          ai_available: true,
          reason_code: null,
          reason_message: null,
        })
      } else if (!result.ai_available) {
        onAiStatusChange({
          ai_available: false,
          reason_code: result.reason_code,
          reason_message: result.reason_message,
        })
      }
      onMessagesChange([
        ...messagesWithQuestion,
        { role: 'assistant', content: cleanAnswerText(result.answer), result },
      ])
    } catch (reason) {
      onMessagesChange([
        ...messagesWithQuestion,
        {
          role: 'assistant',
          content: reason instanceof Error ? reason.message : 'The grounded answer failed.',
        },
      ])
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="flex min-h-[520px] flex-col">
      {aiStatus && !aiStatus.ai_available && (
        <AiStatusBanner
          title="Transcript-only chat mode"
          message={
            aiStatus.reason_message ??
            capabilities?.ai_reason_message ??
            'AI answer generation is unavailable. Chat can still retrieve and show relevant transcript passages.'
          }
          detail="This mode can surface timestamped evidence, but it cannot provide full Gemini reasoning until the AI provider is configured and available."
        />
      )}
      <div className={`${aiStatus && !aiStatus.ai_available ? 'mt-5' : ''} flex-1 space-y-4`}>
        {!messages.length && (
          <div className="chat-empty rounded-2xl border border-dashed p-8 text-center">
            Ask about facts, explanations, or moments in this video. Answers are grounded in
            retrieved transcript chunks and include timestamp evidence.
          </div>
        )}
        {messages.map((message, index) => (
          <div
            key={index}
            className={`flex gap-3 ${message.role === 'user' ? 'justify-end' : ''}`}
          >
            {message.role === 'assistant' && <Bot className="text-theme-violet mt-2" size={20} />}
            <div
              className={`max-w-[86%] rounded-2xl px-4 py-3 text-sm leading-6 ${
                message.role === 'user' ? 'chat-user' : 'chat-assistant'
              }`}
            >
              <p className="whitespace-pre-wrap">{message.content}</p>
              {!!message.result?.citations.length && (
                <div className="evidence-section mt-4">
                  <p className="evidence-label">
                    {evidenceHeading(message.result.citations)}
                  </p>
                  <div className="mt-2 grid gap-2">
                  {message.result.citations.slice(0, 3).map((citation) => (
                    <button
                      key={citation.chunk_id}
                      onClick={() => onSeek(citation.start)}
                      title={`Seek video to ${citation.timestamp_label ?? `${formatTime(citation.start)}–${formatTime(citation.end)}`}`}
                      className="citation-chip rounded-xl px-3 py-2 text-left text-xs"
                    >
                      <span className="flex items-center justify-between gap-3">
                        <span className="block font-mono font-semibold">
                          {citation.timestamp_label ??
                            `${formatTime(citation.start)}–${formatTime(citation.end)}`}
                        </span>
                        <span className="evidence-action">Seek video</span>
                      </span>
                      <span className="evidence-excerpt mt-1 block leading-5">
                        {citation.excerpt}
                      </span>
                      {citation.reason && (
                        <span className="evidence-reason mt-1 block leading-5">
                          {citation.reason}
                        </span>
                      )}
                    </button>
                  ))}
                  </div>
                </div>
              )}
            </div>
            {message.role === 'user' && <UserRound className="text-theme-accent mt-2" size={20} />}
          </div>
        ))}
      </div>
      <div className="tab-border mt-5 flex gap-2 border-t pt-5">
        <input
          value={question}
          onChange={(event) => setQuestion(event.target.value)}
          onKeyDown={(event) => event.key === 'Enter' && void send()}
          maxLength={1000}
          autoFocus
          placeholder="Ask about this video, or try: What can you answer?"
          className="input-theme h-12 flex-1 rounded-xl px-4 text-sm"
        />
        <button
          onClick={() => void send()}
          disabled={!question.trim() || loading}
          className="primary-button rounded-xl px-4 disabled:opacity-40"
        >
          <Send size={19} />
        </button>
      </div>
      <p className="text-theme-muted mt-2 text-xs leading-5">
        Tip: Ask for summaries, definitions, steps, examples, timestamps, or what questions this
        video can answer.
      </p>
    </div>
  )
}

import { AlertTriangle, Info } from 'lucide-react'

interface Props {
  title: string
  message: string
  detail?: string | null
  tone?: 'info' | 'warning'
}

export function AiStatusBanner({
  title,
  message,
  detail,
  tone = 'warning',
}: Props) {
  const Icon = tone === 'warning' ? AlertTriangle : Info

  return (
    <aside className={`ai-status-banner ai-status-${tone}`} role="status">
      <Icon className="mt-0.5 shrink-0" size={20} aria-hidden="true" />
      <div>
        <strong className="block text-sm">{title}</strong>
        <p className="mt-1 text-sm leading-6">{message}</p>
        {detail && <p className="mt-1 text-xs leading-5 opacity-80">{detail}</p>}
      </div>
    </aside>
  )
}


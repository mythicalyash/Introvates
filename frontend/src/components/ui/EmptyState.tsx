import { Inbox } from 'lucide-react'
import type { ReactNode } from 'react'

export function EmptyState({
  title = 'No matching records',
  description = 'No observations matched the selected dataset or filter criteria.',
  action,
}: {
  title?: string
  description?: string
  action?: ReactNode
}) {
  return (
    <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-border bg-bg-app/50 px-6 py-10 text-center">
      <div className="flex h-10 w-10 items-center justify-center rounded-full bg-stone-100 text-text-muted">
        <Inbox className="h-5 w-5" />
      </div>
      <h4 className="mt-3 text-sm font-medium text-text-primary">{title}</h4>
      <p className="mt-1 max-w-md text-xs text-text-secondary">{description}</p>
      {action ? <div className="mt-4">{action}</div> : null}
    </div>
  )
}

import { Bot, Maximize2, RotateCcw, X } from 'lucide-react'
import { Link, useLocation } from 'react-router-dom'
import { useCopilotContext } from '../../contexts/CopilotContext'
import { Badge } from '../ui/Badge'
import { CaseDetailDrawer } from './CaseDetailDrawer'
import { CopilotMessageList } from './CopilotMessageList'

export function DockedCopilotPanel() {
  const { pathname } = useLocation()
  const {
    dockOpen,
    setDockOpen,
    turns,
    clearConversation,
    activeCaseDrawerId,
    closeCaseDrawer,
  } = useCopilotContext()

  const isCopilotPage = pathname.startsWith('/copilot')

  return (
    <>
      {!isCopilotPage ? (
        dockOpen ? (
          <aside
            aria-label="Docked Process Copilot"
            className="fixed bottom-4 right-4 top-20 z-40 flex w-[420px] max-w-[calc(100vw-2rem)] flex-col rounded-2xl border border-border bg-bg-card p-4 shadow-2xl"
          >
            <div className="mb-3 flex items-center justify-between gap-2 border-b border-border pb-3">
              <div className="flex items-center gap-2">
                <Bot className="h-4 w-4 text-primary-dark" />
                <span className="text-sm font-semibold text-text-primary">
                  Process Copilot
                </span>
                <Badge tone="teal" className="px-2 py-0 text-[10px]">
                  Engine-grounded
                </Badge>
              </div>
              <div className="flex items-center gap-1">
                {turns.length > 0 ? (
                  <button
                    type="button"
                    onClick={clearConversation}
                    aria-label="Clear chat"
                    title="Clear conversation"
                    className="rounded-lg p-1.5 text-text-secondary hover:bg-bg-app hover:text-text-primary"
                  >
                    <RotateCcw className="h-3.5 w-3.5" />
                  </button>
                ) : null}
                <Link
                  to="/copilot"
                  title="Expand full Copilot page"
                  className="rounded-lg p-1.5 text-text-secondary hover:bg-bg-app hover:text-text-primary"
                >
                  <Maximize2 className="h-3.5 w-3.5" />
                </Link>
                <button
                  type="button"
                  onClick={() => setDockOpen(false)}
                  aria-label="Minimize Copilot dock"
                  className="rounded-lg p-1.5 text-text-secondary hover:bg-bg-app hover:text-text-primary"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>
            </div>

            <CopilotMessageList compact />
          </aside>
        ) : (
          <button
            type="button"
            onClick={() => setDockOpen(true)}
            data-testid="copilot-dock-launcher"
            className="fixed bottom-5 right-6 z-40 inline-flex items-center gap-2 rounded-full border border-border bg-rail px-4 py-2.5 text-xs font-semibold text-white shadow-lg transition hover:bg-rail-hover"
          >
            <Bot className="h-4 w-4 text-primary" />
            <span>Copilot</span>
            {turns.length > 0 ? (
              <span className="rounded-full bg-primary px-1.5 py-0.5 text-[10px] font-bold text-stone-950 tabular-nums">
                {turns.length}
              </span>
            ) : null}
          </button>
        )
      ) : null}

      <CaseDetailDrawer caseId={activeCaseDrawerId} onClose={closeCaseDrawer} />
    </>
  )
}

import { useMemo, useState, type FormEvent } from 'react'
import {
  AlertCircle,
  Bot,
  ChevronDown,
  ChevronRight,
  FileSearch,
  Network,
  Send,
  Sparkles,
} from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { useCopilotContext } from '../../contexts/CopilotContext'
import { useDomainContext } from '../../contexts/DomainContext'
import { useCases } from '../../hooks/useCaseHooks'
import { useDomains } from '../../hooks/useDomains'
import { formatDomainLabel } from '../../utils/format'
import { Badge, type BadgeTone } from '../ui/Badge'

function epistemicShortBadge(raw: string): { label: string; tone: BadgeTone } {
  const norm = raw.toLowerCase()
  if (norm.includes('assumption')) {
    return { label: 'assumption', tone: 'amber' }
  }
  if (norm.includes('observed')) {
    return { label: 'observed', tone: 'teal' }
  }
  return { label: 'computed', tone: 'neutral' }
}

export function CopilotMessageList({
  compact = false,
}: {
  compact?: boolean
}) {
  const navigate = useNavigate()
  const { activeDomain } = useDomainContext()
  const { currentDomain } = useDomains()
  const casesQuery = useCases({
    page: 1,
    page_size: 5,
    sort_by: 'case_id',
    sort_dir: 'asc',
  })
  const { turns, isAsking, askQuestion, openCaseDrawer } = useCopilotContext()

  const [input, setInput] = useState('')
  const [expandedTurnIds, setExpandedTurnIds] = useState<
    Record<string, boolean>
  >({})

  const firstActivity = currentDomain?.known_activities?.[0] ?? null
  const firstCaseId = casesQuery.data?.items?.[0]?.case_id ?? null

  const suggestedQuestions = useMemo(() => {
    const list: string[] = [
      'Why is cycle time high?',
      'Who skips controls?',
      'What is the top bottleneck?',
    ]
    if (firstActivity) {
      list.push(`What if we automate ${firstActivity}?`)
    }
    if (firstCaseId) {
      list.push(`Inspect case ${firstCaseId}`)
    }
    return list
  }, [firstActivity, firstCaseId])

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault()
    if (!input.trim() || isAsking) return
    const nextQ = input
    setInput('')
    void askQuestion(nextQ)
  }

  const toggleDetails = (id: string) => {
    setExpandedTurnIds((prev) => ({ ...prev, [id]: !prev[id] }))
  }

  return (
    <div
      className={
        compact
          ? 'flex min-h-0 flex-1 flex-col gap-3'
          : 'flex flex-col gap-4'
      }
    >
      {/* Dynamic Starter Prompt Chips */}
      <div className="flex flex-wrap gap-1.5">
        {suggestedQuestions.map((pq) => (
          <button
            key={pq}
            type="button"
            disabled={isAsking || !activeDomain}
            onClick={() => void askQuestion(pq)}
            className="inline-flex items-center gap-1 rounded-full border border-border bg-bg-app px-2.5 py-1 text-[11px] text-text-primary transition hover:border-primary hover:bg-primary-light/25 disabled:opacity-50"
          >
            <Sparkles className="h-3 w-3 shrink-0 text-primary-dark" />
            <span>{pq}</span>
          </button>
        ))}
      </div>

      {/* Transcript Scroll Region */}
      <div
        className={
          compact
            ? 'min-h-0 flex-1 space-y-3 overflow-y-auto rounded-xl border border-border bg-bg-app/60 p-3'
            : 'min-h-72 max-h-[460px] space-y-3 overflow-y-auto rounded-2xl border border-border bg-bg-app/60 p-4'
        }
      >
        {turns.length === 0 ? (
          <div className="flex flex-col items-center justify-center py-8 text-center text-xs text-text-secondary">
            <Bot className="h-7 w-7 text-primary-dark" />
            <p className="mt-2 font-medium text-text-primary">
              Process Copilot for {formatDomainLabel(activeDomain)}
            </p>
            <p className="mt-1 max-w-sm text-[11px] text-text-muted">
              Explains figures strictly from engine tools (never invents metrics). Click any cited case chip to inspect or activity chip to highlight on Process Map.
            </p>
          </div>
        ) : (
          turns.map((t) => {
            const detailsOpen = Boolean(expandedTurnIds[t.id])
            return (
              <div
                key={t.id}
                className={`flex ${
                  t.role === 'user' ? 'justify-end' : 'justify-start'
                }`}
              >
                <div
                  className={`max-w-[92%] rounded-2xl px-3.5 py-2.5 text-xs ${
                    t.role === 'user'
                      ? 'bg-rail text-white'
                      : 'border border-border bg-bg-card text-text-primary shadow-xs'
                  }`}
                >
                  {t.role === 'assistant' ? (
                    <div className="mb-1.5 flex flex-wrap items-center gap-1.5">
                      {(t.epistemicTags ?? []).map((tag) => {
                        const info = epistemicShortBadge(tag)
                        return (
                          <Badge
                            key={tag}
                            tone={info.tone}
                            className="px-2 py-0 text-[10px]"
                          >
                            {info.label}
                          </Badge>
                        )
                      })}
                      {t.routerMode ? (
                        <Badge
                          tone="neutral"
                          className="px-2 py-0 font-mono text-[10px]"
                        >
                          {t.routerMode}
                        </Badge>
                      ) : null}
                      {t.toolsUsed && t.toolsUsed.length > 0 ? (
                        <span className="font-mono text-[10px] text-text-muted">
                          tools: {t.toolsUsed.join(', ')}
                        </span>
                      ) : null}
                    </div>
                  ) : null}

                  <p className="leading-relaxed">{t.text}</p>

                  {t.error ? (
                    <div className="mt-1.5 flex items-center gap-1 text-[11px] text-danger">
                      <AlertCircle className="h-3.5 w-3.5 shrink-0" />
                      <span>{t.error}</span>
                    </div>
                  ) : null}

                  {t.role === 'assistant' ? (
                    <div className="mt-2.5 space-y-2 border-t border-border/60 pt-2">
                      {/* Cited Case ID Chips (open CaseDetailDrawer in place) */}
                      {t.citedCaseIds && t.citedCaseIds.length > 0 ? (
                        <div className="flex flex-wrap items-center gap-1">
                          <span className="text-[10px] text-text-muted">
                            Cases:
                          </span>
                          {t.citedCaseIds.map((cid) => (
                            <button
                              key={cid}
                              type="button"
                              onClick={() => openCaseDrawer(cid)}
                              title={`Inspect forensic trace for ${cid}`}
                              className="inline-flex items-center gap-1 rounded-md border border-border bg-bg-app px-1.5 py-0.5 font-mono text-[10px] font-medium text-text-primary transition hover:border-primary hover:bg-primary-light/25"
                            >
                              <FileSearch className="h-2.5 w-2.5 text-primary-dark" />
                              {cid}
                            </button>
                          ))}
                        </div>
                      ) : null}

                      {/* Cited Activity Chips (highlight node on Process Map) */}
                      {t.citedActivities && t.citedActivities.length > 0 ? (
                        <div className="flex flex-wrap items-center gap-1">
                          <span className="text-[10px] text-text-muted">
                            Map nodes:
                          </span>
                          {t.citedActivities.map((act) => (
                            <button
                              key={act}
                              type="button"
                              onClick={() =>
                                navigate(
                                  `/process-map?node=${encodeURIComponent(act)}`,
                                )
                              }
                              title={`Highlight "${act}" on Process Map`}
                              className="inline-flex items-center gap-1 rounded-md border border-teal/40 bg-teal-light/40 px-1.5 py-0.5 text-[10px] font-medium text-teal transition hover:bg-teal-light"
                            >
                              <Network className="h-2.5 w-2.5" />
                              {act}
                            </button>
                          ))}
                        </div>
                      ) : null}

                      {/* Epistemic Claims Breakdown + Event IDs Toggle */}
                      {(t.claims && t.claims.length > 0) ||
                      (t.citedEventIds && t.citedEventIds.length > 0) ? (
                        <div>
                          <button
                            type="button"
                            onClick={() => toggleDetails(t.id)}
                            className="inline-flex items-center gap-1 text-[10px] font-medium text-text-secondary hover:text-text-primary"
                          >
                            {detailsOpen ? (
                              <ChevronDown className="h-3 w-3" />
                            ) : (
                              <ChevronRight className="h-3 w-3" />
                            )}
                            Evidence ledger ({t.claims?.length ?? 0} claims
                            {t.citedEventIds?.length
                              ? `, ${t.citedEventIds.length} event_ids`
                              : ''}
                            )
                          </button>

                          {detailsOpen ? (
                            <div className="mt-1.5 space-y-1.5 rounded-lg border border-border bg-bg-app/70 p-2 text-[10px]">
                              {t.claims?.map((c, idx) => {
                                const ep = epistemicShortBadge(c.epistemic_type)
                                return (
                                  <div
                                    key={idx}
                                    className="flex flex-wrap items-start gap-1.5"
                                  >
                                    <Badge
                                      tone={ep.tone}
                                      className="px-1.5 py-0 text-[9px]"
                                    >
                                      {ep.label}
                                    </Badge>
                                    <span className="flex-1 text-text-secondary">
                                      {c.statement}
                                    </span>
                                  </div>
                                )
                              })}
                              {t.citedEventIds &&
                              t.citedEventIds.length > 0 ? (
                                <div className="border-t border-border/60 pt-1 font-mono text-[9px] text-text-muted">
                                  event_ids: {t.citedEventIds.join(', ')}
                                </div>
                              ) : null}
                            </div>
                          ) : null}
                        </div>
                      ) : null}
                    </div>
                  ) : null}
                </div>
              </div>
            )
          })
        )}

        {isAsking ? (
          <div className="flex justify-start">
            <div className="rounded-2xl border border-border bg-bg-card px-3.5 py-2 text-xs text-text-secondary">
              Routing to domain engine...
            </div>
          </div>
        ) : null}
      </div>

      {/* Input Bar */}
      <form onSubmit={handleSubmit} className="flex gap-2">
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder={
            compact
              ? 'Ask copilot (never computes)...'
              : 'Ask why cycle time is high, who skips controls, what if we automate <step>, or case <ID>...'
          }
          aria-label="Ask Process Copilot"
          className="min-w-0 flex-1 rounded-xl border border-border bg-bg-card px-3 py-2 text-xs text-text-primary focus:border-primary focus:outline-none"
        />
        <button
          type="submit"
          disabled={!input.trim() || isAsking || !activeDomain}
          className="inline-flex shrink-0 items-center gap-1 rounded-xl bg-primary px-3.5 py-2 text-xs font-semibold text-stone-950 transition hover:bg-primary-dark hover:text-white disabled:opacity-50"
        >
          <Send className="h-3.5 w-3.5" />
          Ask
        </button>
      </form>
    </div>
  )
}

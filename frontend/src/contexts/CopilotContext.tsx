import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type PropsWithChildren,
} from 'react'
import { apiJson } from '../api/client'
import type {
  CopilotClaim,
  CopilotRequest,
  CopilotResponse,
} from '../api/types'
import { useDomainContext } from './DomainContext'

export interface CopilotTurn {
  id: string
  role: 'user' | 'assistant'
  text: string
  intent?: string
  routerMode?: string
  toolsUsed?: string[]
  claims?: CopilotClaim[]
  epistemicTags?: string[]
  citedCaseIds?: string[]
  citedActivities?: string[]
  citedEventIds?: string[]
  groundingVerified?: boolean
  fallbackReason?: string | null
  error?: string
}

interface CopilotContextValue {
  dockOpen: boolean
  setDockOpen: (open: boolean) => void
  turns: CopilotTurn[]
  isAsking: boolean
  askQuestion: (question: string) => Promise<void>
  clearConversation: () => void
  activeCaseDrawerId: string | null
  openCaseDrawer: (caseId: string) => void
  closeCaseDrawer: () => void
}

const CopilotContext = createContext<CopilotContextValue | undefined>(undefined)

export function CopilotProvider({ children }: PropsWithChildren) {
  const { activeDomain, setHeaderMeta } = useDomainContext()
  const [dockOpen, setDockOpen] = useState(false)
  const [turnsByDomain, setTurnsByDomain] = useState<
    Record<string, CopilotTurn[]>
  >({})
  const [isAsking, setIsAsking] = useState(false)
  const [activeCaseDrawerId, setActiveCaseDrawerId] = useState<string | null>(
    null,
  )

  useEffect(() => {
    setActiveCaseDrawerId(null)
  }, [activeDomain])

  const domainKey = activeDomain ?? '__default__'
  const turns = turnsByDomain[domainKey] ?? []

  const appendTurn = useCallback((domKey: string, turn: CopilotTurn) => {
    setTurnsByDomain((prev) => ({
      ...prev,
      [domKey]: [...(prev[domKey] ?? []), turn],
    }))
  }, [])

  const askQuestion = useCallback(
    async (question: string) => {
      const trimmed = question.trim()
      if (!trimmed || !activeDomain) return

      const domKey = activeDomain
      const userTurn: CopilotTurn = {
        id: `u-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
        role: 'user',
        text: trimmed,
      }
      appendTurn(domKey, userTurn)
      setIsAsking(true)

      try {
        const res = await apiJson<CopilotResponse, CopilotRequest>(
          '/api/copilot',
          'POST',
          { question: trimmed, domain: activeDomain },
          { domain: activeDomain },
        )
        setHeaderMeta(res.meta)
        appendTurn(domKey, {
          id: `a-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
          role: 'assistant',
          text: res.answer,
          intent: res.intent,
          routerMode: res.router_mode,
          toolsUsed: res.tools_used,
          claims: res.claims,
          epistemicTags: res.epistemic_tags,
          citedCaseIds: res.cited_case_ids,
          citedActivities: res.cited_activities,
          citedEventIds: res.cited_event_ids,
          groundingVerified: res.grounding_verified,
          fallbackReason: res.fallback_reason ?? null,
        })
      } catch (err) {
        appendTurn(domKey, {
          id: `e-${Date.now()}`,
          role: 'assistant',
          text:
            err instanceof Error
              ? `Copilot query failed: ${err.message}`
              : 'Unable to process copilot query right now.',
          error: err instanceof Error ? err.message : 'Request failed',
        })
      } finally {
        setIsAsking(false)
      }
    },
    [activeDomain, appendTurn, setHeaderMeta],
  )

  const clearConversation = useCallback(() => {
    setTurnsByDomain((prev) => ({
      ...prev,
      [domainKey]: [],
    }))
  }, [domainKey])

  const openCaseDrawer = useCallback((caseId: string) => {
    setActiveCaseDrawerId(caseId)
  }, [])

  const closeCaseDrawer = useCallback(() => {
    setActiveCaseDrawerId(null)
  }, [])

  const value = useMemo<CopilotContextValue>(
    () => ({
      dockOpen,
      setDockOpen,
      turns,
      isAsking,
      askQuestion,
      clearConversation,
      activeCaseDrawerId,
      openCaseDrawer,
      closeCaseDrawer,
    }),
    [
      dockOpen,
      turns,
      isAsking,
      askQuestion,
      clearConversation,
      activeCaseDrawerId,
      openCaseDrawer,
      closeCaseDrawer,
    ],
  )

  return (
    <CopilotContext.Provider value={value}>{children}</CopilotContext.Provider>
  )
}

export function useCopilotContext(): CopilotContextValue {
  const ctx = useContext(CopilotContext)
  if (!ctx) {
    throw new Error('useCopilotContext must be used inside CopilotProvider')
  }
  return ctx
}

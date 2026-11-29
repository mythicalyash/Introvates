import {
  createContext,
  useCallback,
  useContext,
  useMemo,
  useState,
  type PropsWithChildren,
} from 'react'
import { useQueryClient } from '@tanstack/react-query'
import type { ResponseMeta } from '../api/types'

interface DomainContextValue {
  activeDomain: string | null
  setActiveDomain: (domainId: string) => void
  headerMeta: ResponseMeta | null
  setHeaderMeta: (meta: ResponseMeta | null) => void
  searchQuery: string
  setSearchQuery: (q: string) => void
}

const DomainContext = createContext<DomainContextValue | undefined>(undefined)

export function DomainProvider({ children }: PropsWithChildren) {
  const queryClient = useQueryClient()
  const [activeDomain, setActiveDomainRaw] = useState<string | null>(null)
  const [headerMeta, setHeaderMeta] = useState<ResponseMeta | null>(null)
  const [searchQuery, setSearchQuery] = useState<string>('')

  const setActiveDomain = useCallback(
    (domainId: string) => {
      setActiveDomainRaw((prev) => {
        if (prev === domainId) return prev
        setHeaderMeta(null)
        return domainId
      })
      void queryClient.invalidateQueries({
        predicate: (query) => query.queryKey[0] !== 'domains',
      })
    },
    [queryClient],
  )

  const value = useMemo<DomainContextValue>(
    () => ({
      activeDomain,
      setActiveDomain,
      headerMeta,
      setHeaderMeta,
      searchQuery,
      setSearchQuery,
    }),
    [activeDomain, setActiveDomain, headerMeta, searchQuery],
  )

  return (
    <DomainContext.Provider value={value}>{children}</DomainContext.Provider>
  )
}

export function useDomainContext(): DomainContextValue {
  const ctx = useContext(DomainContext)
  if (!ctx) {
    throw new Error('useDomainContext must be used inside DomainProvider')
  }
  return ctx
}

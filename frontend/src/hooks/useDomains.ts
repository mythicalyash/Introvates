import { useEffect } from 'react'
import { useQuery } from '@tanstack/react-query'
import { apiGet } from '../api/client'
import type { DomainCatalogItem, DomainsResponse } from '../api/types'
import { useDomainContext } from '../contexts/DomainContext'

export function useDomains() {
  const { activeDomain, setActiveDomain } = useDomainContext()

  const query = useQuery<DomainsResponse>({
    queryKey: ['domains'],
    queryFn: ({ signal }) => apiGet<DomainsResponse>('/api/domains', undefined, signal),
    staleTime: 60_000,
  })

  useEffect(() => {
    const list = query.data?.domains
    if (!list || list.length === 0) return
    if (!activeDomain || !list.some((d) => d.domain_id === activeDomain)) {
      setActiveDomain(list[0].domain_id)
    }
  }, [query.data, activeDomain, setActiveDomain])

  const currentDomain: DomainCatalogItem | undefined = query.data?.domains.find(
    (d) => d.domain_id === activeDomain,
  )

  return {
    ...query,
    domains: query.data?.domains ?? [],
    currentDomain,
    globalMeta: query.data?.meta ?? null,
  }
}

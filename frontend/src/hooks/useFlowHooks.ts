import { useQuery } from '@tanstack/react-query'
import { apiGet } from '../api/client'
import type {
  BottlenecksData,
  DeviationsData,
  ProcessGraphData,
  VariantsData,
} from '../api/types'
import { useDomainContext } from '../contexts/DomainContext'

export function useProcessGraph(layer: 'observed' | 'standard' | 'diff') {
  const { activeDomain } = useDomainContext()
  return useQuery<ProcessGraphData>({
    queryKey: ['process-graph', activeDomain, layer],
    queryFn: ({ signal }) =>
      apiGet<ProcessGraphData>(
        '/api/process-graph',
        { domain: activeDomain, layer },
        signal,
      ),
    enabled: Boolean(activeDomain),
  })
}

export function useBottlenecks(limit?: number) {
  const { activeDomain } = useDomainContext()
  return useQuery<BottlenecksData>({
    queryKey: ['bottlenecks', activeDomain, limit ?? 'all'],
    queryFn: ({ signal }) =>
      apiGet<BottlenecksData>(
        '/api/bottlenecks',
        { domain: activeDomain, limit },
        signal,
      ),
    enabled: Boolean(activeDomain),
  })
}

export function useVariants(includeInsufficient = true) {
  const { activeDomain } = useDomainContext()
  return useQuery<VariantsData>({
    queryKey: ['variants', activeDomain, includeInsufficient],
    queryFn: ({ signal }) =>
      apiGet<VariantsData>(
        '/api/variants',
        { domain: activeDomain, include_insufficient: includeInsufficient },
        signal,
      ),
    enabled: Boolean(activeDomain),
  })
}

export function useDeviations() {
  const { activeDomain } = useDomainContext()
  return useQuery<DeviationsData>({
    queryKey: ['deviations', activeDomain],
    queryFn: ({ signal }) =>
      apiGet<DeviationsData>('/api/deviations', { domain: activeDomain }, signal),
    enabled: Boolean(activeDomain),
  })
}

import { useMutation, useQuery } from '@tanstack/react-query'
import { apiGet, apiJson } from '../api/client'
import type {
  RecommendationsData,
  SimulationData,
  SimulationPayload,
} from '../api/types'
import { useDomainContext } from '../contexts/DomainContext'

export function useRecommendations() {
  const { activeDomain } = useDomainContext()
  return useQuery<RecommendationsData>({
    queryKey: ['recommendations', activeDomain],
    queryFn: ({ signal }) =>
      apiGet<RecommendationsData>(
        '/api/recommendations',
        { domain: activeDomain },
        signal,
      ),
    enabled: Boolean(activeDomain),
  })
}

export function useSimulate() {
  const { activeDomain } = useDomainContext()
  return useMutation<SimulationData, Error, SimulationPayload>({
    mutationFn: (payload) =>
      apiJson<SimulationData, SimulationPayload>(
        '/api/simulate',
        'POST',
        payload,
        { domain: activeDomain },
      ),
  })
}

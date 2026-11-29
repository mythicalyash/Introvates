import { useQuery } from '@tanstack/react-query'
import { apiGet } from '../api/client'
import type { MlScoresData, MlStatusData, MlValidationData } from '../api/types'
import { useDomainContext } from '../contexts/DomainContext'

export function useMlStatus() {
  return useQuery<MlStatusData>({
    queryKey: ['ml-status'],
    queryFn: ({ signal }) => apiGet<MlScoresData & MlStatusData>('/api/ml/status', undefined, signal),
    staleTime: 60_000,
    retry: false,
  })
}

export function useMlScores(
  enabled: boolean,
  scope: 'loaded' | 'unseen' = 'loaded',
) {
  const { activeDomain } = useDomainContext()
  return useQuery<MlScoresData>({
    queryKey: ['ml-scores', activeDomain, scope],
    queryFn: ({ signal }) =>
      apiGet<MlScoresData>(
        '/api/ml/scores',
        { domain: activeDomain, scope },
        signal,
      ),
    enabled: Boolean(activeDomain && enabled),
    retry: false,
  })
}

export function useMlValidation(enabled: boolean) {
  const { activeDomain } = useDomainContext()
  return useQuery<MlValidationData>({
    queryKey: ['ml-validation', activeDomain],
    queryFn: ({ signal }) =>
      apiGet<MlValidationData>(
        '/api/ml/validation',
        { domain: activeDomain },
        signal,
      ),
    enabled: Boolean(activeDomain && enabled),
    retry: false,
  })
}

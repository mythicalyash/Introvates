import { useEffect } from 'react'
import { useQuery } from '@tanstack/react-query'
import { apiGet } from '../api/client'
import type {
  HealthRadarData,
  KpisData,
  TrendsData,
  VolumeHeatmapData,
} from '../api/types'
import { useDomainContext } from '../contexts/DomainContext'

export function useKpis() {
  const { activeDomain, setHeaderMeta } = useDomainContext()
  const query = useQuery<KpisData>({
    queryKey: ['kpis', activeDomain],
    queryFn: ({ signal }) =>
      apiGet<KpisData>('/api/kpis', { domain: activeDomain }, signal),
    enabled: Boolean(activeDomain),
  })

  useEffect(() => {
    if (query.data?.meta && query.data.meta.domain === activeDomain) {
      setHeaderMeta(query.data.meta)
    }
  }, [query.data, activeDomain, setHeaderMeta])

  return query
}

export function useHealthRadar() {
  const { activeDomain } = useDomainContext()
  return useQuery<HealthRadarData>({
    queryKey: ['health-radar', activeDomain],
    queryFn: ({ signal }) =>
      apiGet<HealthRadarData>('/api/health-radar', { domain: activeDomain }, signal),
    enabled: Boolean(activeDomain),
  })
}

export function useVolumeHeatmap(
  mode: 'weekday_hour' | 'activity_week',
  metric: 'events' | 'case_starts' | 'avg_wait',
) {
  const { activeDomain } = useDomainContext()
  return useQuery<VolumeHeatmapData>({
    queryKey: ['volume-heatmap', activeDomain, mode, metric],
    queryFn: ({ signal }) =>
      apiGet<VolumeHeatmapData>(
        '/api/volume-heatmap',
        { domain: activeDomain, mode, metric },
        signal,
      ),
    enabled: Boolean(activeDomain),
  })
}

export function useTrends() {
  const { activeDomain } = useDomainContext()
  return useQuery<TrendsData>({
    queryKey: ['trends', activeDomain],
    queryFn: ({ signal }) =>
      apiGet<TrendsData>('/api/trends', { domain: activeDomain }, signal),
    enabled: Boolean(activeDomain),
  })
}

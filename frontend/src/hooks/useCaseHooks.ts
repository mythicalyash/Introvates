import { useQuery } from '@tanstack/react-query'
import { apiGet } from '../api/client'
import type { CaseDetailData, CasesPageData } from '../api/types'
import { useDomainContext } from '../contexts/DomainContext'

export interface CasesQueryParams {
  finding?: string
  conformance?: string
  status?: string
  impact?: string
  search?: string
  sort_by?:
    | 'case_id'
    | 'elapsed_minutes'
    | 'longest_wait_minutes'
    | 'finding_count'
    | 'step_count'
    | 'start_ts'
    | 'conformance'
  sort_dir?: 'asc' | 'desc'
  page?: number
  page_size?: number
}

export function useCases(params: CasesQueryParams) {
  const { activeDomain } = useDomainContext()
  return useQuery<CasesPageData>({
    queryKey: ['cases', activeDomain, params],
    queryFn: ({ signal }) =>
      apiGet<CasesPageData>(
        '/api/cases',
        { domain: activeDomain, ...params },
        signal,
      ),
    enabled: Boolean(activeDomain),
  })
}

export function useCaseDetail(caseId: string | null) {
  const { activeDomain } = useDomainContext()
  return useQuery<CaseDetailData>({
    queryKey: ['case-detail', activeDomain, caseId],
    queryFn: ({ signal }) =>
      apiGet<CaseDetailData>(
        `/api/cases/${encodeURIComponent(caseId ?? '')}` as '/api/cases/{case_id}',
        { domain: activeDomain },
        signal,
      ),
    enabled: Boolean(activeDomain && caseId),
  })
}

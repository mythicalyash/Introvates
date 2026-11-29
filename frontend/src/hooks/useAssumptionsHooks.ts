import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { apiDelete, apiGet, apiJson, apiMultipart } from '../api/client'
import type {
  AssumptionsPatchPayload,
  AssumptionsResponse,
  UnseenRunData,
} from '../api/types'
import { useDomainContext } from '../contexts/DomainContext'

export function useAssumptions() {
  const { activeDomain } = useDomainContext()
  return useQuery<AssumptionsResponse>({
    queryKey: ['assumptions', activeDomain],
    queryFn: ({ signal }) =>
      apiGet<AssumptionsResponse>(
        '/api/assumptions',
        { domain: activeDomain },
        signal,
      ),
    enabled: Boolean(activeDomain),
  })
}

export function useUpdateAssumptions() {
  const { activeDomain, setHeaderMeta } = useDomainContext()
  const queryClient = useQueryClient()

  return useMutation<AssumptionsResponse, Error, AssumptionsPatchPayload>({
    mutationFn: (patch) =>
      apiJson<AssumptionsResponse, AssumptionsPatchPayload>(
        '/api/assumptions',
        'PUT',
        patch,
        { domain: activeDomain },
      ),
    onSuccess: (res) => {
      setHeaderMeta(res.meta)
      queryClient.setQueryData(['assumptions', activeDomain], res)
      void queryClient.invalidateQueries({ queryKey: ['domains'] })
      void queryClient.invalidateQueries({
        predicate: (q) => q.queryKey[1] === activeDomain,
      })
    },
  })
}

export interface UnseenRunVariables {
  file: File
  domain: string
  columnMapping?: Record<string, string>
  sheetName?: string
  sourceTimezone?: string
}

export function useRunUnseenBatch() {
  const queryClient = useQueryClient()

  return useMutation<UnseenRunData, Error, UnseenRunVariables>({
    mutationFn: ({ file, domain, columnMapping, sheetName, sourceTimezone }) => {
      const fd = new FormData()
      fd.append('file', file)
      fd.append('domain', domain)
      fd.append('export_format', 'json')
      if (columnMapping && Object.keys(columnMapping).length > 0) {
        fd.append('column_mapping', JSON.stringify(columnMapping))
      }
      if (sheetName && sheetName.trim()) {
        fd.append('sheet_name', sheetName.trim())
      }
      if (sourceTimezone && sourceTimezone.trim()) {
        fd.append('source_timezone', sourceTimezone.trim())
      }
      return apiMultipart<UnseenRunData>('/api/unseen/run', fd)
    },
    onSuccess: (res, vars) => {
      void queryClient.invalidateQueries({ queryKey: ['domains'] })
      void queryClient.invalidateQueries({ queryKey: ['sop-candidates', vars.domain] })
      if (res.domain_id) {
        void queryClient.invalidateQueries({
          predicate: (q) => q.queryKey[1] === res.domain_id,
        })
      }
    },
  })
}

export interface DeleteUnseenResponse {
  deleted: boolean
  run_id: string
  domain_id: string
  remaining_unseen_runs: number
}

export interface DeleteUnseenVariables {
  runId: string
  domainId: string
  parentDomain?: string | null
}

export function useDeleteUnseenRun() {
  const { activeDomain, setActiveDomain } = useDomainContext()
  const queryClient = useQueryClient()

  return useMutation<DeleteUnseenResponse, Error, DeleteUnseenVariables>({
    mutationFn: ({ runId }) =>
      apiDelete<DeleteUnseenResponse>(`/api/unseen/${encodeURIComponent(runId)}`),
    onSuccess: (res, vars) => {
      if (activeDomain === res.domain_id || activeDomain === vars.domainId) {
        if (vars.parentDomain) {
          setActiveDomain(vars.parentDomain)
        }
      }
      queryClient.removeQueries({
        predicate: (q) => q.queryKey[1] === res.domain_id || q.queryKey[1] === vars.domainId,
      })
      void queryClient.invalidateQueries({ queryKey: ['domains'] })
    },
  })
}

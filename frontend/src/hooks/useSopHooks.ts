import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { apiGet, apiJson } from '../api/client'
import type {
  SopActionResponse,
  SopCandidatesData,
  SopDiffResponse,
  SopVersionsData,
} from '../api/types'
import { useDomainContext } from '../contexts/DomainContext'

export function useSopCandidates(scope: 'combined' | 'loaded' | 'unseen' = 'combined') {
  const { activeDomain } = useDomainContext()
  return useQuery<SopCandidatesData>({
    queryKey: ['sop-candidates', activeDomain, scope],
    queryFn: ({ signal }) =>
      apiGet<SopCandidatesData>(
        '/api/sop/candidates',
        { domain: activeDomain, scope },
        signal,
      ),
    enabled: Boolean(activeDomain),
  })
}

export function useSopVersions() {
  const { activeDomain } = useDomainContext()
  return useQuery<SopVersionsData>({
    queryKey: ['sop-versions', activeDomain],
    queryFn: ({ signal }) =>
      apiGet<SopVersionsData>('/api/sop/versions', { domain: activeDomain }, signal),
    enabled: Boolean(activeDomain),
  })
}

export function useSopDiff(fromVersion = 'v1', toVersion?: string) {
  const { activeDomain } = useDomainContext()
  return useQuery<SopDiffResponse>({
    queryKey: ['sop-diff', activeDomain, fromVersion, toVersion ?? 'active'],
    queryFn: ({ signal }) =>
      apiGet<SopDiffResponse>(
        '/api/sop/diff',
        { domain: activeDomain, from_version: fromVersion, to_version: toVersion },
        signal,
      ),
    enabled: Boolean(activeDomain),
  })
}

export function useSopMutations() {
  const { activeDomain, setHeaderMeta } = useDomainContext()
  const queryClient = useQueryClient()

  const invalidateAfterSopChange = (meta: SopActionResponse['meta']) => {
    setHeaderMeta(meta)
    void queryClient.invalidateQueries({ queryKey: ['domains'] })
    void queryClient.invalidateQueries({
      predicate: (q) => q.queryKey[1] === activeDomain,
    })
  }

  const adopt = useMutation<
    SopActionResponse,
    Error,
    { candidate_id: string; reason?: string; author?: string }
  >({
    mutationFn: (body) =>
      apiJson('/api/sop/adopt', 'POST', body, { domain: activeDomain }),
    onSuccess: (res) => invalidateAfterSopChange(res.meta),
  })

  const reject = useMutation<
    SopActionResponse,
    Error,
    { candidate_id: string; reason: string; author?: string }
  >({
    mutationFn: (body) =>
      apiJson('/api/sop/reject', 'POST', body, { domain: activeDomain }),
    onSuccess: (res) => invalidateAfterSopChange(res.meta),
  })

  const revert = useMutation<
    SopActionResponse,
    Error,
    { target_version?: string; reason?: string; author?: string }
  >({
    mutationFn: (body) =>
      apiJson('/api/sop/revert', 'POST', body, { domain: activeDomain }),
    onSuccess: (res) => invalidateAfterSopChange(res.meta),
  })

  return { adopt, reject, revert }
}

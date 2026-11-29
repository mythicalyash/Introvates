import { useMutation } from '@tanstack/react-query'
import { apiJson } from '../api/client'
import type { CopilotRequest, CopilotResponse } from '../api/types'
import { useDomainContext } from '../contexts/DomainContext'

export function useAskCopilot() {
  const { activeDomain, setHeaderMeta } = useDomainContext()

  return useMutation<CopilotResponse, Error, CopilotRequest>({
    mutationFn: (payload) =>
      apiJson<CopilotResponse, CopilotRequest>(
        '/api/copilot',
        'POST',
        {
          question: payload.question,
          domain: payload.domain ?? activeDomain ?? undefined,
        },
        activeDomain ? { domain: payload.domain ?? activeDomain } : undefined,
      ),
    onSuccess: (res) => {
      setHeaderMeta(res.meta)
    },
  })
}

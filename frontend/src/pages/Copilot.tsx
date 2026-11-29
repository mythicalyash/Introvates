import { RotateCcw } from 'lucide-react'
import { CopilotMessageList } from '../components/domain/CopilotMessageList'
import { Card } from '../components/ui/Card'
import { useCopilotContext } from '../contexts/CopilotContext'
import { useKpis } from '../hooks/useMetricsHooks'

export function Copilot() {
  const { turns, clearConversation } = useCopilotContext()
  const kpisQuery = useKpis()

  return (
    <div className="space-y-6">
      <Card
        title="Evidence-Grounded Process Copilot"
        subtitle="POST /api/copilot routes intents to existing engine functions and narrates strictly from verified outputs — never computes metrics itself."
        epistemicType="computed statistic"
        sampleSize={kpisQuery.data?.case_counts.n_total_cases}
        headerRight={
          turns.length > 0 ? (
            <button
              type="button"
              onClick={clearConversation}
              className="inline-flex items-center gap-1 rounded-lg border border-border bg-bg-app px-2.5 py-1 text-xs font-medium text-text-secondary hover:text-text-primary"
            >
              <RotateCcw className="h-3.5 w-3.5" />
              Clear thread
            </button>
          ) : undefined
        }
      >
        <CopilotMessageList />
      </Card>
    </div>
  )
}

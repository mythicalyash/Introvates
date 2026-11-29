// @vitest-environment jsdom
import '@testing-library/jest-dom/vitest'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'
import App from '../src/App'
import { RootErrorBoundary } from '../src/components/ui/ErrorBoundary'
import { CopilotProvider } from '../src/contexts/CopilotContext'
import { DomainProvider } from '../src/contexts/DomainContext'

interface DomainBundle {
  domains: {
    domains: Array<{
      domain_id: string
      source_file: string
      known_activities: string[]
      baseline_version: string
    }>
  }
  ml_status: Record<string, unknown>
  by_domain: Record<string, Record<string, unknown>>
}

const SNAPSHOTS: DomainBundle = JSON.parse(
  readFileSync(resolve(__dirname, 'fixtures/realApiSnapshots.json'), 'utf-8'),
)

const ALL_PAGES = [
  { path: '/overview', label: 'Overview' },
  { path: '/process-map', label: 'Process Map' },
  { path: '/cases', label: 'Cases' },
  { path: '/variants', label: 'Variants' },
  { path: '/optimize', label: 'Optimize' },
  { path: '/unseen', label: 'Unseen' },
  { path: '/copilot', label: 'Copilot' },
  { path: '/settings', label: 'Settings' },
] as const

function jsonResponse(payload: unknown, status = 200): Response {
  return new Response(JSON.stringify(payload), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

beforeAll(() => {
  if (!globalThis.ResizeObserver) {
    globalThis.ResizeObserver = class ResizeObserver {
      observe() {}
      unobserve() {}
      disconnect() {}
    }
  }
  if (!window.matchMedia) {
    window.matchMedia = vi.fn().mockImplementation((query: string) => ({
      matches: false,
      media: query,
      onchange: null,
      addListener: vi.fn(),
      removeListener: vi.fn(),
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      dispatchEvent: vi.fn(),
    }))
  }
  Element.prototype.scrollIntoView = vi.fn()
  Object.defineProperty(HTMLElement.prototype, 'clientWidth', {
    configurable: true,
    value: 1024,
  })
  Object.defineProperty(HTMLElement.prototype, 'clientHeight', {
    configurable: true,
    value: 640,
  })
  Object.defineProperty(HTMLElement.prototype, 'offsetWidth', {
    configurable: true,
    value: 1024,
  })
  Object.defineProperty(HTMLElement.prototype, 'offsetHeight', {
    configurable: true,
    value: 640,
  })
  HTMLElement.prototype.getBoundingClientRect = function () {
    return {
      width: 1024,
      height: 640,
      top: 0,
      left: 0,
      right: 1024,
      bottom: 640,
      x: 0,
      y: 0,
      toJSON: () => ({}),
    }
  }
})

beforeEach(() => {
  const defaultDomain = SNAPSHOTS.domains.domains[0]?.domain_id
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: RequestInfo | URL) => {
      const rawUrl = typeof input === 'string' ? input : input.toString()
      const parsed = new URL(rawUrl, 'http://127.0.0.1:5173')
      const pathname = parsed.pathname
      const domain = parsed.searchParams.get('domain') || defaultDomain

      if (pathname === '/api/domains') {
        return jsonResponse(SNAPSHOTS.domains)
      }
      if (pathname === '/api/ml/status') {
        return jsonResponse(SNAPSHOTS.ml_status)
      }

      const domData = SNAPSHOTS.by_domain[domain]
      if (!domData) {
        return jsonResponse(
          { error: 'domain_not_found', message: 'Domain missing' },
          404,
        )
      }

      if (pathname === '/api/volume-heatmap') {
        const metric = parsed.searchParams.get('metric') || 'avg_wait'
        return jsonResponse(
          domData[`/api/volume-heatmap:${metric}`] ??
            domData['/api/volume-heatmap:avg_wait'],
        )
      }
      if (pathname === '/api/process-graph') {
        const layer = parsed.searchParams.get('layer') || 'diff'
        return jsonResponse(
          domData[`/api/process-graph:${layer}`] ?? domData['/api/process-graph:diff'],
        )
      }
      if (pathname.startsWith('/api/cases/')) {
        const matchKey = Object.keys(domData).find((k) =>
          k.startsWith('/api/cases/'),
        )
        return jsonResponse(matchKey ? domData[matchKey] : {})
      }

      const exact = domData[pathname]
      if (exact !== undefined) {
        return jsonResponse(exact)
      }
      return jsonResponse({ error: 'not_found', message: `Unhandled ${pathname}` }, 404)
    }),
  )
})

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

describe('Frontend smoke tests across all 8 pages and 4 real PS-03 domains', () => {
  const domainList = SNAPSHOTS.domains.domains

  for (const dom of domainList) {
    describe(`Domain: ${dom.domain_id}`, () => {
      for (const page of ALL_PAGES) {
        it(`renders ${page.label} (${page.path}) with real domain data and zero errors`, async () => {
          window.history.pushState({}, '', page.path)
          const qc = new QueryClient({
            defaultOptions: {
              queries: { retry: false, staleTime: Infinity },
            },
          })

          const { container } = render(
            <QueryClientProvider client={qc}>
              <DomainProvider>
                <CopilotProvider>
                  <App />
                </CopilotProvider>
              </DomainProvider>
            </QueryClientProvider>,
          )

          const pill = await screen.findByTestId(`domain-pill-${dom.domain_id}`)
          if (pill.getAttribute('aria-selected') !== 'true') {
            fireEvent.click(pill)
          }

          await waitFor(() => {
            expect(
              screen.getByTestId(`domain-pill-${dom.domain_id}`).getAttribute('aria-selected'),
            ).toBe('true')
          })

          // Confirm domain-specific real telemetry loaded without error boundaries or stack traces
          await waitFor(() => {
            const text = container.textContent ?? ''
            expect(text).not.toContain('Display temporarily interrupted')
            expect(text).not.toContain('Unable to load analysis view')
            expect(text).not.toContain('Traceback')

            if (page.path === '/overview') {
              const kpis = SNAPSHOTS.by_domain[dom.domain_id]['/api/kpis'] as {
                cycle_time: { median_elapsed_minutes: number }
              }
              expect(text).toContain('Process Debt')
              expect(text).toContain('Higher is better')
              expect(text).toContain('Median (p50)')
              expect(text).toContain('Queue Wait')
              expect(text).toContain('Active Work')
              expect(text).toContain('Bottleneck Analysis')
              expect(text).toContain('Total Queue Wait')
              expect(text).toContain('Missing Controls & Alerts')
              expect(text).toContain(
                Math.round(kpis.cycle_time.median_elapsed_minutes).toString().slice(0, 2),
              )
            } else if (page.path === '/process-map') {
              expect(
                screen.getByRole('tablist', { name: 'Process graph layer' }),
              ).toBeTruthy()
              expect(text).toContain(dom.known_activities[0])
            } else if (page.path === '/cases') {
              const casesPage = SNAPSHOTS.by_domain[dom.domain_id]['/api/cases'] as {
                items: Array<{ case_id: string }>
              }
              expect(text).toContain(casesPage.items[0].case_id)
            } else if (page.path === '/variants') {
              expect(text).toContain('Deviation Taxonomy')
              expect(text).toContain(dom.known_activities[0])
            } else if (page.path === '/optimize') {
              const recs = SNAPSHOTS.by_domain[dom.domain_id]['/api/recommendations'] as {
                recommendations: Array<{ title: string }>
              }
              expect(text).toContain('SOP Evolution')
              expect(text).toContain(recs.recommendations[0].title)
            } else if (page.path === '/unseen') {
              expect(text).toContain('Active Frozen Baseline Reference')
              expect(text).toContain(dom.baseline_version)
            } else if (page.path === '/copilot') {
              expect(text).toContain('Evidence-Grounded Process Copilot')
            } else if (page.path === '/settings') {
              expect(text).toContain(dom.source_file)
            }
          })
        })
      }
    })
  }

  it('RootErrorBoundary catches rendering errors without exposing JS stack traces', () => {
    const spy = vi.spyOn(console, 'error').mockImplementation(() => {})
    function Boom(): never {
      const err = new Error('Simulated UI render failure')
      err.stack = 'Error: Simulated UI render failure\n    at Boom (/secret/path/Boom.tsx:12:9)'
      throw err
    }

    const { container } = render(
      <RootErrorBoundary>
        <Boom />
      </RootErrorBoundary>,
    )

    expect(screen.getByRole('alert')).toHaveTextContent('Display temporarily interrupted')
    expect(container.textContent).not.toContain('/secret/path/Boom.tsx')
    expect(container.textContent).not.toContain('at Boom')
    spy.mockRestore()
  })

  it('renders unseen dataset pill across analytics pages and supports DELETE', async () => {
    const baseDom = SNAPSHOTS.domains.domains[0]
    const baseData = SNAPSHOTS.by_domain[baseDom.domain_id]
    const unseenRunId = 'abc123def456'
    const unseenDomainId = `unseen-${unseenRunId}`
    const unseenLabel = 'Sample unseen run, 2 cases'
    const baseKpis = baseData['/api/kpis'] as Record<string, unknown>
    let deletedCalled = false

    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const rawUrl = typeof input === 'string' ? input : input.toString()
        const parsed = new URL(rawUrl, 'http://127.0.0.1:5173')
        const pathname = parsed.pathname
        const method = (init?.method ?? 'GET').toUpperCase()

        if (pathname === `/api/unseen/${unseenRunId}` && method === 'DELETE') {
          deletedCalled = true
          return jsonResponse({
            deleted: true,
            run_id: unseenRunId,
            domain_id: unseenDomainId,
            remaining_unseen_runs: 0,
          })
        }

        if (pathname === '/api/domains') {
          const doms = deletedCalled
            ? SNAPSHOTS.domains.domains
            : [
                ...SNAPSHOTS.domains.domains,
                {
                  ...baseDom,
                  domain_id: unseenDomainId,
                  label: unseenLabel,
                  is_unseen: true,
                  parent_domain: baseDom.domain_id,
                  run_id: unseenRunId,
                  n_cases: 2,
                },
              ]
          return jsonResponse({ ...SNAPSHOTS.domains, domains: doms })
        }
        if (pathname === '/api/ml/status') {
          return jsonResponse(SNAPSHOTS.ml_status)
        }
        if (pathname === '/api/kpis') {
          const dom = parsed.searchParams.get('domain') || baseDom.domain_id
          if (dom === unseenDomainId) {
            return jsonResponse({
              ...baseKpis,
              meta: { ...(baseKpis.meta as Record<string, unknown>), domain: unseenDomainId, n_cases: 2 },
              case_counts: { n_total_cases: 2, n_complete_cases: 2, n_incomplete_cases: 0, completion_rate: 1, epistemic_type: 'observed fact' },
              evidence_summary: {
                mode: 'apply',
                n_total_cases: 2,
                n_complete_cases: 2,
                min_sample_threshold: 3,
                insufficient_evidence: true,
                evidence_note: 'insufficient evidence: complete cohort n=2 below min=3',
              },
            })
          }
          return jsonResponse(baseKpis)
        }
        if (pathname === '/api/volume-heatmap') {
          const metric = parsed.searchParams.get('metric') || 'avg_wait'
          return jsonResponse(baseData[`/api/volume-heatmap:${metric}`] ?? baseData['/api/volume-heatmap:avg_wait'])
        }
        if (pathname === '/api/process-graph') {
          const layer = parsed.searchParams.get('layer') || 'diff'
          return jsonResponse(baseData[`/api/process-graph:${layer}`] ?? baseData['/api/process-graph:diff'])
        }
        if (pathname.startsWith('/api/cases/')) {
          const matchKey = Object.keys(baseData).find((k) => k.startsWith('/api/cases/'))
          return jsonResponse(matchKey ? baseData[matchKey] : {})
        }
        const exact = baseData[pathname]
        return exact !== undefined
          ? jsonResponse(exact)
          : jsonResponse({ error: 'not_found' }, 404)
      }),
    )

    window.history.pushState({}, '', '/overview')
    const qc = new QueryClient({
      defaultOptions: { queries: { retry: false, staleTime: 0 } },
    })

    render(
      <QueryClientProvider client={qc}>
        <DomainProvider>
          <CopilotProvider>
            <App />
          </CopilotProvider>
        </DomainProvider>
      </QueryClientProvider>,
    )

    const unseenPill = await screen.findByTestId(`domain-pill-${unseenDomainId}`)
    expect(unseenPill).toHaveTextContent(unseenLabel)
    fireEvent.click(unseenPill)

    const banner = await screen.findByTestId('overview-insufficient-evidence-banner')
    expect(banner).toHaveTextContent('Insufficient evidence')
    expect(screen.getByText('Apply Mode · Frozen Baseline')).toBeInTheDocument()

    const delBtn = screen.getByTestId(`delete-unseen-${unseenDomainId}`)
    fireEvent.click(delBtn)
    await waitFor(() => {
      expect(deletedCalled).toBe(true)
    })
  })
})

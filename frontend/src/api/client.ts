import type { paths } from './schema'
import type {
  ColumnCandidate,
  QualitySummary,
  SchemaDetectionPayload,
} from './types'

const BASE_URL = (import.meta.env.VITE_API_BASE as string | undefined) ?? ''

function resolveTimeoutMs(defaultMs: number): number {
  const raw = import.meta.env.VITE_API_TIMEOUT_MS as string | undefined
  if (!raw) return defaultMs
  const parsed = Number(raw)
  return Number.isFinite(parsed) && parsed > 0 ? parsed : defaultMs
}

const DEFAULT_TIMEOUT_MS = resolveTimeoutMs(30_000)
const UPLOAD_TIMEOUT_MS = Math.max(resolveTimeoutMs(30_000), 90_000)

function sanitizeErrorText(raw: string): string {
  const firstLine = raw.split('\n')[0]?.trim() ?? ''
  if (
    !firstLine ||
    firstLine.includes('Traceback (most recent') ||
    firstLine.startsWith('<html') ||
    firstLine.startsWith('<!DOCTYPE')
  ) {
    return 'Unexpected server response. Please retry or check server logs.'
  }
  return firstLine.length > 240 ? `${firstLine.slice(0, 240)}...` : firstLine
}

export class ApiError extends Error {
  readonly status: number
  readonly code: string
  readonly details: Record<string, unknown> | null
  readonly qualitySummary: QualitySummary | null
  readonly ambiguousFields: string[]
  readonly fieldConfidences: Record<string, number>
  readonly candidatesByField: Record<string, ColumnCandidate[]>
  readonly sheetCandidates: Array<Record<string, unknown>>

  constructor(
    status: number,
    message: string,
    payload?: Partial<SchemaDetectionPayload>,
  ) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = payload?.error ?? `http_${status}`
    this.details = payload?.details ?? null
    this.qualitySummary = payload?.quality_summary ?? null
    this.ambiguousFields = payload?.ambiguous_fields ?? []
    this.fieldConfidences = payload?.field_confidences ?? {}
    this.candidatesByField = payload?.candidates_by_field ?? {}
    this.sheetCandidates = payload?.sheet_candidates ?? []
  }
}

export type QueryValue = string | number | boolean | null | undefined

export function buildUrl(
  path: keyof paths | string,
  params?: Record<string, QueryValue>,
): string {
  const sp = new URLSearchParams()
  if (params) {
    for (const [key, val] of Object.entries(params)) {
      if (val !== undefined && val !== null && String(val).trim() !== '') {
        sp.set(key, String(val))
      }
    }
  }
  const qs = sp.toString()
  return `${BASE_URL}${String(path)}${qs ? `?${qs}` : ''}`
}

async function parseErrorResponse(res: Response): Promise<ApiError> {
  let payload: Partial<SchemaDetectionPayload> | undefined
  let msg = `Request failed (${res.status} ${res.statusText})`
  const contentType = res.headers.get('content-type') ?? ''
  if (contentType.includes('application/json')) {
    try {
      const json = (await res.json()) as Record<string, unknown>
      payload = json as Partial<SchemaDetectionPayload>
      if (typeof json.message === 'string' && json.message.trim()) {
        msg = json.message
      } else if (typeof json.detail === 'string' && json.detail.trim()) {
        msg = json.detail
      }
    } catch {
      // Fallback to HTTP status text
    }
  } else {
    try {
      const text = await res.text()
      if (text.trim()) msg = sanitizeErrorText(text)
    } catch {
      // Ignore read failure
    }
  }
  return new ApiError(res.status, msg, payload)
}

async function fetchWithTimeout(
  input: string,
  init: RequestInit,
  timeoutMs: number,
  externalSignal?: AbortSignal,
): Promise<Response> {
  const controller = new AbortController()
  let timedOut = false
  const timer = setTimeout(() => {
    timedOut = true
    controller.abort()
  }, timeoutMs)

  const onExternalAbort = () => controller.abort()
  if (externalSignal) {
    if (externalSignal.aborted) {
      clearTimeout(timer)
      controller.abort()
    } else {
      externalSignal.addEventListener('abort', onExternalAbort, { once: true })
    }
  }

  try {
    return await fetch(input, { ...init, signal: controller.signal })
  } catch (err) {
    if (timedOut) {
      throw new ApiError(408, `Request timed out after ${Math.round(timeoutMs / 1000)}s.`, {
        error: 'request_timeout',
      })
    }
    throw err
  } finally {
    clearTimeout(timer)
    externalSignal?.removeEventListener('abort', onExternalAbort)
  }
}

export async function apiGet<T>(
  path: keyof paths,
  params?: Record<string, QueryValue>,
  signal?: AbortSignal,
): Promise<T> {
  const res = await fetchWithTimeout(
    buildUrl(path, params),
    {
      method: 'GET',
      headers: { Accept: 'application/json' },
    },
    DEFAULT_TIMEOUT_MS,
    signal,
  )
  if (!res.ok) {
    throw await parseErrorResponse(res)
  }
  return (await res.json()) as T
}

export async function apiJson<T, B = unknown>(
  path: keyof paths,
  method: 'POST' | 'PUT',
  body: B,
  params?: Record<string, QueryValue>,
): Promise<T> {
  const res = await fetchWithTimeout(
    buildUrl(path, params),
    {
      method,
      headers: {
        'Content-Type': 'application/json',
        Accept: 'application/json',
      },
      body: JSON.stringify(body),
    },
    DEFAULT_TIMEOUT_MS,
  )
  if (!res.ok) {
    throw await parseErrorResponse(res)
  }
  return (await res.json()) as T
}

export async function apiMultipart<T>(
  path: keyof paths,
  formData: FormData,
  params?: Record<string, QueryValue>,
): Promise<T> {
  const res = await fetchWithTimeout(
    buildUrl(path, params),
    {
      method: 'POST',
      headers: { Accept: 'application/json' },
      body: formData,
    },
    UPLOAD_TIMEOUT_MS,
  )
  if (!res.ok) {
    throw await parseErrorResponse(res)
  }
  return (await res.json()) as T
}

export async function apiDelete<T>(
  path: string,
  params?: Record<string, QueryValue>,
): Promise<T> {
  const res = await fetchWithTimeout(
    buildUrl(path, params),
    {
      method: 'DELETE',
      headers: { Accept: 'application/json' },
    },
    DEFAULT_TIMEOUT_MS,
  )
  if (!res.ok) {
    throw await parseErrorResponse(res)
  }
  return (await res.json()) as T
}

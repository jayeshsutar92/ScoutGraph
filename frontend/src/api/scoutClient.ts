import type {
  ScoutResumeRequest,
  ScoutRunResponse,
  ScoutStartRequest,
} from '../types/scout'

const RAW_BASE_URL =
  (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? 'http://127.0.0.1:8000'

const API_BASE_URL = RAW_BASE_URL.replace(/\/+$/, '')

export class ScoutApiError extends Error {
  readonly statusCode: number | null

  constructor(message: string, statusCode: number | null = null) {
    super(message)
    this.name = 'ScoutApiError'
    this.statusCode = statusCode
  }
}

interface ErrorResponseBody {
  detail?: string | Array<{ msg?: string }>
}

async function parseErrorMessage(response: Response): Promise<string> {
  try {
    const body = (await response.json()) as ErrorResponseBody
    if (typeof body.detail === 'string' && body.detail.trim()) {
      return body.detail
    }
    if (Array.isArray(body.detail) && body.detail.length > 0) {
      const messages = body.detail
        .map((item) => item.msg)
        .filter((msg): msg is string => Boolean(msg && msg.trim()))
      if (messages.length > 0) {
        return messages.join('; ')
      }
    }
  } catch {
    // Fallback to HTTP status text when body is not JSON.
  }
  return `Request failed with status ${response.status} ${response.statusText}`.trim()
}

async function postJson<TRequest, TResponse>(
  path: string,
  payload: TRequest,
  signal?: AbortSignal,
): Promise<TResponse> {
  let response: Response
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify(payload),
      signal,
    })
  } catch (err) {
    if (err instanceof DOMException && err.name === 'AbortError') {
      throw new ScoutApiError('Request was cancelled.')
    }
    throw new ScoutApiError(
      'Unable to reach the Talent Market Scout backend. Verify the FastAPI server is running.',
    )
  }

  if (!response.ok) {
    const message = await parseErrorMessage(response)
    throw new ScoutApiError(message, response.status)
  }

  return (await response.json()) as TResponse
}

export function startScout(
  payload: ScoutStartRequest,
  signal?: AbortSignal,
): Promise<ScoutRunResponse> {
  return postJson<ScoutStartRequest, ScoutRunResponse>('/api/scout/start', payload, signal)
}

export function resumeScout(
  payload: ScoutResumeRequest,
  signal?: AbortSignal,
): Promise<ScoutRunResponse> {
  return postJson<ScoutResumeRequest, ScoutRunResponse>('/api/scout/resume', payload, signal)
}

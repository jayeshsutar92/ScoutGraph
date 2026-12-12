import { AlertCircle, Radar } from 'lucide-react'
import { useRef, useState } from 'react'
import { resumeScout, ScoutApiError, startScout } from './api/scoutClient'
import { BriefViewer } from './components/BriefViewer'
import { ClarificationCard } from './components/ClarificationCard'
import { RequestBar } from './components/RequestBar'
import type { ScoutRunResponse } from './types/scout'

export function App() {
  const [query, setQuery] = useState('')
  const [activePrompt, setActivePrompt] = useState('')
  const [runResponse, setRunResponse] = useState<ScoutRunResponse | null>(null)
  const [isLoading, setIsLoading] = useState(false)
  const [errorMessage, setErrorMessage] = useState<string | null>(null)
  const inFlightRef = useRef(false)

  async function handleStartScout(promptText: string) {
    if (inFlightRef.current) {
      return
    }
    inFlightRef.current = true
    setIsLoading(true)
    setErrorMessage(null)
    setActivePrompt(promptText)

    try {
      const result = await startScout({ raw_request: promptText })
      setRunResponse(result)
    } catch (err) {
      const message =
        err instanceof ScoutApiError ? err.message : 'Unexpected error while starting scout.'
      setErrorMessage(message)
    } finally {
      inFlightRef.current = false
      setIsLoading(false)
    }
  }

  async function handleResumeScout(answers: string) {
    if (inFlightRef.current || !runResponse) {
      return
    }
    inFlightRef.current = true
    setIsLoading(true)
    setErrorMessage(null)

    try {
      const result = await resumeScout({
        thread_id: runResponse.thread_id,
        answers,
      })
      setRunResponse(result)
    } catch (err) {
      const message =
        err instanceof ScoutApiError ? err.message : 'Unexpected error while resuming scout.'
      setErrorMessage(message)
    } finally {
      inFlightRef.current = false
      setIsLoading(false)
    }
  }

  function handleReset() {
    setQuery('')
    setActivePrompt('')
    setRunResponse(null)
    setErrorMessage(null)
  }

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-5xl items-center justify-between px-4 py-4 sm:px-6">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-600 text-white shadow-xs">
              <Radar className="h-5 w-5" aria-hidden="true" />
            </div>
            <div>
              <h1 className="text-base font-bold tracking-tight text-slate-900 sm:text-lg">
                Talent Market Scout Agent
              </h1>
              <p className="text-xs text-slate-500">
                Grounded Adzuna market intelligence with human-in-the-loop clarification
              </p>
            </div>
          </div>
          <span className="hidden rounded-full border border-slate-200 bg-slate-50 px-3 py-1 text-xs font-medium text-slate-600 sm:inline-flex">
            LangGraph · FastAPI · Pydantic
          </span>
        </div>
      </header>

      <main className="mx-auto max-w-5xl space-y-6 px-4 py-6 sm:px-6 sm:py-8">
        <RequestBar
          query={query}
          isLoading={isLoading}
          onQueryChange={setQuery}
          onSubmit={handleStartScout}
        />

        {errorMessage && (
          <div
            role="alert"
            className="flex items-start gap-3 rounded-2xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800"
          >
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-600" aria-hidden="true" />
            <div>
              <p className="font-semibold">Scout Request Failed</p>
              <p className="mt-0.5 text-xs text-rose-700">{errorMessage}</p>
            </div>
          </div>
        )}

        {runResponse?.status === 'paused' && (
          <ClarificationCard
            threadId={runResponse.thread_id}
            originalRequest={activePrompt || query}
            questions={runResponse.questions}
            isLoading={isLoading}
            onResume={handleResumeScout}
            onReset={handleReset}
          />
        )}

        {runResponse?.status === 'completed' && (
          <BriefViewer response={runResponse} onReset={handleReset} />
        )}
      </main>
    </div>
  )
}

export default App

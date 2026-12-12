import { HelpCircle, Loader2, RotateCcw, Send } from 'lucide-react'
import { useState, type FormEvent } from 'react'

interface ClarificationCardProps {
  threadId: string
  originalRequest: string
  questions: string[]
  isLoading: boolean
  onResume: (answers: string) => void
  onReset: () => void
}

export function ClarificationCard({
  threadId,
  originalRequest,
  questions,
  isLoading,
  onResume,
  onReset,
}: ClarificationCardProps) {
  const [answers, setAnswers] = useState('')

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const trimmed = answers.trim()
    if (!trimmed || isLoading) {
      return
    }
    onResume(trimmed)
  }

  return (
    <section
      aria-live="polite"
      className="rounded-2xl border border-amber-200 bg-amber-50/70 p-5 shadow-sm sm:p-6"
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex items-start gap-3">
          <div className="mt-0.5 rounded-xl bg-amber-100 p-2 text-amber-700">
            <HelpCircle className="h-5 w-5" aria-hidden="true" />
          </div>
          <div>
            <h2 className="text-base font-semibold text-slate-900">
              Clarification Needed Before Scouting
            </h2>
            <p className="mt-0.5 text-xs text-slate-600">
              Your request (<span className="font-medium text-slate-800">{originalRequest}</span>)
              was paused so we can target the right job market.
            </p>
          </div>
        </div>

        <span className="rounded-full border border-amber-300 bg-white px-2.5 py-1 font-mono text-[11px] font-medium text-amber-800">
          thread: {threadId.slice(0, 12)}
        </span>
      </div>

      <ol className="mt-4 space-y-2 rounded-xl border border-amber-200/80 bg-white p-4">
        {questions.map((question, index) => (
          <li key={question} className="flex gap-2.5 text-sm text-slate-800">
            <span className="font-semibold text-amber-700">{index + 1}.</span>
            <span>{question}</span>
          </li>
        ))}
      </ol>

      <form onSubmit={handleSubmit} className="mt-4 space-y-3">
        <div>
          <label
            htmlFor="clarification-answers-input"
            className="block text-xs font-semibold tracking-wide text-slate-700 uppercase"
          >
            Your Clarification
          </label>
          <textarea
            id="clarification-answers-input"
            rows={3}
            value={answers}
            onChange={(event) => setAnswers(event.target.value)}
            disabled={isLoading}
            placeholder="e.g., Senior Backend Software Engineer, Austin, hybrid"
            className="mt-1.5 w-full rounded-xl border border-amber-300 bg-white p-3 text-sm text-slate-900 placeholder:text-slate-400 focus:border-amber-500 focus:ring-2 focus:ring-amber-500/20 focus:outline-none disabled:cursor-not-allowed disabled:bg-slate-100"
          />
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3">
          <button
            type="button"
            disabled={isLoading}
            onClick={onReset}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 transition hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Start Over</span>
          </button>

          <button
            type="submit"
            disabled={isLoading || !answers.trim()}
            className="inline-flex items-center gap-2 rounded-xl bg-amber-400 px-5 py-2.5 text-sm font-semibold text-slate-950 shadow-sm transition enabled:hover:bg-amber-500 enabled:active:bg-amber-600 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-amber-500 disabled:cursor-not-allowed disabled:bg-amber-400 disabled:text-slate-950"
          >
            {isLoading ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                <span>Resuming scout...</span>
              </>
            ) : (
              <>
                <Send className="h-4 w-4" aria-hidden="true" />
                <span>Resume Scout</span>
              </>
            )}
          </button>
        </div>
      </form>
    </section>
  )
}

import { Loader2, Search, Sparkles } from 'lucide-react'
import type { FormEvent } from 'react'

interface RequestBarProps {
  query: string
  isLoading: boolean
  onQueryChange: (value: string) => void
  onSubmit: (promptText: string) => void
}

const EXAMPLE_PROMPTS: ReadonlyArray<{ label: string; tag: string }> = [
  { label: 'Data Analyst, Bangalore', tag: 'Direct run' },
  { label: 'Engineer, Texas', tag: 'HITL pause' },
  { label: 'Senior Backend Engineer, London, hybrid', tag: 'Direct run' },
]

export function RequestBar({
  query,
  isLoading,
  onQueryChange,
  onSubmit,
}: RequestBarProps) {
  function handleFormSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const trimmed = query.trim()
    if (!trimmed || isLoading) {
      return
    }
    onSubmit(trimmed)
  }

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
      <form onSubmit={handleFormSubmit} className="space-y-4">
        <div>
          <label
            htmlFor="scout-request-input"
            className="block text-sm font-semibold text-slate-800"
          >
            Hiring Request
          </label>
          <p className="mt-0.5 text-xs text-slate-500">
            Enter a role and location (plus optional seniority, work mode, or currency).
          </p>
        </div>

        <div className="flex flex-col gap-3 sm:flex-row">
          <div className="relative flex-1">
            <Search
              className="pointer-events-none absolute top-1/2 left-3.5 h-4 w-4 -translate-y-1/2 text-slate-400"
              aria-hidden="true"
            />
            <input
              id="scout-request-input"
              type="text"
              value={query}
              onChange={(event) => onQueryChange(event.target.value)}
              disabled={isLoading}
              placeholder="e.g., Data Analyst, Bangalore or Engineer, Texas"
              className="w-full rounded-xl border border-slate-300 bg-white py-2.5 pr-4 pl-10 text-sm text-slate-900 placeholder:text-slate-400 focus:border-amber-500 focus:ring-2 focus:ring-amber-500/20 focus:outline-none disabled:cursor-not-allowed disabled:bg-slate-100"
            />
          </div>

          <button
            type="submit"
            disabled={isLoading || !query.trim()}
            className="inline-flex items-center justify-center gap-2 rounded-xl bg-amber-400 px-5 py-2.5 text-sm font-semibold text-slate-950 shadow-sm transition enabled:hover:bg-amber-500 enabled:active:bg-amber-600 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-amber-500 disabled:cursor-not-allowed disabled:bg-amber-400 disabled:text-slate-950"
          >
            {isLoading ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                <span>Scouting market...</span>
              </>
            ) : (
              <>
                <Sparkles className="h-4 w-4" aria-hidden="true" />
                <span>Scout Market</span>
              </>
            )}
          </button>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <span className="text-xs font-medium text-slate-500">Try an example:</span>
          {EXAMPLE_PROMPTS.map((example) => (
            <button
              key={example.label}
              type="button"
              disabled={isLoading}
              onClick={() => {
                onQueryChange(example.label)
                onSubmit(example.label)
              }}
              className="inline-flex items-center gap-1.5 rounded-full border border-slate-200 bg-slate-50 px-3 py-1 text-xs font-medium text-slate-700 transition hover:border-amber-300 hover:bg-amber-50 hover:text-slate-900 disabled:cursor-not-allowed disabled:opacity-50"
            >
              <span>{example.label}</span>
              <span className="rounded bg-slate-200/80 px-1.5 py-0.5 text-[10px] font-semibold text-slate-600">
                {example.tag}
              </span>
            </button>
          ))}
        </div>
      </form>
    </section>
  )
}

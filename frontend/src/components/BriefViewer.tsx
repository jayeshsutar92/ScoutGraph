import {
  Briefcase,
  Check,
  ChevronDown,
  ChevronUp,
  Code2,
  Copy,
  Download,
  FileText,
  Layers,
  MapPin,
  RotateCcw,
  ShieldCheck,
} from 'lucide-react'
import { useState } from 'react'
import type {
  ConfidenceLevel,
  HiringOutlookStatus,
  MarketBrief,
  ScoutRunResponse,
} from '../types/scout'

interface BriefViewerProps {
  response: ScoutRunResponse
  onReset: () => void
}

type ViewMode = 'formatted' | 'markdown' | 'json'

const OUTLOOK_STYLES: Record<HiringOutlookStatus, string> = {
  Favourable: 'border-emerald-200 bg-emerald-50 text-emerald-800',
  Competitive: 'border-amber-200 bg-amber-50 text-amber-800',
  'Hard to fill': 'border-rose-200 bg-rose-50 text-rose-800',
}

const CONFIDENCE_STYLES: Record<ConfidenceLevel, string> = {
  High: 'border-emerald-200 bg-emerald-50 text-emerald-700',
  Medium: 'border-amber-200 bg-amber-50 text-amber-700',
  Low: 'border-slate-200 bg-slate-100 text-slate-700',
}

function buildFallbackMarkdown(brief: MarketBrief): string {
  const insightLines = brief.insights.map(
    (item) => `- **[${item.confidence} Confidence | ${item.posting_count} postings]** ${item.finding}`,
  )
  const noteLines = brief.run_notes.map((note) => `- ${note}`)
  return [
    '# Talent Market Scout Brief',
    '',
    '## Executive Summary',
    brief.summary,
    '',
    '## Key Market Insights',
    ...(insightLines.length ? insightLines : ['- No insights available.']),
    '',
    '## Hiring Recommendations',
    `- **Suggested Title:** ${brief.recommendations.suggested_title}`,
    `- **Salary Band:** ${brief.recommendations.salary_band}`,
    `- **Top Skills:** ${brief.recommendations.top_skills.join(', ') || 'None identified'}`,
    '',
    '## Hiring Outlook',
    `- **Status:** ${brief.hiring_outlook.status}`,
    `- **Reason:** ${brief.hiring_outlook.reason}`,
    '',
    '## Run Notes',
    ...(noteLines.length ? noteLines : ['- None recorded.']),
  ].join('\n')
}

export function BriefViewer({ response, onReset }: BriefViewerProps) {
  const [viewMode, setViewMode] = useState<ViewMode>('formatted')
  const [notesOpen, setNotesOpen] = useState(true)
  const [copied, setCopied] = useState(false)

  const brief = response.market_brief
  if (!brief) {
    return (
      <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <p className="text-sm text-slate-700">
          Run completed, but no structured brief payload was returned.
        </p>
        <button
          type="button"
          onClick={onReset}
          className="mt-4 inline-flex items-center gap-1.5 rounded-xl border border-slate-300 px-4 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
        >
          <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
          <span>New Search</span>
        </button>
      </section>
    )
  }

  const markdownText = response.market_brief_markdown ?? buildFallbackMarkdown(brief)
  const jsonText = JSON.stringify(brief, null, 2)
  const activeRawText = viewMode === 'json' ? jsonText : markdownText
  const combinedNotes = brief.run_notes.length > 0 ? brief.run_notes : response.run_notes

  async function handleCopy() {
    try {
      await navigator.clipboard.writeText(activeRawText)
      setCopied(true)
      window.setTimeout(() => setCopied(false), 1800)
    } catch {
      setCopied(false)
    }
  }

  function handleDownload() {
    const isJson = viewMode === 'json'
    const blob = new Blob([activeRawText], {
      type: isJson ? 'application/json;charset=utf-8' : 'text/markdown;charset=utf-8',
    })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = isJson ? 'market_brief.json' : 'market_brief.md'
    link.click()
    URL.revokeObjectURL(url)
  }

  return (
    <div className="space-y-5">
      {/* Header & Hiring Outlook */}
      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="space-y-2">
            <div className="flex flex-wrap items-center gap-2">
              {response.role && (
                <span className="inline-flex items-center gap-1.5 rounded-full bg-indigo-50 px-3 py-1 text-xs font-semibold text-indigo-700">
                  <Briefcase className="h-3.5 w-3.5" aria-hidden="true" />
                  {response.role}
                </span>
              )}
              {response.location && (
                <span className="inline-flex items-center gap-1.5 rounded-full bg-slate-100 px-3 py-1 text-xs font-medium text-slate-700">
                  <MapPin className="h-3.5 w-3.5" aria-hidden="true" />
                  {response.location}
                </span>
              )}
              <span className="inline-flex items-center gap-1.5 rounded-full bg-slate-100 px-3 py-1 text-xs font-medium text-slate-700">
                <Layers className="h-3.5 w-3.5" aria-hidden="true" />
                {response.deduped_postings_count} deduped postings
              </span>
            </div>

            <div className="flex flex-wrap items-center gap-2.5 pt-1">
              <span
                className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-semibold ${OUTLOOK_STYLES[brief.hiring_outlook.status]}`}
              >
                <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
                Hiring Outlook: {brief.hiring_outlook.status}
              </span>
              <p className="text-sm text-slate-700">{brief.hiring_outlook.reason}</p>
            </div>
          </div>

          <button
            type="button"
            onClick={onReset}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 transition hover:bg-slate-50"
          >
            <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
            <span>New Search</span>
          </button>
        </div>

        {/* View Toggle & Export Actions */}
        <div className="mt-5 flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 pt-4">
          <div
            role="tablist"
            aria-label="Brief display mode"
            className="inline-flex rounded-xl border border-slate-200 bg-slate-100 p-1"
          >
            <button
              type="button"
              role="tab"
              aria-selected={viewMode === 'formatted'}
              onClick={() => setViewMode('formatted')}
              className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                viewMode === 'formatted'
                  ? 'bg-white text-slate-900 shadow-xs'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              Formatted Brief
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={viewMode === 'markdown'}
              onClick={() => setViewMode('markdown')}
              className={`inline-flex items-center gap-1 rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                viewMode === 'markdown'
                  ? 'bg-white text-slate-900 shadow-xs'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              <FileText className="h-3.5 w-3.5" aria-hidden="true" />
              Markdown
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={viewMode === 'json'}
              onClick={() => setViewMode('json')}
              className={`inline-flex items-center gap-1 rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                viewMode === 'json'
                  ? 'bg-white text-slate-900 shadow-xs'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              <Code2 className="h-3.5 w-3.5" aria-hidden="true" />
              Raw JSON
            </button>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={handleCopy}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 transition hover:bg-slate-50"
            >
              {copied ? (
                <>
                  <Check className="h-3.5 w-3.5 text-emerald-600" aria-hidden="true" />
                  <span>Copied</span>
                </>
              ) : (
                <>
                  <Copy className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Copy {viewMode === 'json' ? 'JSON' : 'Markdown'}</span>
                </>
              )}
            </button>

            <button
              type="button"
              onClick={handleDownload}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 transition hover:bg-slate-50"
            >
              <Download className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Download {viewMode === 'json' ? '.json' : '.md'}</span>
            </button>
          </div>
        </div>
      </section>

      {viewMode === 'formatted' ? (
        <>
          {/* Summary + Recommendations */}
          <div className="grid gap-5 lg:grid-cols-5">
            <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-3 sm:p-6">
              <h2 className="text-sm font-semibold tracking-wide text-slate-500 uppercase">
                Executive Summary
              </h2>
              <p className="mt-3 text-sm leading-relaxed text-slate-800">{brief.summary}</p>
            </section>

            <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-2 sm:p-6">
              <h2 className="text-sm font-semibold tracking-wide text-slate-500 uppercase">
                JD Recommendations
              </h2>
              <dl className="mt-3 space-y-3 text-sm">
                <div>
                  <dt className="text-xs font-medium text-slate-500">Suggested Title</dt>
                  <dd className="mt-0.5 font-semibold text-slate-900">
                    {brief.recommendations.suggested_title}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs font-medium text-slate-500">Normalized Salary Band</dt>
                  <dd className="mt-0.5 font-semibold text-slate-900">
                    {brief.recommendations.salary_band}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs font-medium text-slate-500">Top Deduplicated Skills</dt>
                  <dd className="mt-1.5 flex flex-wrap gap-1.5">
                    {brief.recommendations.top_skills.length > 0 ? (
                      brief.recommendations.top_skills.map((skill) => (
                        <span
                          key={skill}
                          className="rounded-md border border-indigo-100 bg-indigo-50/70 px-2 py-0.5 text-xs font-medium text-indigo-800"
                        >
                          {skill}
                        </span>
                      ))
                    ) : (
                      <span className="text-xs text-slate-500">No skills detected</span>
                    )}
                  </dd>
                </div>
              </dl>
            </section>
          </div>

          {/* Confidence-Tagged Insights */}
          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
            <h2 className="text-sm font-semibold tracking-wide text-slate-500 uppercase">
              Confidence-Tagged Insights
            </h2>
            <ul className="mt-4 space-y-3">
              {brief.insights.map((insight, idx) => (
                <li
                  key={`${idx}-${insight.finding.slice(0, 24)}`}
                  className="flex flex-col justify-between gap-3 rounded-xl border border-slate-200 bg-slate-50/60 p-4 sm:flex-row sm:items-center"
                >
                  <p className="text-sm text-slate-800">{insight.finding}</p>
                  <div className="flex shrink-0 items-center gap-2">
                    <span
                      className={`rounded-full border px-2.5 py-0.5 text-xs font-semibold ${CONFIDENCE_STYLES[insight.confidence]}`}
                    >
                      {insight.confidence}
                    </span>
                    <span className="rounded-full border border-slate-200 bg-white px-2.5 py-0.5 text-xs font-medium text-slate-600">
                      Based on {insight.posting_count} postings
                    </span>
                  </div>
                </li>
              ))}
            </ul>
          </section>

          {/* Run Notes Accordion */}
          <section className="rounded-2xl border border-slate-200 bg-white shadow-sm">
            <button
              type="button"
              onClick={() => setNotesOpen((prev) => !prev)}
              aria-expanded={notesOpen}
              className="flex w-full items-center justify-between px-5 py-4 text-left sm:px-6"
            >
              <div>
                <h2 className="text-sm font-semibold tracking-wide text-slate-500 uppercase">
                  Run Notes & Audit Trail
                </h2>
                <p className="mt-0.5 text-xs text-slate-500">
                  {combinedNotes.length} recorded note(s) · thread {response.thread_id}
                </p>
              </div>
              {notesOpen ? (
                <ChevronUp className="h-4 w-4 text-slate-500" aria-hidden="true" />
              ) : (
                <ChevronDown className="h-4 w-4 text-slate-500" aria-hidden="true" />
              )}
            </button>

            {notesOpen && (
              <ul className="space-y-2 border-t border-slate-100 px-5 py-4 text-xs text-slate-700 sm:px-6">
                {combinedNotes.map((note, idx) => (
                  <li key={`${idx}-${note.slice(0, 24)}`} className="flex gap-2">
                    <span className="text-slate-400">•</span>
                    <span>{note}</span>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </>
      ) : (
        <section className="rounded-2xl border border-slate-200 bg-slate-900 p-5 shadow-sm sm:p-6">
          <pre className="max-h-[540px] overflow-auto font-mono text-xs leading-relaxed text-slate-100">
            <code>{activeRawText}</code>
          </pre>
        </section>
      )}
    </div>
  )
}

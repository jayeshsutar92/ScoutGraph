# Skill: Frontend Quality & UI

## Purpose

Build minimal, strictly typed React + TypeScript + Tailwind CSS UI components in `frontend/src/` for submitting scout requests, handling LangGraph HITL pause/resume clarifying questions, and viewing `MarketBrief` outputs in both structured UI/Markdown and raw JSON—while maintaining zero ESLint and TypeScript build errors.

## Trigger

Use this skill when creating or editing:
- API client types and fetch helpers in `frontend/src/`
- Prompt intake form and HITL clarifying-question flow
- Market Brief viewer (cards, confidence badges, Markdown/JSON toggle, `run_notes` drawer)
- Running frontend verification (`npm run lint`, `npm run build`)

## Step-by-Step Procedure

1. **Mirror backend contracts with strict TypeScript types**:
   - Define interfaces matching `MarketBrief`, `MarketInsight`, `HiringRecommendation`, `HiringOutlook`, and HITL state (`status: "completed" | "needs_clarification"`, `thread_id`, `questions`, `brief`).
   - **Never use `any`** or `@ts-ignore`; type all API payloads, form events, and error states explicitly.

2. **Build focused, accessible components**:
   - **Intake panel**: Single query input + example preset chips (e.g., `"Data Analyst, Bangalore"`, `"Engineer, Texas"`), loading state, and clear error banner for network/API failures.
   - **HITL Clarify panel**: Appears when backend returns `needs_clarification`; displays the `1–3` clarifying questions with text inputs and submits `thread_id` + answers to the resume endpoint.
   - **Brief renderer**: Displays `summary`, `hiring_outlook` status pill + reason, `recommendations` (`suggested_title`, `salary_band`, `top_skills`), `insights` with `High`/`Medium`/`Low` confidence badges and `posting_count`, collapsible `run_notes`, and a clean **Formatted / Raw JSON** toggle plus copy/download Markdown option.

3. **Verify zero errors before finishing**:
   - Run `npm run lint` inside `frontend/` — fix every ESLint/hook issue properly (**no `eslint-disable` workarounds**).
   - Run `npm run build` (`tsc -b && vite build`) inside `frontend/` — confirm zero TypeScript or Vite bundling errors.
   - Do **not** launch Chrome or a browser unless the user explicitly asks.

## Verification Checklist

- [ ] Zero `any` types and zero `eslint-disable` comments in `frontend/src/`.
- [ ] HITL clarify state renders 1–3 questions and resumes seamlessly via `thread_id`.
- [ ] Both structured brief view and raw JSON/Markdown view render cleanly with Tailwind CSS.
- [ ] `npm run lint` exits `0` with zero warnings/errors.
- [ ] `npm run build` exits `0` cleanly.

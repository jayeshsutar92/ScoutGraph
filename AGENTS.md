# AGENTS.md — Talent Market Scout Agent

Welcome to the **Talent Market Scout Agent** repository.

## Mandatory Session Startup

At the start of **every** session, before inspecting source files or making any edits, read:

1. [`PROJECT_STATE.md`](./PROJECT_STATE.md) — Current execution phase, stack, architecture decisions, and 3-day milestone checklist.
2. [`.agents/instructions.md`](./.agents/instructions.md) — Central operating manual, workspace scope (`frontend/` & `backend/`), and prohibited actions.
3. [`.agents/rules/`](./.agents/rules/) — Project-wide guardrails covering LangGraph architecture, deterministic grounding, structured outputs, code quality, security/hygiene, and Git conventions.
4. Applicable [`.skills/*/SKILL.md`](./.skills/) runbooks for your task (`langgraph-node-builder`, `jobs-api-and-dedupe`, `compensation-and-skill-normalizer`, `brief-and-confidence-grader`, `frontend-quality-and-ui`, `git-and-deliverables`).

## Quick Reminders

- Keep all sweeps scoped to `frontend/src/` and `backend/app/`—never scan `node_modules/`, `.venv/`, `dist/`, `.git/`, or `.env`.
- Do not open a browser or run `git commit` / `git push` unless explicitly requested by the user.
- Never hardcode secrets or commit `.env` or `Joveo_Talent_Agent_Assessment.pdf`.

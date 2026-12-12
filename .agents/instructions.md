# Talent Market Scout Agent — Operating Manual

This repository implements the **Talent Market Scout Agent**, a grounded talent market intelligence assistant built with LangGraph, FastAPI, Pydantic, and React + TypeScript.

## Session Startup Protocol

Before reading application code, editing files, or running commands, every coding agent **must** consult:

1. `PROJECT_STATE.md` (root) — Current milestone status, architecture decisions, and active next steps.
2. `.agents/instructions.md` (this file) — Workspace scope, navigation limits, and execution rules.
3. `.agents/rules/*.md` — Non-negotiable project-wide engineering, grounding, security, and Git guardrails.
4. `.skills/<skill-name>/SKILL.md` — The specific step-by-step runbook matching your current task.

## Workspace Scope & Navigation

Stay strictly within the active project directories:

- **`frontend/`** — Client UI built with **React, TypeScript, Vite, and Tailwind CSS** (`frontend/src/`, `frontend/package.json`, `frontend/eslint.config.js`, `frontend/tsconfig*.json`).
- **`backend/`** — Server & agent runtime built with **Python, FastAPI, LangGraph, LangChain, Pydantic v2, and the Adzuna Jobs API** (`backend/app/` including `agent/`, `api/`, `core/`, `schemas/`, `main.py`, plus `backend/samples/` and `backend/tests/`).
- **Governance & Docs (root)** — `AGENTS.md`, `PROJECT_STATE.md`, `README.md`, `.agents/`, and `.skills/`.

### Prohibited Operations

- **No broad recursive directory sweeps**: Never recursively scan or dump `node_modules/`, `.venv/`, `dist/`, `.git/`, or `.env` files. Target specific files or shallow module folders (`frontend/src/`, `backend/app/`) directly.
- **No unrequested browser launches**: Do **not** open Chrome or any external browser unless the user explicitly asks to inspect or test the live UI in a browser.
- **No unauthorized commits or pushes**: Never run `git commit` or `git push` unless explicitly instructed by the user.
- **No secret exposure**: Never print, log, or copy secrets from `backend/app/.env` or any `.env` file.

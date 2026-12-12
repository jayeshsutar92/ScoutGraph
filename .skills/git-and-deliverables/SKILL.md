# Skill: Git & Deliverables

## Purpose

Ensure clean repository hygiene, enforce the local Git identity and Conventional Commits standard, and generate reproducible Day 3 deliverables (`backend/samples/`, root `README.md`, and the 1-page architecture & failure-mode write-up).

## Trigger

Use this skill when:
- Preparing or running commits (only when explicitly instructed by the user)
- Generating or refreshing Day 3 sample outputs (`"Data Analyst, Bangalore"` and `"Engineer, Texas"`)
- Updating root `README.md` or architecture documentation

## Step-by-Step Procedure

1. **Verify Git identity & hygiene (only commit when explicitly asked)**:
   - Check local Git config and set if needed:
     ```powershell
     git config user.name "Jay"
     git config user.email "jayeshsutar312@gmail.com"
     ```
   - Run `git status` and inspect every untracked/modified path.
   - Confirm **none** of the following are staged or tracked: `.env`, `backend/.env`, `backend/app/.env`, `ADZUNA_*` or LLM keys, `.venv/`, `node_modules/`, `dist/`, or `Joveo_Talent_Agent_Assessment.pdf`.
   - Use strict Conventional Commits (`feat:`, `fix:`, `refactor:`, `test:`, `docs:`, `chore:`) and never force-push.
   - **No Phase Numbers in Commit Messages:** Describe the actual feature, fix, refactor, or documentation change implemented (e.g., `feat(graph): add LangGraph StateGraph, HITL interrupt pause, and Adzuna tool`); never mention `"Phase 1"`, `"Phase 2"`, or `"implemented phase one"`.

2. **Generate reproducible Day 3 sample runs (`backend/samples/`)**:
   - Run the agent end-to-end (or via reproducible sample runner script) for:
     1. `"Data Analyst, Bangalore"` (clear request → skips HITL pause → produces JSON + Markdown brief).
     2. `"Engineer, Texas"` (ambiguous request → triggers HITL `interrupt()` with 1–3 clarifying questions → resumes via `Command(resume=...)` → produces JSON + Markdown brief).
   - Save both JSON and Markdown artifacts under `backend/samples/` with sanitized outputs (zero API keys or raw secrets).

3. **Finalize `README.md` & 1-page Architecture / Failure-Mode Write-up**:
   - Document local setup (`backend/` Python venv + `.env.example`, `frontend/` Vite + Node), API endpoints, test commands, and sample flows in root `README.md`.
   - Include a concise 1-page architecture & failure-mode write-up covering: `StateGraph` + HITL `interrupt()` design, deterministic Python grounding vs. LLM synthesis, confidence thresholds, and failure-mode mitigations (`429`/timeouts, empty results, missing salaries, vague follow-ups, `>200` posting batching).

## Verification Checklist

- [ ] `git config user.name` is `Jay` and `git config user.email` is `jayeshsutar312@gmail.com`.
- [ ] `git status` shows zero secrets, `.env` files, build artifacts, or `Joveo_Talent_Agent_Assessment.pdf`.
- [ ] `backend/samples/` contains reproducible JSON + Markdown briefs for `"Data Analyst, Bangalore"` and `"Engineer, Texas"`.
- [ ] Root `README.md` and 1-page architecture/failure-mode write-up match actual implemented behavior and commands.
- [ ] Commit messages follow Conventional Commits with zero phase-number wording (executed only upon explicit user request).

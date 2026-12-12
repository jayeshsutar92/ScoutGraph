# Rule 04: Frontend Quality & Code Standards

## 1. Frontend (`frontend/`)

- Enforce **strict TypeScript** matching `tsconfig.app.json` / `tsconfig.json`:
  - **No `any`** types anywhere in `frontend/src/`. Use explicit interfaces/types mirroring the backend `MarketBrief` and HITL API contracts.
  - **No `eslint-disable` workarounds** to silence lint or hook rules.
- Keep components minimal, accessible, and single-purpose with Tailwind CSS styling.
- Every frontend change must pass both `npm run lint` (zero errors, zero warnings) and `npm run build` (`tsc -b && vite build`).

## 2. Backend (`backend/`)

- Write clean, modular, type-hinted Python 3.11+ code across `backend/app/agent/`, `backend/app/api/`, `backend/app/core/`, and `backend/app/schemas/`.
- Keep functions small and single-purpose with shallow nesting and explicit Pydantic v2 models at API and tool boundaries.
- Separate deterministic math/normalization (`core/` or `agent/` helpers) from LLM calls and FastAPI route handlers.

## 3. Verification Integrity

- **Never invent test parameters or fabricate verification results.**
- Only report tests, builds, or lint runs as passing if you executed them after your final edit and observed all reported checks succeed.
- Clearly state the scope of mocked vs. live API tests when reporting verification output.

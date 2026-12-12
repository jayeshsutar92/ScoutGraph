# Rule 06: Git Identity & Commit Conventions

## 1. Repository-Local Git Identity

All commits in this repository must use the local Git identity:

- `user.name`: `Jay`
- `user.email`: `jayeshsutar312@gmail.com`

Before creating any commit (only when explicitly instructed by the user), verify and configure the repository-local identity if needed:

```powershell
git config user.name "Jay"
git config user.email "jayeshsutar312@gmail.com"
```

## 2. Strict Conventional Commits

Every commit message must follow the Conventional Commits format (`<type>(<optional-scope>): <concise summary>`):

- `feat:` — New capability, node, endpoint, or UI component.
- `fix:` — Bug fix, edge-case handling, or error recovery improvement.
- `refactor:` — Structural improvement without changing external behavior.
- `test:` — Adding or updating unit/integration tests.
- `docs:` — Documentation, `README.md`, `PROJECT_STATE.md`, `.agents/`, `.skills/`, or sample briefs.
- `chore:` — Tooling, dependency, config, or hygiene updates.

### No Phase Numbers in Commit Messages

- Commit messages must describe the actual feature, fix, refactor, or documentation change implemented (e.g., `feat(graph): add LangGraph StateGraph, HITL interrupt pause, and Adzuna tool`).
- **Never** mention phase numbers or wording such as `"Phase 1"`, `"Phase 2"`, or `"implemented phase one"` in commit messages.

## 3. Safe Staging & Push Discipline

- Always inspect `git status` and `git diff` before staging files.
- Never stage `.env`, `.venv/`, `node_modules/`, `dist/`, or `Joveo_Talent_Agent_Assessment.pdf`.
- Never run `git push --force` or rewrite published history.
- **Do not commit or push unless the user explicitly asks to commit or push.**

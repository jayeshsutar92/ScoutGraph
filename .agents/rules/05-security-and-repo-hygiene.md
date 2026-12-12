# Rule 05: Security, API Compliance & Repository Hygiene

## 1. Secrets & Confidential Files

- **Never hardcode secrets** (API keys, app IDs, tokens, or credentials) in Python, TypeScript, config files, tests, or documentation.
- **Never commit or expose `.env` files** (including `backend/app/.env` or root `.env`), `ADZUNA_APP_ID`, `ADZUNA_APP_KEY`, `GOOGLE_API_KEY`, `GROQ_API_KEY`, or any LLM provider keys.
- **Never commit `Joveo_Talent_Agent_Assessment.pdf`** or any confidential assessment prompt/source PDF to the repository.
- Always maintain sanitized `.env.example` files listing required environment variable names with empty or placeholder values only.

## 2. Official API Usage Only

- Fetch live job market data **only** through official, documented public job APIs (e.g., **Adzuna Jobs API**) bound as a LangChain `@tool`.
- **No unauthorized web scraping** (no Playwright/Selenium/BeautifulSoup scraping of job boards, LinkedIn, Indeed, Glassdoor, etc.).
- **No off-the-shelf labour-market analytics APIs** (do not delegate core market intelligence to third-party salary/talent analytics platforms).

## 3. Repo Cleanliness

- Ensure `.gitignore` covers `.env`, `.venv/`, `node_modules/`, `dist/`, `__pycache__/`, `.pytest_cache/`, and `*.pdf` (or verify confidential PDFs are absent before staging).
- Do not leave temporary debug scripts or raw API dump artifacts inside tracked source folders.

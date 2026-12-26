# Twiggy Genie

**A natural-language food ordering agent, built for the Twiggy hackathon.** Genie searches a seeded catalogue across six Indian cities, applies dietary and price constraints, manages carts, requests confirmation and simulates delivery. It is not a live restaurant marketplace and does not collect payments.

## Stack

- React, Vite, Tailwind CSS, Markdown responses and streaming chat
- FastAPI REST API and authenticated FastMCP Streamable HTTP server
- LangGraph agent with configurable Groq or Gemini model
- Supabase Auth, PostgreSQL, private chat history and transactional commerce RPCs

## 1. Upgrade your existing setup

If you already ran both SQL migrations and have a working catalogue, **do not reset or reseed Supabase**. Stop the old backend and frontend, keep your old folder and private `backend/.env`, and extract this archive into a new folder. Copy your private `.env` into the new `backend/` directory; use `.env.example` to check variable names. Never commit real API keys, tokens or SMTP credentials.

For a fresh database only, follow the SQL instructions below.

## 2. Configure environment

Copy `backend/.env.example` to `backend/.env` and supply your Supabase URL, server-only secret/service-role key and public publishable/anon key. Choose one model provider:

| Variable | Groq | Gemini |
|---|---|---|
| LLM_PROVIDER | groq | gemini |
| GROQ_API_KEY | your Groq key | not needed |
| GROQ_MODEL | openai/gpt-oss-120b (or enabled model) | not needed |
| GOOGLE_API_KEY | not needed | your Google AI API key |
| GEMINI_MODEL | not needed | exact tool-capable model ID available for your key |

Model availability and quotas depend on the provider account. Keep the API keys server-side. Restart the backend after changing environment settings.

For normal login, enable Supabase Email and Confirm email, and configure the signup and magic-link email templates to deliver the OTP (`{{ .Token }}`). Configure custom SMTP if needed for reliable email delivery. The mailbox code is required before ordinary sign-in, even for older automatically confirmed accounts. The backend creates a missing profile on verified login without overwriting an existing profile.

Local development: leave `SESSION_COOKIE_SECURE=false`. Public HTTPS deployment: set it to `true`. Keep the frontend and API on the same origin for refresh cookies.

## 3. Run locally (Windows PowerShell)

Install Python 3.12 and Node.js 22. From the extracted project root, open two terminals.

**Terminal 1 — backend:**

```powershell
cd backend
py -3.12 -m venv .venv312
.\.venv312\Scripts\python.exe -m pip install -r ..\requirements.txt
.\.venv312\Scripts\python.exe -m uvicorn app.main:app --reload
```

If you already created a working Python 3.12 environment in this folder, skip its creation. The explicit interpreter path avoids accidentally using Python 3.10.

- Backend: http://127.0.0.1:8000
- Swagger: http://127.0.0.1:8000/docs
- Database health: http://127.0.0.1:8000/health
- MCP: http://127.0.0.1:8000/mcp (starts with FastAPI; no separate server)

**Terminal 2 — frontend:**

```powershell
cd frontend
npm ci
npm run dev
```

Open http://localhost:5173. Create an account, verify the email and sign in. Select a supported city for catalogue searches; enter the street address at checkout. Supported cities: Bengaluru, Chennai, Delhi, Hyderabad, Mumbai and Pune. A price such as "desserts under ₹200" filters individual items, not the entire cart unless an explicit total budget applies. ETA is simulated and approximate, especially without precise delivery coordinates.

## 4. Database setup (fresh project only)

In Supabase SQL Editor, run these files separately, in this order:

1. `backend/sql/UPGRADE.sql` — tables, RLS, versioned RPCs and chat history.
2. `backend/sql/BUDGET_AUTH_UPDATE.sql` — optional profile budget and updated cart/order rules.
3. All eight scripts in `backend/sql/seed/`, starting with 01 and ending with 08.
4. `backend/sql/VERIFY.sql` — inspect counts and function coverage.

Do not run the obsolete legacy SQL alongside these versioned migrations. On a partially migrated database, back up first and inspect schema differences. The budget migration resets old default limits for non-evaluation users and invalidates active previews; it is not a routine startup step.

## 5. MCP and API

MCP transport: Streamable HTTP. Attach the user's access JWT in the header:

```http
Authorization: Bearer YOUR_ACCESS_TOKEN
```

Do not add quotation marks or expose tokens in screenshots. For judge/testing only, `POST /api/eval/token` accepts a JSON profile, for example:

```json
{"city":"Delhi","diet":"veg","allergens":["peanut"],"budget":500}
```

This creates a synthetic test account, not a real email signup. `EVAL_ENABLED` and `EVAL_MAX_PER_MINUTE` control test-account creation. Keep the endpoint available only while judging/testing, preferably behind a gateway rate limit. Disable it after judging.

| MCP tool | Purpose |
|---|---|
| search_restaurants | Find suitable restaurants |
| get_menu | Fetch matching dishes |
| add_to_cart | Add a known dish and quantity |
| view_cart | Read the user's current cart |
| preview_order | Produce an expiring confirmation ID |
| place_order | Finalize an approved preview |
| track_order | Read owned order status |
| cancel_order | Cancel an eligible owned order |

For orders over ₹2,000, a second explicit approval is required. External clients use the authenticated `POST /api/orders/approve-high-value` endpoint before placement; Genie handles that extra confirmation in chat. Never call placement automatically without human approval. See Swagger for REST request/response schemas.

## 6. Testing and evaluation

**Backend unit and mock-contract tests** (from `backend/`):

```powershell
.\.venv312\Scripts\python.exe -m pip install -r ..\requirements-dev.txt
.\.venv312\Scripts\python.exe -m pytest -v
```

**Live MCP regression tests** (backend running, your test Supabase, evaluation endpoint enabled):

```powershell
.\.venv312\Scripts\python.exe live_mcp_test.py
.\.venv312\Scripts\python.exe advanced_mcp_test.py
```

Advanced confirmation expiry takes at least 301 seconds. These scripts create synthetic users/orders and make real database requests; run only on a development/judging database.

**Frontend:** from `frontend/`, run `npm test` and `npm run build`.

**Isolated SQL integration:** from `tests/`, run `npm ci` and `npm test`. This uses PGlite with fixtures, not the cloud database. The optional browser smoke test uses a mocked API; start the frontend then run `npx playwright install chromium` and `npm run test:browser` in `tests/`.

**End-to-end intent evaluation** (from `backend/`, with backend running in a separate terminal):

```powershell
.\.venv312\Scripts\python.exe ..\evals\run_evals.py --limit 5 --out ..\evals\smoke-local.json
.\.venv312\Scripts\python.exe ..\evals\run_evals.py --limit 25 --out ..\evals\final-local.json
```

Use the same intents, profile fixtures and database for model comparisons. The runner accepts 1–40 intents and flags qualitative outcomes for review. It reports heuristic success, latency, observed constraint violations, calls and optional estimated token cost. Use both pricing flags only if you know the applicable model's actual prices. Provider limits may interrupt the run, and retries do not guarantee successful requests.

### Previous evaluation evidence

The original 25-intent snapshots are preserved in `evals/results/`. These are historical user-run results, not newly measured scores.

| Metric | Groq baseline | Gemini final |
|---|---:|---:|
| Recorded heuristic passes | 9/25 (36%) | 15/25 (60%) |
| HTTP-completed intents | 22/25 | 19/25 |
| Manual review flagged | 12 | 16 |
| Detected constraint violation tasks | 0 | 0 |
| Mean latency, completed responses | 23.38 s | 19.79 s |
| Mean tool calls, completed responses | 1.05 | 3.16 |
| Estimated cost | Not measured | Not measured |

The older scorer incorrectly allowed some service-failure replies to count as passes. A retrospective rejection of six such Groq passes leaves 3/25 (12%); this is not a new live run or a complete manual review. Gemini's 60% remains a historical heuristic number, not proof of 60% order completion. See [release audit](RELEASE_NOTES.md) for the distinction between testing and deployment readiness.

## 7. Deployment preparation

The included Dockerfile builds React and serves it, REST and MCP from the same FastAPI service. From the project root:

```powershell
docker build -t twiggy-genie .
docker run --rm -p 8000:8000 --env-file backend/.env -e SESSION_COOKIE_SECURE=false twiggy-genie
```

For a public host, configure server-side environment variables in the hosting dashboard, HTTPS and a single worker. Set `SESSION_COOKIE_SECURE=true`, avoid overriding `MCP_SERVER_URL` unless necessary, and allow the service's assigned PORT. Configure Supabase Auth Site URL for the deployed site. Use `/health` for health checks; verify authenticated MCP at the public `/mcp` URL and ensure streaming is not buffered by the proxy. No actual deployment has been performed.

Before submission, verify signup, token refresh, order placement and the public MCP endpoint with real credentials. Keep an eye on quotas. Do not describe simulated payments/delivery as real. See [architecture](ARCHITECTURE.md).

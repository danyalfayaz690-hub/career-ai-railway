# AI Career Counselling Assistant

**Open-Access Career Guidance Platform** — designed for the *University of Technology Nowshera Student Guidance Portal* and built to help **anyone** make informed educational and career decisions.

- **Verified Students Only:** Access is limited to students on the University of Technology Nowshera student list. Students register, sign in, and then use the AI Career Counselling Agent.
- **Private Accounts:** Each student has a private profile, profile picture, and conversation history. Students can see only their own data.
- **Privacy:** Conversations are saved to the student's account in the local database. Each message is also forwarded to the third-party AI provider you configure (Groq, Gemini, OpenAI…) to generate a reply, and that provider's own data policy applies. The UI tells students this.
- **Verified Reference Support:** Drop approved guides or university PDFs into `documents/` and relevant excerpts are supplied to the AI automatically (parsed once and cached; re-read when a file changes) Deployed via Railway.

---

## Project Structure

```text
University-Student-Portal/
├── frontend/            # React 19 + TypeScript + Tailwind CSS 4 (Vite)
│   └── src/
│       ├── components/  # Sidebar, ChatInterface, Composer, MessageContent (safe markdown renderer), Modal, HelpDialog, ResumeReviewPanel
│       ├── hooks/       # useChat (conversation state + backend calls)
│       ├── content.ts   # Guidance topics and suggested questions
│       ├── api.ts       # Backend calls + friendly error handling
│       ├── config.ts    # API base URL & limits
│       └── App.tsx
├── backend/             # Python FastAPI
│   ├── main.py          # App setup, CORS, security headers
│   ├── routes.py        # /api/career/* endpoints, rate limiting, daily cap
│   ├── career_agent.py  # System prompt, document lookup (cached), LLM call
│   ├── tests/           # pytest suite
│   └── requirements*.txt
├── database/            # Reserved for future portal modules (unused)
├── documents/           # Verified guides / PDFs used as reference
├── .env.example
├── docker-compose.yml
└── .github/workflows/ci.yml
```

---

## Quick Start

### 1. Create your `.env`
```bash
cp .env.example .env            # Windows PowerShell: Copy-Item .env.example .env
```
Replace `your_groq_api_key_here` with a real key (Groq, Gemini, OpenAI) or use local Ollama (see the file).

### 2. Backend (Terminal 1)
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate       # Windows: .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn main:app --reload --port 8000
```
Open `http://localhost:8000/docs` to verify.

> **Production:** run `uvicorn main:app --host 0.0.0.0 --port 8000 --no-proxy-headers` (the Docker image already does). Uvicorn's own proxy-header handling is disabled so that client IPs are resolved only by the `TRUSTED_PROXY_COUNT` setting below.

### 3. Frontend (Terminal 2)
```bash
cd frontend
npm install
npm run dev
```
Open **http://localhost:5173**.

---

## Docker

```bash
docker compose up --build
```
- Website: `http://localhost:5173` (static build served by nginx)
- API docs: `http://localhost:8000/docs`

`VITE_API_URL` is baked into the frontend at **build** time and must be the address your *browser* uses to reach the backend. Re-run `docker compose up --build` after changing it.

---

## Tests & Checks

```bash
cd backend && pip install -r requirements-dev.txt && python -m pytest -q
cd frontend && npm ci && npm run build      # type-checks, then builds
```

---

## Deploying publicly — read this

| Setting | Why it matters |
| :--- | :--- |
| `TRUSTED_PROXY_COUNT` | Default `0` ignores `X-Forwarded-For`, so visitors cannot fake their IP to dodge the 20 requests/min limit. If you run behind your own reverse proxy / load balancer, set it to the number of proxies (usually `1`); otherwise every visitor shares the proxy's IP. |
| `DAILY_REQUEST_CAP` | Global cap on chat requests per UTC day so a flood can't exhaust your LLM quota. |
| `ENABLE_API_DOCS=false` | Hides `/docs`, `/redoc`, `/openapi.json`. |
| `ALLOWED_ORIGINS` | Set to your real site URL(s), with HTTPS. |
| `VITE_API_URL` | Your public API URL (build-time). |

Serve both services over HTTPS (e.g. Caddy/nginx/cloud load balancer).

## Adding Verified Documents
Place `.pdf`, `.md`, or `.txt` files in `documents/` (subfolders are fine). When a question matches, excerpts are passed to the model along with the file path.

> **Accuracy:** the assistant is *instructed* never to invent admission cutoffs, fees, or deadlines, but no prompt can guarantee this for an LLM. Visitors are told to confirm official details with the relevant university.

## Known limitations
- The rate limiter and daily cap are **in memory, per process**: they reset on restart and aren't shared between multiple workers/containers (use a shared store such as Redis if you scale out).
- Conversation history is sent by the browser on each request, so a determined user can forge earlier turns. The system prompt restricts scope, but treat the endpoint as untrusted input.
- Replies are not streamed; long answers appear all at once.
- If you add protected admin features, mount them under separate authenticated `/api/admin` routes.

## Branding

The interface uses the University of Technology Nowshera crest (`frontend/public/uot-logo.png`) as its colour source.
Brand tokens (green `#009038`, gold `#F0B018`, steel `#A8A8A8`, charcoal `#282828`) and the shared gradients live in
`frontend/src/styles/index.css`; headings use Bitter and body text uses Source Sans 3 (loaded from Google Fonts in `index.html`).

---

## Voice input and Live Jobs

**Voice input.** The microphone button beside the chat box turns speech into text in the message box, so students can review and edit it before sending. Choose English or Urdu from the small menu next to it. Speech recognition is the browser's Web Speech API, available in Chrome and Edge. Firefox has no support, so the button is hidden there and typing still works. The browser's speech service converts the audio (Google in Chrome, Microsoft in Edge). This app does not record or store audio. The browser asks for microphone permission only when the student presses the button.

**Live Jobs.** The Opportunities tab shows a job search engine. Listings come from two kinds of source:

- **Official job APIs:** Remotive (no key, remote jobs), Adzuna (free key), and Jooble (key on request).
- **Scraped job boards:** Rozee.pk and BrightSpyre are read from their own search results pages
  (JSON-LD first, then card markup, with a fallback URL when the site moves); Mustakbil is read from
  its public RSS feed and keyword-matched on our side (its listing pages challenge datacenter IPs).
  No key is needed; each board can be switched off with the `JOB_SOURCE_*_ENABLED` flags in
  `.env.example`. Records without a working https apply link are dropped rather than guessed.

**Search features.** Filters (employment type, work mode, entry-level, salary range, posted-within),
sorting (newest/oldest), server-side pagination, and per-student **saved searches** (up to 20, stored in
the student database). Salary filters only match listings where the source states a salary; date filters
drop listings with unknown dates — nothing is guessed to fit a filter.

Each listing shows its source and the time it was fetched. Apply links open the original posting.
Platforms that are not read at all (PaperPk.com, LinkedIn, Indeed, Glassdoor, Bayt — plus the boards
above as a fallback) also appear as links to their own search pages. No listing is ever invented, and
missing details show as "Not specified". Only logged-in students can search. Results are cached in
memory (`JOB_CACHE_TTL_SECONDS`), each student is limited to 30 searches a minute, and saved-search
writes are limited to 40 a minute.

Setup: add the optional keys listed under "Live Jobs" in `.env.example`, then restart the backend. The
HTML parsers for the scraped boards are defensive but were written without live access to those sites —
check them against the real pages before launch (see `backend/job_sources.py`,
`parse_job_board_html`). The same applies to the link formats in `LINK_PLATFORMS`.

## Deployment

- Local Docker run: `cp .env.example .env`, fill in the values, then `docker compose up --build`.
- Railway (step by step): see **[DEPLOY_RAILWAY.md](DEPLOY_RAILWAY.md)**.
- Student registration is roster-only by default. See `OPEN_REGISTRATION` in `.env.example`.

# AI-Powered B2B Local Lead Intelligence Platform

[**Placement and demo guide**](docs/PLACEMENT_GUIDE.md)

> **Phase 1 — Foundation Ready**

An AI-powered platform for discovering, profiling, and qualifying local B2B leads targeting Indian businesses. Built with FastAPI, Next.js, Supabase, and Redis/RQ.

---

## Prerequisites

| Tool | Minimum Version | Notes |
|------|----------------|-------|
| Python | 3.11+ | Use `python --version` to check |
| Node.js | 18 LTS+ | Use `node --version` to check |
| Docker Desktop | Latest | Used to run Redis 7 locally |
| Git | Any | For version control |

---

## 1. Clone & Environment Setup

```bash
git clone <repo-url>
cd B2B_Discovery_Agent
```

### Backend environment
```bash
cd backend
cp .env.example .env
# Edit .env and fill in your Supabase credentials and API keys
```

### Frontend environment
```bash
cd frontend
cp .env.local.example .env.local
# Edit .env.local and fill in your Supabase public keys
```

---

## 2. Start Redis (Docker)

```bash
docker run -d --name b2b-redis -p 6379:6379 redis:7
```

Verify Redis is running:
```bash
docker ps
# Should show b2b-redis container running
```

To stop/start later:
```bash
docker stop b2b-redis
docker start b2b-redis
```

---

## 3. Backend Setup

```bash
cd backend

# Create and activate virtual environment
python -m venv .venv

# Windows (PowerShell)
.venv\Scripts\Activate.ps1

# macOS/Linux
source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

### Start the backend server
```bash
cd backend
uvicorn main:app --reload
```

The API will be available at:
- **API Base**: http://localhost:8000/api/v1
- **Health Check**: http://localhost:8000/api/v1/health
- **Swagger UI**: http://localhost:8000/docs
- **ReDoc**: http://localhost:8000/redoc

---

## 4. Frontend Setup

```bash
cd frontend
npm install
npm run dev
```

The frontend will be available at: http://localhost:3000

---

## 5. Start the RQ Worker

Open a **separate terminal**, activate the backend virtual environment, then run:

```bash
cd backend
.venv\Scripts\Activate.ps1    # Windows PowerShell
# OR: source .venv/bin/activate  # macOS/Linux

python -m workers.worker
```

The worker will connect to Redis and begin processing jobs from the `default` queue.

---

## 6. Verify Everything is Working

With all services running, execute these checks:

```bash
# Health check (should return {"status": "ok"} or {"status": "degraded"})
curl http://localhost:8000/api/v1/health

# Enqueue a test job (requires DEBUG=true in .env)
curl http://localhost:8000/api/v1/health/enqueue-test
# Returns: {"job_id": "some-uuid"}
# Worker terminal should print: "test job executed"

# Open in browser
start http://localhost:3000
```

---

## 7. Run Tests

```bash
cd backend
pytest tests/ -v
```

---

## Environment Variables Reference

### Backend (`backend/.env`)

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `SUPABASE_URL` | ✅ | — | Your Supabase project URL |
| `SUPABASE_SERVICE_ROLE_KEY` | ✅ | — | Supabase service role key (server-side only) |
| `SUPABASE_ANON_KEY` | ✅ | — | Supabase anon/public key |
| `GOOGLE_PLACES_API_KEY` | ✅ | — | Google Places API key for local search |
| `TAVILY_API_KEY` | ✅ | — | Tavily search API key |
| `REDIS_URL` | ❌ | `redis://localhost:6379` | Redis connection URL |
| `AI_PROVIDER` | ❌ | `ollama` | AI provider (ollama, openai, gemini) |
| `AI_BASE_URL` | ❌ | — | AI provider base URL |
| `PROFILE_MODEL` | ❌ | — | Model name for business profiling |
| `EXTRACTION_MODEL` | ❌ | — | Model name for data extraction |
| `REASONING_MODEL` | ❌ | — | Model name for reasoning tasks |
| `ENVIRONMENT` | ❌ | `development` | Runtime environment |
| `DEBUG` | ❌ | `true` | Enable debug endpoints |

### Frontend (`frontend/.env.local`)

| Variable | Required | Description |
|----------|----------|-------------|
| `NEXT_PUBLIC_SUPABASE_URL` | ✅ | Your Supabase project URL |
| `NEXT_PUBLIC_SUPABASE_ANON_KEY` | ✅ | Supabase anon/public key |
| `NEXT_PUBLIC_API_BASE_URL` | ❌ | Backend API base URL (default: `http://localhost:8000/api/v1`) |

---

## Known Failure Scenarios

| Scenario | Symptom | Fix |
|----------|---------|-----|
| Supabase credentials incorrect/missing | Health endpoint returns `{"supabase": "unreachable"}` | Fill in `SUPABASE_URL` and keys in `.env` |
| Redis not running | Worker exits with `ConnectionRefusedError` | Run `docker start b2b-redis` |
| Missing required env var | Backend refuses to start, prints field name in error | Fill in the missing variable in `.env` |
| Missing frontend env vars | `undefined` errors in browser console | Fill in `.env.local` and restart dev server |

---

## Project Structure

```
B2B_Discovery_Agent/
├── backend/          ← FastAPI app (Python 3.11+)
│   ├── config/       ← Pydantic settings loader
│   ├── routes/       ← API route handlers
│   ├── services/     ← Business services (Supabase client, etc.)
│   ├── workers/      ← RQ job definitions and worker startup
│   ├── schemas/      ← Pydantic request/response schemas
│   ├── db/           ← Database access layer
│   └── tests/        ← pytest test suite
├── frontend/         ← Next.js 14 app (TypeScript + Tailwind + Shadcn/UI)
│   ├── app/          ← App Router pages and layouts
│   ├── components/   ← Reusable UI components
│   └── lib/          ← Client utilities (Supabase, API clients)
├── agents/           ← AI agent logic (future phases)
├── services/         ← Shared service utilities (future phases)
├── database/         ← SQL migrations (future phases)
├── reports/          ← Export/report output (future phases)
└── repositories/     ← Data access repositories (future phases)
```

---

## Architecture Notes

- **Modular Monolith**: All backend modules live in one FastAPI process, separated by folder
- **Auth**: Supabase Auth only — no other auth libraries
- **Queue**: Redis + RQ only — no Celery, no BullMQ
- **AI Layer**: Provider-agnostic (config-driven) — no ML libraries, external API calls only
- **No Vector DB**: pgvector is a future option, not an MVP requirement
